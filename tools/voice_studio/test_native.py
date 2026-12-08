import unittest
import engines
import tempfile
import wave
from pathlib import Path
import core
import service


class NativeTests(unittest.TestCase):
    def test_conversion_trims_registered_audio_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'output/dialogue-test.wav'
            path.parent.mkdir()
            with wave.open(str(path),'wb') as sound:
                sound.setparams((1,2,24000,0,'NONE','not compressed'))
                sound.writeframes(b'\x01\x00'*24000*61)
            core.write_json(path.with_suffix('.result.json'),dict(state='done',audio='output/dialogue-test.wav',speaker='Test'))
            before=path.read_bytes()
            selection=dict(audio='output/dialogue-test.wav',start=1,end=3)
            rendered=service.conversion_source(root,dict(conversion=selection),render=True)
            with wave.open(str(rendered),'rb') as sound:
                self.assertEqual(sound.getnframes(),48000)
            self.assertEqual(path.read_bytes(),before)
            for invalid in (dict(selection,end=61.1),dict(selection,start=0,end=61),dict(selection,start=float('nan')),dict(selection,audio='../outside.wav')):
                with self.assertRaises(ValueError):
                    service.conversion_source(root,dict(conversion=invalid))

    def test_turbo_reference_normalization_is_a_real_boolean(self):
        self.assertFalse(engines.settings({'native':{'norm_loudness':False}})['native']['norm_loudness'])
        with self.assertRaises(ValueError):
            engines.settings({'native':{'norm_loudness':'false'}})

    def test_original_exposes_native_parameters(self):
        config=engines.settings({'engine':'chatterbox','native':{'exaggeration':0.9,'cfg_weight':0.3,'temperature':0.7},'seed':123})
        self.assertEqual(config['native']['exaggeration'],0.9)
        self.assertEqual(config['native']['cfg_weight'],0.3)
        self.assertEqual(config['seed'],123)

    def test_turbo_rejects_ignored_parameters(self):
        with self.assertRaises(ValueError):
            engines.settings({'engine':'chatterbox-turbo','native':{'exaggeration':1}})
        self.assertEqual(engines.settings({'native':{'top_k':500}})['native']['top_k'],500)

    def test_multilingual_and_conversion(self):
        self.assertEqual(engines.settings({'engine':'chatterbox-multilingual','language':'French'})['language_id'],'fr')
        self.assertEqual(engines.settings({'engine':'chatterbox-vc'})['native'],{})
        with self.assertRaises(ValueError):
            engines.settings({'engine':'chatterbox-multilingual','language':'Unknown'})

    def test_invalid_controls_are_rejected(self):
        for values in ({'temperature':float('nan')},{'top_p':0},{'top_k':2.5}):
            with self.assertRaises(ValueError):
                engines.settings({'native':values})
        with self.assertRaises(ValueError):
            engines.settings({'seed':-1})
