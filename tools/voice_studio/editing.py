"""Nondestructive PCM cuts and assembly. No model loading or workflow export."""
import hashlib
import json
import math
import time
import uuid
import wave
from pathlib import Path
import numpy as np
import core


def source(root, audio):
    if not isinstance(audio, str):
        raise ValueError('Choose a saved take or extracted sample.')
    path = core.contained(root, audio)
    rel = path.relative_to(root.resolve()).as_posix()
    if rel.startswith('output/dialogue-') and path.suffix == '.wav':
        row = core.read_json(path.with_suffix('.result.json'))
        if not row or row.get('state') != 'done' or row.get('audio') != rel:
            raise ValueError('Choose a completed saved take.')
    elif rel.startswith('voices/') and path.name == 'sample.wav':
        row = core.read_json(path.with_name('sample.json'))
        if not row or row.get('status') != 'ready' or row.get('audio') != rel:
            raise ValueError('Choose a ready extracted sample.')
    else:
        raise ValueError('Choose a saved take or extracted sample.')
    with wave.open(str(path), 'rb') as sound:
        if (sound.getnchannels(), sound.getsampwidth(), sound.getframerate()) != (1, 2, 24000):
            raise ValueError('The editor needs mono 24 kHz PCM16 audio.')
        frames = sound.getnframes()
    return path, row, frames


def bounds(start, end, frames):
    try:
        start, end = float(start), float(end)
    except (ValueError, TypeError):
        raise ValueError('Choose a valid audio selection.') from None
    if not all(math.isfinite(x) for x in (start, end)) or start < 0 or end <= start or end > frames / 24000 + 1e-6:
        raise ValueError('Selection must stay inside the recording.')
    first, last = round(start * 24000), min(frames, round(end * 24000))
    if last <= first:
        raise ValueError('Select a longer piece of audio.')
    return first, last


def waveform(root, data):
    path, _, frames = source(root, data.get('audio'))
    first, last = bounds(data.get('start', 0), data.get('end', frames / 24000), frames)
    # Stream bins; long inbox recordings never need to be decoded in the browser.
    width = max(1, math.ceil((last - first) / 1800))
    peaks = []
    with wave.open(str(path), 'rb') as sound:
        sound.setpos(first)
        remaining = last - first
        while remaining:
            count = min(width, remaining)
            chunk = np.frombuffer(sound.readframes(count), dtype='<i2')
            if len(chunk) != count:
                raise ValueError('Recording changed while loading. Select it again.')
            peaks.append([round(float(chunk.min()) / 32768, 5), round(float(chunk.max()) / 32768, 5)])
            remaining -= count
    return dict(duration=frames / 24000, start=first / 24000, end=last / 24000, peaks=peaks)


def save_clip(root, data):
    title = data.get('title')
    if not isinstance(title, str) or not title.strip():
        raise ValueError('Name this clip before saving.')
    part = {key: data.get(key) for key in ('audio', 'start', 'end')}
    result = assemble(root, dict(parts=[part], fades=False, title=title))
    result.pop('edit', None)
    result.update(kind='clip', performance='Saved clip', source_selection=part,
                  message='Clip saved permanently in your clip library.')
    core.write_json((root / result['audio']).with_suffix('.result.json'), result)
    return result


def assemble(root, data):
    parts = data.get('parts')
    if not isinstance(parts, list) or not 1 <= len(parts) <= 50:
        raise ValueError('Add between 1 and 50 pieces to the assembly.')
    fades = data.get('fades', True)
    if not isinstance(fades, bool):
        raise ValueError('Join smoothing must be on or off.')
    prepared, total, fingerprints = [], 0, []
    for part in parts:
        if not isinstance(part, dict):
            raise ValueError('Invalid assembly piece.')
        path, row, frames = source(root, part.get('audio'))
        first, last = bounds(part.get('start'), part.get('end'), frames)
        total += last - first
        if total > 300 * 24000:
            raise ValueError('Keep a combined take under five minutes (H3 still needs 15 seconds or less).')
        prepared.append((path, row, first, last))
        stat = path.stat()
        fingerprints.append([str(path), stat.st_size, stat.st_mtime_ns, first, last])
    preview = data.get('preview', False)
    if not isinstance(preview, bool):
        raise ValueError('Invalid preview option.')
    title = str(data.get('title') or 'Combined take').strip()[:100]
    key = hashlib.sha256(json.dumps([fingerprints, fades]).encode()).hexdigest()[:24] if preview else (
        f'dialogue-{time.strftime("%Y%m%d-%H%M%S")}-edit-{uuid.uuid4().hex[:8]}')
    folder = root / ('previews' if preview else 'output')
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / (key + '.wav')
    temp = folder / (uuid.uuid4().hex + '.tmp')
    try:
        with wave.open(str(temp), 'wb') as target:
            target.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
            for path, _, first, last in prepared:
                with wave.open(str(path), 'rb') as sound:
                    sound.setpos(first)
                    clip = np.frombuffer(sound.readframes(last - first), dtype='<i2').copy()
                if len(clip) != last - first:
                    raise ValueError('A recording changed while editing. Select it again.')
                if fades:
                    n = min(120, len(clip) // 2)  # 5 ms edge fades; no overlap or timing shift.
                    if n:
                        ramp = np.linspace(0, 1, n)
                        clip[:n] = np.rint(clip[:n] * ramp).astype('<i2')
                        clip[-n:] = np.rint(clip[-n:] * ramp[::-1]).astype('<i2')
                target.writeframes(clip.tobytes())
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    result = dict(state='done', audio=output.relative_to(root).as_posix(), duration=total / 24000)
    if not preview:
        speakers = list(dict.fromkeys(row.get('speaker', 'Imported voice') for _, row, _, _ in prepared))
        result.update(title=title, speaker=' / '.join(speakers), performance='Edited assembly',
                      edit=dict(parts=parts, fades=fades),
                      message='Combined take saved. Listen before choosing it for video.')
        core.write_json(output.with_suffix('.result.json'), result)
    return result
