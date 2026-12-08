"""Explicit dialogue markup and independently controlled audio processing."""
import math
import re
import wave
from pathlib import Path
from core import run
from engines import NATIVE_TAGS

DEFAULTS = {'speed': 1.0, 'pitch': 0.0, 'volume': 0.0}
LIMITS = {'speed': (0.5, 2.0), 'pitch': (-6, 6), 'volume': (-18, 6), 'pause': (0.1, 10)}


def measure_loudness(audio):
    summary = run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(audio), '-af',
                   'ebur128=metadata=1,ametadata=print:key=lavfi.r128.I:file=-', '-f', 'null', '-'])
    levels = re.findall(r'^lavfi\.r128\.I=(-?[0-9.]+)$', summary, flags=re.MULTILINE)
    level = float(levels[-1]) if levels else None
    # The scanner uses -70 LUFS for silence or speech too short to measure.
    return level if level is not None and level > -70 else None


def number(name, value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{name} needs a number.') from None
    low, high = LIMITS[name]
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'{name} must be between {low} and {high}.')
    return result


def controls(values=None):
    if values is not None and not isinstance(values, dict):
        raise ValueError('Delivery controls must be an object.')
    return {name: number(name, (values or {}).get(name, default)) for name, default in DEFAULTS.items()}


def parse(text, defaults=None, engine='qwen'):
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError('Enter between 1 and 1,000 characters of dialogue.')
    baseline = controls(defaults)
    current = baseline.copy()
    parts = []
    pending = []
    def flush():
        if pending:
            parts.append({'kind': 'speech', 'text': ' '.join(pending), 'controls': current.copy()})
            pending.clear()
    for item in re.split(r'(\[[^\[\]]*\])', text):
        if item.startswith('[') and item.endswith(']'):
            tag = item[1:-1].strip().lower()
            if engine == 'chatterbox-turbo' and tag in NATIVE_TAGS:
                pending.append('[' + tag + ']')
                continue
            flush()
            if tag == 'reset':
                current = baseline.copy()
            else:
                match = re.fullmatch(r'(pause|speed|pitch|volume)\s*=\s*(.+)', tag)
                if not match:
                    raise ValueError(f'Unsupported tag {item} for this model. Sound tags need Chatterbox Turbo; use the buttons shown for your selected model.')
                key, value = match.groups()
                value = number(key, value)
                if key == 'pause':
                    parts.append({'kind': 'pause', 'seconds': value})
                else:
                    current[key] = value
        else:
            if any(c in item for c in '[]') or re.search(r'<[^>]*>', item):
                raise ValueError('Unclosed/unsupported tag. Use square-bracket controls such as [pause=0.8]. SSML is not supported.')
            if item.strip():
                pending.append(item.strip())
    flush()
    if not any(p['kind'] == 'speech' for p in parts):
        raise ValueError('Include some spoken words, not only control tags.')
    if sum(p['kind'] == 'speech' for p in parts) > 20:
        raise ValueError('Use at most 20 spoken sections per take.')
    if sum(p.get('seconds', 0) for p in parts) > 30:
        raise ValueError('Use at most 30 seconds of inserted pauses per take.')
    return parts


def process(source, destination, settings=None):
    values = controls(settings)
    filters = []
    if values['speed'] != 1 or values['pitch'] != 0:
        filters.append(f"rubberband=tempo={values['speed']}:pitch={2 ** (values['pitch'] / 12):.10f}:formant=preserved")
    filters.extend([f"volume={values['volume']}dB", 'alimiter=limit=0.98:level=false:latency=true'])
    run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(source), '-af', ','.join(filters),
         '-ac', '1', '-ar', '24000', '-c:a', 'pcm_s16le', str(destination)])


def assemble(items, output):
    """Join PCM clips and literal silence; return sample-accurate edit boundaries."""
    timeline = []
    cursor = 0
    with wave.open(str(output), 'wb') as result:
        result.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        for item in items:
            if isinstance(item, (int, float)):
                count = round(number('pause', item) * 24000)
                data = bytes(count * 2)
                kind = 'pause'
            else:
                with wave.open(str(Path(item)), 'rb') as source:
                    if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, 24000):
                        raise ValueError('Dialogue parts must be mono 24 kHz PCM16.')
                    count = source.getnframes()
                    data = source.readframes(count)
                kind = 'speech'
            result.writeframes(data)
            timeline.append({'kind': kind, 'start_sample': cursor, 'end_sample': cursor + count,
                             'start': cursor / 24000, 'end': (cursor + count) / 24000})
            cursor += count
    return timeline
