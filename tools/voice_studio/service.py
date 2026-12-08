"""Loopback-only UI and inbox watcher; speech runs in a disposable GPU worker."""
import argparse
import base64
import io
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs
from urllib.request import Request, urlopen
from urllib.error import URLError
import core
import h3
import direction
import editing
import engines
import models
import scenes
import secrets
import re
from PIL import Image, ImageOps

ROOT = models.data_root()
RUNTIME = Path('C:/tools/image/ComfyUI-v0.34.2-h3-test')
LOCK = threading.Lock()
JOB_LOCK = threading.Lock()
STATUS = {'state': 'idle'}
PORT = 8793


def take_count(data):
    count = data.get('count', 1)
    if type(count) is not int or count not in (1, 3):
        raise ValueError('Generate either one take or three variations.')
    if count > 1 and data.get('engine') == 'chatterbox-vc':
        raise ValueError('Voice conversion creates one take at a time.')
    return count


def worker_python(model):
    if model == 'qwen':
        return Path(sys.executable)
    return ROOT / '.venv-chatterbox/Scripts/python.exe'


def engine_ready(engine):
    model = models.model_for_engine(engine)
    return worker_python(model).is_file() and not models.missing_files(ROOT, model)


def watcher():
    while True:
        try:
            core.scan(ROOT, publish_lock=LOCK)
        except Exception as exc:
            print(f'Inbox scan: {exc}', flush=True)
        time.sleep(5)


def wait_for_h3():
    """Only an explicitly offline server or a valid idle queue permits GPU use."""
    global STATUS
    for _ in range(180):
        try:
            with urlopen('http://127.0.0.1:8192/queue', timeout=3) as response:
                queue = json.load(response)
            if not isinstance(queue, dict) or not all(isinstance(queue.get(k), list) for k in ('queue_running', 'queue_pending')):
                raise ValueError('Invalid H3 queue response.')
        except URLError as exc:
            if isinstance(exc.reason, ConnectionRefusedError):
                return
            raise ValueError('Cannot verify H3 GPU availability. Retry when H3 responds or is stopped.') from exc
        except (OSError, ValueError) as exc:
            raise ValueError('Cannot verify H3 GPU availability. Retry when H3 responds or is stopped.') from exc
        if not queue['queue_running'] and not queue['queue_pending']:
            request = Request('http://127.0.0.1:8192/free',
                              data=b'{"unload_models":true,"free_memory":true}',
                              headers={'Content-Type': 'application/json'})
            try:
                with urlopen(request, timeout=3):
                    pass
            except OSError as exc:
                raise ValueError('H3 did not release its idle models. Retry after freeing GPU memory.') from exc
            time.sleep(2)
            return
        STATUS = {'state': 'queued', 'message': 'Waiting for the current H3 queue to finish before using the GPU.'}
        time.sleep(5)
    raise ValueError('H3 is still busy after 15 minutes. Generate again when its queue finishes.')


