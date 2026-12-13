import tempfile
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import core
import service


class ExportFlowTests(unittest.TestCase):
    def test_explicit_exports_reuse_audio_and_preserve_previous_workflows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / 'h3'
            base = 'runtime/user/default/workflows/agent/47 - MiniMax H3 Native I2V.json'
            (runtime / base).parent.mkdir(parents=True)
            shutil.copy2(service.RUNTIME / base, runtime / base)
            (root / 'output').mkdir()
            audio = root / 'output/dialogue-test.wav'
            core.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=3', str(audio)])
            original = audio.read_bytes()
            core.write_json(root / 'output/dialogue-test.result.json', dict(state='done', audio='output/dialogue-test.wav'))
            (root / 'images').mkdir()
            key = 'a' * 32 + '.png'
            Image.new('RGB', (32, 32)).save(root / 'images' / key)
            with patch.object(service, 'ROOT', root), patch.object(service, 'RUNTIME', runtime), \
                 patch.object(service, 'wait_for_h3') as gpu:
                first = service.create_workflow(dict(take='dialogue-test', image=key, prompt='Still camera.'))
                first_bytes = Path(first['workflow']).read_bytes()
                second = service.create_workflow(dict(take='dialogue-test', image=key, prompt='Slow pan.'))
                gpu.assert_not_called()
                with self.assertRaises(ValueError):
                    service.create_workflow(dict(take='../outside', image=key))
            self.assertNotEqual(first['workflow'], second['workflow'])
            self.assertEqual(Path(first['workflow']).read_bytes(), first_bytes)
            self.assertEqual(audio.read_bytes(), original)
            self.assertEqual((runtime / 'runtime/input' / f"voice-studio-{second['id']}.wav").read_bytes(), original)
