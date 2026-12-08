import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('voice_core', Path(__file__).with_name('core.py'))
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


class InboxTests(unittest.TestCase):
    def test_video_extract_preserves_original_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'inbox' / 'Alice' / 'sample.mp4'
            source.parent.mkdir(parents=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=440:duration=4', '-c:a', 'aac', str(source)], check=True)
            original = source.read_bytes()
            entries = core.scan(root, stable_seconds=0)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]['speaker'], 'Alice')
            self.assertEqual(entries[0]['status'], 'ready')
            wav = root / entries[0]['audio']
            self.assertTrue(wav.is_file())
            stamp = wav.stat().st_mtime_ns
            core.scan(root, stable_seconds=0)
            self.assertEqual(wav.stat().st_mtime_ns, stamp)
            self.assertEqual(source.read_bytes(), original)
            with self.assertRaises(ValueError):
                core.reference(root, entries[0]['id'], 3, 10)

    def test_bad_file_does_not_block_good_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'inbox').mkdir()
            (root / 'inbox' / 'broken.mp4').write_bytes(b'not a video')
            entries = core.scan(root, stable_seconds=0)
            self.assertEqual(entries[0]['status'], 'error')
            self.assertTrue(entries[0]['error'])

    def test_excerpt_bounds_follow_audio_not_longer_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'inbox').mkdir()
            source = root / 'inbox' / 'long-video.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=size=32x32:duration=8', '-f', 'lavfi', '-i',
                            'sine=duration=4', '-c:v', 'libx264', '-c:a', 'aac', str(source)], check=True)
            row = core.scan(root, stable_seconds=0)[0]
            self.assertLess(row['duration'], 4.2)

    def test_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                core.contained(Path(tmp), '../outside.wav')

    def test_frame_duration_never_truncates_dialogue(self):
        self.assertEqual(core.h3_frames(5), 124)
        self.assertEqual(core.h3_frames(8), 192)
        with self.assertRaises(ValueError):
            core.h3_frames(16)


if __name__ == '__main__':
    unittest.main()