def generate(data):
    global STATUS
    try:
        text = str(data.get('text', '')).strip()
        config = engines.settings(data)
        engine = config['engine']
        count = take_count(data)
        controls = direction.controls(data.get('controls'))
        if engine != 'chatterbox-vc':
            direction.parse(text, controls, engine=engine)
        performance_audio = conversion_source(ROOT, data, render=True) if engine == 'chatterbox-vc' else None
        with LOCK:
            if data.get('preset'):
                ref, row = core.preset_reference(ROOT, data['preset'])
                data = dict(data, transcript=row['transcript'], language=config['language'])
            else:
                ref, row = core.reference(ROOT, data['sample'], data.get('start', 0), data.get('duration', 10))
        engines.validate_reference(engine, core.probe(ref))
        wait_for_h3()
        stem = f'dialogue-{time.strftime("%Y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}'
        batch = uuid.uuid4().hex if count > 1 else None
        seeds = []
        if config['seed'] is not None:
            seeds.append(config['seed'])
        while len(seeds) < count:
            seed = secrets.randbelow(2**31)
            if seed not in seeds:
                seeds.append(seed)
        variants = []
        for number, seed in enumerate(seeds, start=1):
            suffix = f'-{number}' if batch else ''
            variants.append(dict(output=str(ROOT / 'output' / f'{stem}{suffix}.wav'), seed=seed))
        model = models.model_for_engine(engine)
        job = dict(engine=engine, native=config['native'], language_id=config['language_id'],
                   performance_audio=str(performance_audio) if performance_audio else None,
                   model=str(models.model_folder(ROOT, model)), reference=str(ref), variants=variants,
                   text=text, transcript=str(data.get('transcript', '')),
                   language=str(data.get('language', 'English')), controls=controls)
        jobfile = ROOT / 'output' / f'{stem}.json'
        core.write_json(jobfile, job)
        if not data.get('preset'):
            core.write_json(ROOT / 'voices' / row['id'] / 'profile.json',
                            {key: data.get(key) for key in ('start', 'duration', 'transcript', 'language')})
        STATUS = {'state': 'generating', 'message': 'Loading the voice model and generating three takes.' if batch
                  else 'Loading the voice model and generating speech. This can take a few minutes.'}
        logfile = ROOT / 'logs' / f'{stem}.log'
        failed = None
        try:
            with logfile.open('w', encoding='utf-8') as log:
                process = subprocess.run([str(worker_python(model)), str(Path(__file__).with_name('synthesize.py')), str(jobfile)],
                                         stdout=log, stderr=subprocess.STDOUT, timeout=900,
                                         creationflags=0x08000000 if os.name == 'nt' else 0)
            if process.returncode:
                failed = logfile.read_text(encoding='utf-8', errors='replace')[-1400:].strip()
        except subprocess.TimeoutExpired:
            failed = 'The voice worker timed out.'
        saved = []
        for number, variant in enumerate(variants, start=1):
            output = Path(variant['output'])
            if not output.is_file() or not output.with_suffix('.timing.json').is_file():
                continue
            try:
                duration = core.probe(output)
            except (OSError, ValueError) as exc:
                failed = failed or str(exc)
                continue
            result = dict(state='done', audio=f'output/{output.name}', duration=duration, speaker=row['speaker'],
                          text=text if engine != 'chatterbox-vc' else '', native=config['native'],
                          conversion=data.get('conversion') if engine == 'chatterbox-vc' else None,
                          controls=controls, engine=engine, seed=variant['seed'], preset=data.get('preset'),
                          performance=row.get('name'), image=data.get('image'), prompt=data.get('prompt', ''),
                          language=job['language'],
                          message='Speech saved. Listen to the take, then choose Use this take for video.')
            if batch:
                try:
                    loudness = direction.measure_loudness(output)
                except (OSError, ValueError):
                    loudness = None
                result.update(batch=batch, variant=number, loudness=loudness)
            if data.get('scene_line'):
                result['scene_line'] = data['scene_line']
            core.write_json(output.with_suffix('.result.json'), result)
            saved.append(result)
        if failed is not None or len(saved) != count:
            detail = failed or 'The worker did not finish all requested audio.'
            raise RuntimeError(f'Speech generation saved {len(saved)} of {count} requested takes. {detail}')
        STATUS = saved[0]
        if batch:
            STATUS = dict(STATUS, message='Three takes saved. Compare them in Listen & refine.')
    except Exception as exc:
        STATUS = {'state': 'error', 'message': str(exc)}
    finally:
        JOB_LOCK.release()


