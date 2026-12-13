"""Saved scripts and approvals. The HTTP service serializes writes."""
import re
import uuid

import core
import engines


SPEECH_FIELDS = ('text', 'preset', 'engine', 'language')


class Conflict(ValueError):
    """The scene or line changed after the caller read it."""


def identifier(value):
    if not isinstance(value, str) or re.fullmatch('[0-9a-f]{32}', value) is None:
        raise ValueError('Invalid scene, line or batch identifier.')
    return value


def list_scenes(root):
    return sorted(core.read_records((root / 'scenes').glob('*.json')),
                  key=lambda scene: (scene['name'].casefold(), scene['id']))


def read_scene(root, key):
    scene = core.read_json(root / 'scenes' / f'{identifier(key)}.json')
    if not scene:
        raise Conflict('This scene is no longer available.')
    return scene


def scene_line(root, context):
    scene = read_scene(root, context.get('scene'))
    key = identifier(context.get('line'))
    line = next((line for line in scene['lines'] if line['id'] == key), None)
    if not line or line['revision'] != context.get('revision'):
        raise Conflict('This line has changed. Open its current version.')
    return scene, line


def save_scene(root, data):
    name = data.get('name')
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        raise ValueError('Enter a scene name up to 100 characters.')
    rows = data.get('lines')
    if not isinstance(rows, list):
        raise ValueError('Send an ordered list of scene lines.')
    key = identifier(data.get('id'))
    version = data.get('version')
    if type(version) is not int or version < 0:
        raise ValueError('Invalid scene version.')
    path = root / 'scenes' / f'{key}.json'
    if path.exists():
        previous = read_scene(root, key)
    elif version == 0:
        previous = dict(id=key, version=0, lines=[])
    else:
        raise Conflict('This scene is no longer available.')
    previous_lines = {line['id']: line for line in previous['lines']}
    presets = {preset['id'] for preset in core.presets(root)}
    lines, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid scene line.')
        key = identifier(row.get('id'))
        if key in seen:
            raise ValueError('Each line must have its own identifier.')
        seen.add(key)
        speech = {field: row.get(field) for field in SPEECH_FIELDS}
        if not all(isinstance(value, str) for value in speech.values()) or len(speech['text']) > 1000:
            raise ValueError('Enter at most 1000 characters of text per line.')
        if speech['engine'] not in engines.ENGINES or speech['engine'] == 'chatterbox-vc':
            raise ValueError('Choose a text-to-speech engine for each line.')
        engines.settings(speech)
        existing = previous_lines.get(key)
        if speech['preset'] and speech['preset'] not in presets and speech['preset'] != (existing or {}).get('preset'):
            raise ValueError('Choose a saved voice for this line.')
        if existing and all(existing[field] == speech[field] for field in SPEECH_FIELDS):
            lines.append(existing)
        else:
            lines.append(dict(id=key, revision=uuid.uuid4().hex, approved=None, **speech))

    if lines == previous['lines'] and previous.get('name') == name.strip():
        return previous
    if previous['version'] != version:
        raise Conflict('This scene changed in another view. Reopen it before saving.')
    scene = dict(id=previous['id'], name=name.strip(), version=previous['version'] + 1, lines=lines)
    core.write_json(path, scene)
    return scene


def generation_data(root, data):
    scene, line = scene_line(root, data)
    if not line['preset']:
        raise ValueError('Choose a saved voice for this line.')
    context = dict(scene=scene['id'], line=line['id'], revision=line['revision'])
    return dict(count=data.get('count', 1), scene_line=context,
                **{field: line[field] for field in SPEECH_FIELDS})


def list_keepers(root):
    return {entry['batch']: entry['audio'] for entry in core.read_records((root / 'keepers').glob('*.json'))}


def keep(root, take):
    _, result = core.saved_take(root, take)
    audio = result['audio']
    if context := result.get('scene_line'):
        scene, line = scene_line(root, context)
        if line['approved'] != audio:
            line['approved'] = audio
            scene['version'] += 1
            core.write_json(root / 'scenes' / f"{scene['id']}.json", scene)
        return {'audio': audio, 'scene': scene}
    if not result.get('batch'):
        raise ValueError('Choose a take from a comparison.')
    batch = identifier(result['batch'])
    keeper = dict(batch=batch, audio=audio)
    core.write_json(root / 'keepers' / f'{batch}.json', keeper)
    return keeper
