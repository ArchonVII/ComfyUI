import math
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
import direction


def tone(path, seconds=2, amplitude=5000):
    values = array('h', (int(amplitude * math.sin(2 * math.pi * 440 * i / 24000)) for i in range(int(seconds * 24000))))
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        stream.writeframes(values.tobytes())


def read(path):
    with wave.open(str(path), 'rb') as stream:
        rate = stream.getframerate()
        return array('h', stream.readframes(stream.getnframes())), rate


def frequency(samples, rate):
    middle = samples[rate // 4:-rate // 4]
    crossings = sum(a <= 0 < b for a, b in zip(middle, middle[1:]))
    return crossings * rate / len(middle)


class DirectionTests(unittest.TestCase):
    def test_tags_never_reach_spoken_text_and_reset_uses_global_settings(self):
        parts = direction.parse('Hello. [pause=0.8] [pitch=-2] Listen. [reset] Bye.', {'speed': 0.9})
        self.assertEqual([p.get('text') for p in parts if p['kind'] == 'speech'], ['Hello.', 'Listen.', 'Bye.'])
        self.assertEqual(parts[1], {'kind': 'pause', 'seconds': 0.8})
        self.assertEqual(parts[2]['controls'], {'speed': 0.9, 'pitch': -2.0, 'volume': 0.0})
        self.assertEqual(parts[3]['controls']['pitch'], 0)

    def test_bad_tags_and_nonfinite_values_fail_before_generation(self):
        for text in ('Hi [whisper]', 'Hi [pause=]', 'Hi [pause=NaN]', 'Hi [pitch=20]',
                     'Hi [pause=1', 'Hi ]', '[pause=1]', 'Hi <break time="1s"/>'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                direction.parse(text)
        with self.assertRaises(ValueError):
            direction.parse('Hi', {'speed': float('nan')})

    def test_speed_preserves_pitch_and_pitch_preserves_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, faster, higher = (root / name for name in ('source.wav', 'fast.wav', 'high.wav'))
            tone(source)
            direction.process(source, faster, {'speed': 1.5, 'pitch': 0, 'volume': 0})
            data, sr = read(faster)
            self.assertAlmostEqual(len(data) / sr, 2 / 1.5, delta=0.08)
            self.assertAlmostEqual(frequency(data, sr), 440, delta=8)
            direction.process(source, higher, {'speed': 1, 'pitch': 3, 'volume': 0})
            data, sr = read(higher)
            self.assertAlmostEqual(len(data) / sr, 2, delta=0.08)
            self.assertAlmostEqual(frequency(data, sr), 440 * 2 ** (3 / 12), delta=8)

    def test_pause_is_exact_silence_and_volume_does_not_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, softer, louder, combined = (root / name for name in ('source.wav', 'soft.wav', 'loud.wav', 'combined.wav'))
            tone(source)
            direction.process(source, softer, {'volume': -6})
            data, _ = read(softer)
            self.assertAlmostEqual(max(data) / 5000, 10 ** (-6 / 20), delta=0.02)
            tone(source, amplitude=30000)
            direction.process(source, louder, {'volume': 6})
            data, _ = read(louder)
            self.assertLessEqual(max(abs(x) for x in data), int(32768 * 0.981))
            timeline = direction.assemble([softer, 0.8, softer], combined)
            data, sr = read(combined)
            pause = timeline[1]
            self.assertEqual(pause['end_sample'] - pause['start_sample'], 19200)
            self.assertFalse(any(data[pause['start_sample']:pause['end_sample']]))
            self.assertAlmostEqual(len(data) / sr, 4.8, delta=0.01)


if __name__ == '__main__':
    unittest.main()
