import tempfile
import unittest
import wave
from array import array
from pathlib import Path
import core
import editing


class EditingTests(unittest.TestCase):
    def test_saved_clip_survives_source_removal_and_can_be_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = self.make_take(root, 'dialogue-original', [1000] * 24000 + [2000] * 24000)
            clip = editing.save_clip(root, dict(audio=audio, start=1, end=2, title='Good phrase'))
            (root / audio).unlink()
            self.assertEqual(clip['kind'], 'clip')
            self.assertEqual(clip['title'], 'Good phrase')
            self.assertEqual(clip['duration'], 1)
            part = dict(audio=clip['audio'], start=0, end=1)
            result = editing.assemble(root, dict(parts=[part, part], fades=False))
            with wave.open(str(root / result['audio']), 'rb') as sound:
                self.assertEqual(list(array('h', sound.readframes(sound.getnframes()))), [2000] * 48000)
            self.assertEqual(core.read_json((root / clip['audio']).with_suffix('.result.json'))['kind'], 'clip')

    def make_take(self, root, name, values):
        path = root / 'output' / (name + '.wav')
        path.parent.mkdir(exist_ok=True)
        with wave.open(str(path), 'wb') as out:
            out.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
            out.writeframes(array('h', values).tobytes())
        core.write_json(path.with_suffix('.result.json'), dict(state='done', audio='output/' + path.name, speaker='Test'))
        return 'output/' + path.name

    def test_cuts_join_in_order_preserve_sources_and_save_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a = self.make_take(root, 'dialogue-a', [1000] * 24000 + [2000] * 24000)
            b = self.make_take(root, 'dialogue-b', [-3000] * 24000)
            original = (root / a).read_bytes()
            parts = [dict(audio=b, start=0.25, end=0.75), dict(audio=a, start=1, end=1.5)]
            preview = editing.assemble(root, dict(parts=parts, fades=False, preview=True))
            saved = editing.assemble(root, dict(parts=parts, fades=False, title='Best bits'))
            self.assertEqual((root / a).read_bytes(), original)
            self.assertEqual((root / preview['audio']).read_bytes(), (root / saved['audio']).read_bytes())
            with wave.open(str(root / saved['audio']), 'rb') as sound:
                data = array('h', sound.readframes(sound.getnframes()))
            self.assertEqual(len(data), 24000)
            self.assertEqual(list(data[:12000]), [-3000] * 12000)
            self.assertEqual(list(data[12000:]), [2000] * 12000)
            self.assertEqual(saved['edit']['parts'], parts)
            self.assertNotIn('workflow', saved)

    def test_bad_ranges_and_unregistered_files_are_rejected_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = self.make_take(root, 'dialogue-a', [1000] * 24000)
            for start, end in [(0.5, 0.2), (-1, 0.5), (0, 2), (float('nan'), 1)]:
                with self.assertRaises(ValueError):
                    editing.assemble(root, dict(parts=[dict(audio=audio, start=start, end=end)]))
            with self.assertRaises(ValueError):
                editing.waveform(root, dict(audio='../secret.wav'))
            self.assertEqual(len(list((root / 'output').glob('*.wav'))), 1)

    def test_waveform_view_and_join_fades(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audio = self.make_take(root, 'dialogue-a', [12000] * 24000)
            peaks = editing.waveform(root, dict(audio=audio, start=0.2, end=0.4))
            self.assertAlmostEqual(peaks['duration'], 1)
            self.assertGreater(len(peaks['peaks']), 10)
            saved = editing.assemble(root, dict(parts=[dict(audio=audio, start=0, end=1)], fades=True))
            with wave.open(str(root / saved['audio']), 'rb') as sound:
                data = array('h', sound.readframes(sound.getnframes()))
            self.assertEqual(data[0], 0)
            self.assertEqual(data[-1], 0)
            self.assertEqual(data[12000], 12000)
