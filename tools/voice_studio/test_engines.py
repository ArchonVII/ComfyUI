import json
import unittest
import direction
import engines
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import service
import core


def complete_single_take(args, **options):
    job = json.loads(Path(args[-1]).read_text(encoding='utf-8'))
    audio = Path(job['variants'][0]['output'])
    audio.write_bytes(b'finished audio')
    core.write_json(audio.with_suffix('.timing.json'), [])
    return SimpleNamespace(returncode=0)


class EngineTests(unittest.TestCase):
    def test_default_worker_uses_isolated_python_and_saves_engine_without_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ('output', 'logs'):
                (root / folder).mkdir()
            row = dict(speaker='Synthetic test', name='Neutral', transcript='', language='English')
            with patch.object(service, 'ROOT', root), patch.object(core, 'preset_reference', return_value=(root/'reference.wav', row)), patch.object(core, 'probe', return_value=10), patch.object(service, 'wait_for_h3'), patch.object(service.subprocess, 'run', side_effect=complete_single_take) as worker, patch.object(service.h3, 'export') as export:
                service.JOB_LOCK.acquire()
                service.generate(dict(preset='test', text='Hello [chuckle] there.'))
                self.assertIn('.venv-chatterbox', worker.call_args.args[0][0])
                export.assert_not_called()
            saved = core.read_records((root/'output').glob('*.result.json'))[0]
            self.assertEqual(saved['engine'], 'chatterbox-turbo')
            self.assertEqual(saved['text'], 'Hello [chuckle] there.')
            self.assertIsInstance(saved['seed'], int)

    def test_default_and_language_validation(self):
        self.assertEqual(engines.settings({})['engine'], 'chatterbox-turbo')
        self.assertEqual(engines.settings({'engine': 'qwen', 'language': 'Spanish'})['language'], 'Spanish')
        for data in ({'engine': '../other'}, {'language': 'Spanish'}):
            with self.assertRaises(ValueError):
                engines.settings(data)

    def test_turbo_reference_duration(self):
        with self.assertRaises(ValueError):
            engines.validate_reference('chatterbox-turbo', 5)
        engines.validate_reference('chatterbox-turbo', 6)
        engines.validate_reference('qwen', 3)

    def test_native_tags_stay_with_words_and_controls_split(self):
        parts = direction.parse('Hello [chuckle] there. [pause=0.4] [speed=0.8] Ah [sigh] yes.', engine='chatterbox-turbo')
        self.assertEqual(parts[0]['text'], 'Hello [chuckle] there.')
        self.assertEqual(parts[1], {'kind': 'pause', 'seconds': 0.4})
        self.assertEqual(parts[2]['text'], 'Ah [sigh] yes.')
        self.assertEqual(parts[2]['controls']['speed'], 0.8)
        with self.assertRaises(ValueError):
            direction.parse('Hello [chuckle]', engine='qwen')
        with self.assertRaises(ValueError):
            direction.parse('[unknown] Hello', engine='chatterbox-turbo')