class Handler(BaseHTTPRequestHandler):
    def send_audio(self, file):
        size = file.stat().st_size
        first, last, code = 0, size - 1, 200
        requested = self.headers.get('Range')
        if requested:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', requested)
            valid = bool(match and any(match.groups()))
            if valid:
                start, end = match.groups()
                if start:
                    first = int(start)
                    last = min(int(end), size - 1) if end else size - 1
                else:
                    first = max(0, size - int(end))
                valid = 0 <= first <= last < size
            if not valid:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', 'audio/wav')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(max(0, last - first + 1)))
        self.send_header('Cache-Control', 'no-store')
        if code == 206:
            self.send_header('Content-Range', f'bytes {first}-{last}/{size}')
        self.end_headers()
        with file.open('rb') as sound:
            sound.seek(first)
            remaining = last - first + 1
            while remaining > 0:
                chunk = sound.read(min(remaining, 65536))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    break  # Normal when the browser seeks again or stops playback.
                remaining -= len(chunk)

    def send(self, code, content, kind='application/json'):
        payload = json.dumps(content).encode() if kind == 'application/json' else content
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        return host in (f'127.0.0.1:{PORT}', f'localhost:{PORT}') and (
            not origin or origin in (f'http://127.0.0.1:{PORT}', f'http://localhost:{PORT}'))

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {'error': 'Local access only.'})
        path = unquote(urlparse(self.path).path)
        if path == '/':
            return self.send(200, Path(__file__).with_name('index.html').read_bytes(), 'text/html; charset=utf-8')
        if path in ('/wave-editor.js', '/audio-editor.js', '/scenes.js'):
            return self.send(200, Path(__file__).with_name(path[1:]).read_bytes(), 'text/javascript; charset=utf-8')
        if path == '/api/state':
            with LOCK:
                entries = core.records(ROOT)
                for entry in entries:
                    profile = ROOT / 'voices' / entry['id'] / 'profile.json'
                    if profile.exists():
                        entry['profile'] = core.read_json(profile) or {}
                scene_rows = scenes.list_scenes(ROOT)
                keepers = scenes.list_keepers(ROOT)
            outputs = sorted((ROOT / 'output').glob('*.result.json'), reverse=True)
            saved = core.read_records(outputs)
            return self.send(200, dict(samples=entries, presets=core.presets(ROOT), job=STATUS, inbox=str(ROOT / 'inbox'),
                scenes=scene_rows, keepers=keepers, video_limit=core.H3_MAX_SECONDS,
                engines={engine: engine_ready(engine) for engine in engines.ENGINES},
                outputs=[r for r in saved if r.get('kind') != 'clip'], clips=[r for r in saved if r.get('kind') == 'clip'], exports=core.read_records(sorted((ROOT / 'exports').glob('*.json'), reverse=True))))
        if path.startswith('/media/'):
            try:
                file = core.contained(ROOT, path[7:])
                if file.suffix.lower() != '.wav' or file.relative_to(ROOT).parts[0] not in ('voices', 'output', 'presets', 'previews'):
                    raise ValueError('Only derived audio is served.')
                return self.send_audio(file)
            except (OSError, ValueError):
                return self.send(404, {'error': 'Audio not found.'})
        if path.startswith('/image/'):
            try:
                return self.send(200, scene_image(path[7:]).read_bytes(), 'image/png')
            except (ValueError, OSError):
                return self.send(404, {'error': 'Image not found.'})
        if path.startswith('/export/'):
            try:
                manifest = core.contained(ROOT / 'exports', path.rsplit('/', 1)[-1])
                data = core.read_json(manifest)
                file = core.contained(RUNTIME / 'runtime/user/default/workflows/agent', data['workflow'])
                return self.send(200, file.read_bytes(), 'application/octet-stream')
            except (TypeError, KeyError, OSError, ValueError):
                return self.send(404, {'error': 'Workflow not found.'})
        if path.startswith('/workflow/'):
            try:
                stem = path.rsplit('/', 1)[-1].removesuffix('.json')
                manifest = core.contained(ROOT / 'output', stem + '.result.json')
                result = json.loads(manifest.read_text(encoding='utf-8'))
                folder = RUNTIME / 'runtime/user/default/workflows/agent'
                file = core.contained(folder, result['workflow'])
                if file.suffix != '.json' or not file.name.startswith('Voice Studio - '):
                    raise ValueError('Not a Voice Studio workflow.')
                return self.send(200, file.read_bytes(), 'application/octet-stream')
            except (KeyError, OSError, ValueError):
                return self.send(404, {'error': 'Workflow not found.'})
        return self.send(404, {'error': 'Not found.'})

    def import_recording(self):
        if not self.allowed() or self.headers.get('Content-Type') != 'application/octet-stream':
            return self.send(403, {'error': 'Local recording uploads only.'})
        pending = None
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 256 * 1024 * 1024:
                raise ValueError('Choose a recording up to 256 MB, or use the inbox folder for larger files.')
            name = Path(parse_qs(urlparse(self.path).query).get('name', [''])[0]).name
            suffix = Path(name).suffix.lower()
            if suffix not in core.EXTENSIONS:
                raise ValueError('Choose a supported video or audio recording.')
            stem = re.sub(r'[^\w .-]', '_', Path(name).stem)[:80].strip(' .') or 'Recording'
            folder = ROOT / 'inbox' / 'Imports'
            folder.mkdir(parents=True, exist_ok=True)
            destination = folder / f'{stem}-{uuid.uuid4().hex[:10]}{suffix}'
            pending = destination.with_suffix('.upload')
            with pending.open('xb') as output:
                while length:
                    chunk = self.rfile.read(min(length, 1024 * 1024))
                    if not chunk:
                        raise ValueError('Recording upload was interrupted.')
                    output.write(chunk)
                    length -= len(chunk)
            pending.replace(destination)
            return self.send(200, {'name': destination.name, 'message': 'Imported locally. Audio extraction will appear in the recording list shortly.'})
        except (ValueError, OSError) as exc:
            return self.send(400, {'error': str(exc)})
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

    def do_POST(self):
        if urlparse(self.path).path == '/api/import':
            return self.import_recording()
        if not self.allowed() or self.headers.get('Content-Type') != 'application/json':
            return self.send(403, {'error': 'Local JSON requests only.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            limit = {'/api/image': 28000000, '/api/scene': 256 * 1024}.get(self.path, 16000)
            if not 0 < length <= limit:
                raise ValueError('Invalid request size.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Request must be a JSON object.')
            if self.path == '/api/image':
                raw = base64.b64decode(data['data'], validate=True)
                if len(raw) > 20000000:
                    raise ValueError('Choose an image smaller than 20 MB.')
                with Image.open(io.BytesIO(raw)) as source:
                    if source.format not in ('PNG', 'JPEG', 'WEBP') or source.width * source.height > 25000000:
                        raise ValueError('Choose a PNG, JPEG or WebP image up to 25 megapixels.')
                    image = ImageOps.exif_transpose(source).convert('RGB')
                    key = uuid.uuid4().hex + '.png'
                    folder = ROOT / 'images'
                    folder.mkdir(parents=True, exist_ok=True)
                    image.save(folder / key)
                return self.send(200, {'image': key})
            if self.path == '/api/preset':
                with LOCK:
                    preset = core.save_preset(ROOT, data)
                return self.send(200, preset)
            if self.path in ('/api/scene', '/api/keeper'):
                with LOCK:
                    result = (scenes.save_scene(ROOT, data) if self.path == '/api/scene'
                              else scenes.keep(ROOT, data.get('take')))
                return self.send(200, result)
            if self.path == '/api/script':
                if engines.settings(data)['engine'] == 'chatterbox-vc':
                    conversion_source(ROOT,data)
                    return self.send(200, {'parts': [], 'message': 'Recorded performance ready for voice conversion.'})
                parts = direction.parse(data.get('text'), data.get('controls'), engine=engines.settings(data)['engine'])
                return self.send(200, {'parts': parts, 'pause_seconds': sum(p.get('seconds', 0) for p in parts)})
            if self.path == '/api/open':
                folder = {'inbox': ROOT / 'inbox', 'output': ROOT / 'output',
                          'workflows': RUNTIME / 'runtime/user/default/workflows/agent'}[data['folder']]
                os.startfile(str(folder))
                return self.send(200, {'ok': True})
            if self.path == '/api/preview':
                with LOCK:
                    audio, _ = core.reference(ROOT, data['sample'], data['start'], data['duration'])
                return self.send(200, {'audio': str(audio.relative_to(ROOT)).replace('\\', '/')})
            if self.path == '/api/export':
                return self.send(200, create_workflow(data))
            if self.path == '/api/waveform':
                return self.send(200, editing.waveform(ROOT, data))
            if self.path == '/api/assemble':
                return self.send(200, editing.assemble(ROOT, data))
            if self.path == '/api/clip':
                return self.send(200, editing.save_clip(ROOT, data))
            if self.path == '/api/generate':
                data.pop('scene_line', None)
                if 'scene' in data:
                    with LOCK:
                        data = scenes.generation_data(ROOT, data)
                engine = engines.settings(data)['engine']
                take_count(data)
                if not engine_ready(engine):
                    return self.send(503, {'error': f'{engine} needs local model files and a Python environment. Run setup.ps1.'})
                if engine == 'chatterbox-vc':
                    conversion_source(ROOT,data)
                else:
                    direction.parse(data.get('text'), data.get('controls'), engine=engine)
                if data.get('preset'):
                    reference, _ = core.preset_reference(ROOT, data['preset'])
                    engines.validate_reference(engine, core.probe(reference))
                elif engine == 'chatterbox-turbo':
                    engines.validate_reference(engine, float(data.get('duration', 10)))
                if not JOB_LOCK.acquire(blocking=False):
                    return self.send(409, {'error': 'A voice generation is already running.'})
                global STATUS
                STATUS = {'state': 'queued', 'message': 'Preparing speech sample.'}
                threading.Thread(target=generate, args=(data,), daemon=True).start()
                return self.send(202, {'ok': True})
            return self.send(404, {'error': 'Not found.'})
        except scenes.Conflict as exc:
            return self.send(409, {'error': str(exc)})
        except (ValueError, TypeError, KeyError, OSError, Image.DecompressionBombError) as exc:
            return self.send(400, {'error': str(exc)})


def conversion_source(root, data, render=False):
    selection=data.get('conversion')
    if not isinstance(selection,dict):
        raise ValueError('Choose a recorded performance and select the part to convert.')
    path,_,frames=editing.source(root,selection.get('audio'))
    first,last=editing.bounds(selection.get('start'),selection.get('end'),frames)
    if last-first>60*24000:
        raise ValueError('Select up to 60 seconds for one voice conversion.')
    if not render:
        return path
    rendered=editing.assemble(root,dict(parts=[selection],fades=False,preview=True))
    return root/rendered['audio']


def create_workflow(data):
    take = data.get('take')
    audio, result = core.saved_take(ROOT, take)
    if context := result.get('scene_line'):
        with LOCK:
            _, line = scenes.scene_line(ROOT, context)
            if line['approved'] != result['audio']:
                raise scenes.Conflict('Choose the current kept take for this line.')
    image = scene_image(data.get('image'))
    prompt = data.get('prompt', '')
    if not isinstance(prompt, str) or len(prompt) > 4000:
        raise ValueError('Visual prompt must be at most 4000 characters.')
    key = f'{take}-scene-{uuid.uuid4().hex[:8]}'
    workflow = h3.export(audio, RUNTIME, image=image, prompt=prompt, export_id=key)
    record = dict(id=key, take=take, audio=result['audio'], workflow=workflow,
                  image=data['image'], prompt=prompt, created=time.strftime('%Y-%m-%d %H:%M:%S'))
    core.write_json(ROOT / 'exports' / (key + '.json'), record)
    return record


def scene_image(key):
    if not isinstance(key, str) or len(key) != 36 or not key.endswith('.png') or any(c not in '0123456789abcdef' for c in key[:-4]):
        raise ValueError('Choose an uploaded source image.')
    image = core.contained(ROOT / 'images', key)
    if not image.is_file():
        raise ValueError('Source image is missing. Upload it again.')
    return image


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=PORT)
    args = parser.parse_args()
    PORT = args.port
    for folder in ('inbox', 'voices', 'output', 'logs'):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)
    saved = sorted((ROOT / 'output').glob('*.result.json'), reverse=True)
    previous = core.read_records(saved)
    if previous:
        STATUS = previous[0]
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    threading.Thread(target=watcher, daemon=True).start()
    print(f'Voice Studio: http://127.0.0.1:{PORT}', flush=True)
    server.serve_forever()
