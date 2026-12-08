"""Local inbox extraction. Source media is read-only; all derived files are separate."""
import hashlib
import json
import math
import os
import subprocess
import time
import uuid
from contextlib import nullcontext
from pathlib import Path

EXTENSIONS = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v', '.wav', '.mp3', '.m4a', '.flac', '.ogg'}
H3_MAX_SECONDS = 15


def contained(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Path must stay inside Voice Studio.')
    return path


def run(args):
    result = subprocess.run(args, capture_output=True, text=True, encoding='utf-8',
                            errors='replace', creationflags=0x08000000 if os.name == 'nt' else 0)
    if result.returncode:
        raise ValueError(result.stderr[-1800:].strip() or 'Media command failed.')
    return result.stdout


def probe(path):
    data = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)]))
    if not any(s['codec_type'] == 'audio' for s in data['streams']):
        raise ValueError('No audio track found in this file.')
    return float(data['format']['duration'])


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    temp.replace(path)


def records(root):
    return read_records(sorted((root / 'voices').glob('*/sample.json')))


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Expected a JSON object.')
        return data
    except (OSError, ValueError) as exc:
        print(f'Cannot read metadata {path}: {exc}', flush=True)
        return None


def read_records(paths):
    return [row for path in paths if (row := read_json(path)) is not None]


def scan(root, stable_seconds=10, publish_lock=None):
    root = Path(root)
    for folder in ('inbox', 'voices', 'output', 'logs'):
        (root / folder).mkdir(parents=True, exist_ok=True)
    for source in sorted((root / 'inbox').rglob('*')):
        if not source.is_file() or source.suffix.lower() not in EXTENSIONS:
            continue
        try:
            if not source.resolve().is_relative_to((root / 'inbox').resolve()):
                continue
            stat = source.stat()
            if time.time() - stat.st_mtime < stable_seconds:
                continue
            rel = source.relative_to(root / 'inbox')
            key = hashlib.sha256(str(rel).encode('utf-8')).hexdigest()[:20]
            dest = root / 'voices' / key
            manifest = dest / 'sample.json'
            fingerprint = [stat.st_size, stat.st_mtime_ns]
            if manifest.exists() and (read_json(manifest) or {}).get('fingerprint') == fingerprint:
                continue
            dest.mkdir(parents=True, exist_ok=True)
            row = dict(id=key, speaker=rel.parts[0] if len(rel.parts) > 1 else source.stem,
                       source=str(rel), fingerprint=fingerprint, status='error')
            try:
                probe(source)
                temp = dest / 'extracting.wav'
                run(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-i', str(source), '-map', '0:a:0',
                     '-vn', '-ac', '1', '-ar', '24000', '-c:a', 'pcm_s16le', str(temp)])
                after = source.stat()
                if [after.st_size, after.st_mtime_ns] != fingerprint:
                    temp.unlink(missing_ok=True)
                    continue
                duration = probe(temp)
                row.update(status='ready', duration=duration, audio=f'voices/{key}/sample.wav')
                with publish_lock or nullcontext():
                    temp.replace(dest / 'sample.wav')
                    write_json(manifest, row)
                continue
            except (ValueError, OSError) as exc:
                row['error'] = str(exc)
            with publish_lock or nullcontext():
                write_json(manifest, row)
        except OSError:
            # A file still being copied or temporarily locked is retried next scan.
            continue
    return records(root)


def reference(root, sample_id, start, duration):
    rows = {r['id']: r for r in records(root)}
    if sample_id not in rows or rows[sample_id]['status'] != 'ready':
        raise ValueError('Choose a ready speech sample.')
    row = rows[sample_id]
    try:
        start, duration = float(start), float(duration)
    except (TypeError, ValueError):
        raise ValueError('Excerpt start and duration must be numbers.') from None
    if not math.isfinite(start) or not math.isfinite(duration) or start < 0 or not 3 <= duration <= 30:
        raise ValueError('Choose 3–30 seconds of one person speaking; start must be zero or later.')
    if start + duration > row['duration'] + 0.05:
        raise ValueError('The selected excerpt extends past the end of the recording.')
    output = root / 'output' / f'reference-{uuid.uuid4().hex[:12]}.wav'
    run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(contained(root, row['audio'])),
         '-ss', str(start), '-t', str(duration), '-ac', '1', '-ar', '24000', '-c:a', 'pcm_s16le', str(output)])
    return output, row


def h3_frames(duration):
    if not math.isfinite(duration) or duration <= 0 or duration > H3_MAX_SECONDS:
        raise ValueError(f'H3 workflow export supports dialogue up to {H3_MAX_SECONDS} seconds. Generate shorter lines.')
    needed = max(124, math.ceil(duration * 24))
    return needed + (5 - needed) % 17


def presets(root):
    return read_records(sorted((root / 'presets').glob('*/preset.json')))


def save_preset(root, data):
    person, name = str(data.get('person', '')).strip(), str(data.get('name', '')).strip()
    if not person or not name or max(len(person), len(name)) > 100:
        raise ValueError('Enter a person and performance name (up to 100 characters each).')
    ref, sample = reference(root, data['sample'], data['start'], data['duration'])
    key = uuid.uuid4().hex
    folder = root / 'presets' / key
    folder.mkdir(parents=True)
    ref.replace(folder / 'reference.wav')
    row = dict(id=key, person=person, speaker=person, name=name, audio=f'presets/{key}/reference.wav',
               sample=sample['id'], source=sample['source'], start=float(data['start']),
               duration=float(data['duration']), transcript=str(data.get('transcript', '')),
               language=str(data.get('language', 'English')))
    write_json(folder / 'preset.json', row)
    return row


def preset_reference(root, key):
    row = next((p for p in presets(root) if p['id'] == key), None)
    if row is None:
        raise ValueError('Choose a saved voice performance.')
    audio = contained(root, row['audio'])
    if not audio.is_file():
        raise ValueError('Saved reference audio is missing.')
    return audio, row


def saved_take(root, stem):
    if not isinstance(stem, str) or Path(stem).name != stem or not stem.startswith('dialogue-'):
        raise ValueError('Choose a saved dialogue take from Listen & refine.')
    manifest = contained(root / 'output', stem + '.result.json')
    result = read_json(manifest)
    if not result or result.get('state') != 'done' or result.get('audio') != f'output/{stem}.wav':
        raise ValueError('Choose a completed, saved dialogue take.')
    audio = contained(root / 'output', stem + '.wav')
    if not audio.is_file():
        raise ValueError('The selected audio file is missing.')
    return audio, result
