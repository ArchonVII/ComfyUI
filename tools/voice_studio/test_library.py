import json
import tempfile
import unittest
from pathlib import Path
import core


class LibraryTests(unittest.TestCase):
    def test_multiple_performances_survive_source_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'inbox/Alice/clip.wav'
            source.parent.mkdir(parents=True)
            core.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=8', str(source)])
            sample = core.scan(root, 0)[0]
            data = dict(sample=sample['id'], start=0, duration=3, person='Alice', name='Calm', transcript='Hello', language='English')
            calm = core.save_preset(root, data)
            angry = core.save_preset(root, dict(data, name='Angry', start=4))
            self.assertNotEqual(calm['id'], angry['id'])
            audio = (root / calm['audio']).read_bytes()
            (root / sample['audio']).write_bytes(b'changed source')
            ref, row = core.preset_reference(root, calm['id'])
            self.assertEqual(ref.read_bytes(), audio)
            self.assertEqual(row['transcript'], 'Hello')
            self.assertEqual(len(core.presets(root)), 2)
            with self.assertRaises(ValueError):
                core.preset_reference(root, '../escape')
