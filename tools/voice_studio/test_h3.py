import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import h3


class ExportTests(unittest.TestCase):
    def test_export_keeps_existing_workflow_and_wires_exact_dialogue(self):
        source = Path('C:/tools/image/ComfyUI-v0.34.2-h3-test/runtime/user/default/workflows/agent/47 - MiniMax H3 Native I2V.json')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / 'runtime/user/default/workflows/agent' / source.name
            base.parent.mkdir(parents=True)
            shutil.copy2(source, base)
            changed = json.loads(base.read_text())
            next(n for n in changed['nodes'] if n['type'] == 'CreateVideo')['widgets_values'][0] = 12
            base.write_text(json.dumps(changed))
            before = hashlib.sha256(base.read_bytes()).hexdigest()
            audio = root / 'test.wav'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=8', str(audio)], check=True)
            image = root / 'portrait.png'
            image.write_bytes(b'local image bytes')
            output = h3.export(audio, root, image=image, prompt='Static camera. Warm lighting.')
            graph = json.loads(Path(output).read_text())
            self.assertTrue((root / 'runtime/input' / f'voice-studio-{audio.name}').is_file())
            self.assertNotEqual(graph['id'], json.loads(base.read_text())['id'])
            self.assertEqual(before, hashlib.sha256(base.read_bytes()).hexdigest())
            self.assertEqual(graph['extra']['voice_studio']['frames'], 192)
            nodes = {n['id']: n for n in graph['nodes']}
            load_image = next(n for n in nodes.values() if n['type'] == 'LoadImage')
            self.assertEqual((root / 'runtime/input' / load_image['widgets_values'][0]).read_bytes(), image.read_bytes())
            condition = next(n for n in nodes.values() if n['type'] == 'MiniMaxH3ImageToVideo')
            self.assertIn('Static camera. Warm lighting.', condition['widgets_values'][0])
            for key, src, slot, dst, inp, kind in graph['links']:
                self.assertIn(key, nodes[src]['outputs'][slot]['links'])
                self.assertEqual(key, nodes[dst]['inputs'][inp]['link'])
            create = next(n for n in nodes.values() if n['type'] == 'CreateVideo')
            self.assertEqual(create['widgets_values'][0], 24)
            audio_link = next(i['link'] for i in create['inputs'] if i['name'] == 'audio')
            edge = next(link for link in graph['links'] if link[0] == audio_link)
            self.assertEqual(nodes[edge[1]]['type'], 'LoadAudio')
            with self.assertRaises(ValueError):
                h3.export(audio, root)


if __name__ == '__main__':
    unittest.main()
