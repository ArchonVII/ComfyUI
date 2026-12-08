import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
import core
import service


class ReviewTests(unittest.TestCase):
    def test_broken_metadata_does_not_hide_healthy_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            core.write_json(root / 'voices/good/sample.json', {'id': 'good'})
            broken = root / 'voices/bad/sample.json'
            broken.parent.mkdir(parents=True)
            broken.write_text('{interrupted')
            self.assertEqual(core.records(root), [{'id': 'good'}])

    def test_unknown_gpu_status_does_not_start_worker(self):
        with patch.object(service, 'urlopen', side_effect=URLError(TimeoutError('timed out'))):
            with self.assertRaisesRegex(ValueError, 'Cannot verify'):
                service.wait_for_h3()

    def test_offline_h3_allows_voice_generation(self):
        with patch.object(service, 'urlopen', side_effect=URLError(ConnectionRefusedError())):
            service.wait_for_h3()

    def test_malformed_queue_and_failed_unload_block_generation(self):
        for responses in ([io.BytesIO(b'{}')],
                          [io.BytesIO(b'{"queue_running": [], "queue_pending": []}'), URLError('unload failed')]):
            with patch.object(service, 'urlopen', side_effect=responses):
                with self.assertRaises(ValueError):
                    service.wait_for_h3()

    def test_extract_does_not_hold_ui_lock(self):
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'inbox/test.mp4'
            source.parent.mkdir()
            source.write_bytes(b'test')
            lock = threading.Lock()
            def extract(args):
                self.assertTrue(lock.acquire(blocking=False))
                lock.release()
                Path(args[-1]).write_bytes(b'fake audio')
            with patch.object(core, 'probe', return_value=5), patch.object(core, 'run', side_effect=extract):
                core.scan(root, 0, publish_lock=lock)
            self.assertEqual(core.records(root)[0]['status'], 'ready')

    def test_invalid_excerpt_rejected_before_gpu_access(self):
        with patch.object(service, 'urlopen') as network:
            service.JOB_LOCK.acquire()
            service.generate({'sample': 'missing', 'start': 0, 'duration': 10, 'text': 'Hello'})
            network.assert_not_called()

    def test_reference_numeric_type_error_is_validation_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            core.write_json(root / 'voices/a/sample.json', {'id': 'a', 'status': 'ready', 'duration': 10})
            with self.assertRaises(ValueError):
                core.reference(root, 'a', None, 3)

    def test_saved_voice_uses_requested_target_language(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ('output', 'logs', 'presets/voice'):
                (root / folder).mkdir(parents=True)
            (root / 'presets/voice/reference.wav').write_bytes(b'saved reference')
            core.write_json(root / 'presets/voice/preset.json', dict(id='voice',
                audio='presets/voice/reference.wav', speaker='Test', name='Calm',
                language='English', transcript='Original reference transcript'))
            with patch.object(service, 'ROOT', root), patch.object(service, 'wait_for_h3'), \
                 patch.object(service.subprocess, 'run', return_value=SimpleNamespace(returncode=0)), \
                 patch.object(core, 'probe', return_value=2), patch.object(service, 'scene_image', return_value=root / 'image.png'), \
                 patch.object(service.h3, 'export') as export:
                service.JOB_LOCK.acquire()
                service.generate(dict(engine='qwen', preset='voice', language='Spanish', text='Hola.', image='old-image-selection'))
                export.assert_not_called()
            result = core.read_records((root / 'output').glob('*.result.json'))[0]
            self.assertEqual(result['language'], 'Spanish')
            job = next(p for p in (root / 'output').glob('*.json') if not p.name.endswith('.result.json'))
            self.assertEqual(core.read_json(job)['language'], 'Spanish')
            self.assertEqual(core.read_json(job)['transcript'], 'Original reference transcript')
