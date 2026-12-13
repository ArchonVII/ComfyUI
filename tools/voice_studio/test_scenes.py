import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

import core
import service


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = service.ThreadingHTTPServer(('127.0.0.1', 0), service.Handler)
        self.enterContext(patch.multiple(service, ROOT=self.root, PORT=self.server.server_port,
                                         STATUS={'state': 'idle'}))
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.lines = [dict(id=uuid.uuid4().hex, text=text, preset='', engine='chatterbox-turbo', language='English')
                      for text in ('First line', 'Second line')]

    def request(self, path, payload=None):
        url = f'http://127.0.0.1:{self.server.server_port}/api/{path}'
        request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                          headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            error.close()
            raise

    def save(self, scene=None, **changes):
        draft = scene or dict(id=uuid.uuid4().hex, version=0, name='Dock', lines=self.lines)
        return self.request('scene', draft | changes)[1]

    def finish_take(self, scene, line, suffix, batch=None):
        stem = 'dialogue-test-' + suffix
        output = self.root / 'output' / f'{stem}.wav'
        data = dict(state='done', audio=f'output/{stem}.wav', duration=3)
        if scene:
            data['scene_line'] = dict(scene=scene['id'], line=line['id'], revision=line['revision'])
        if batch:
            data['batch'] = batch
        core.write_json(output.with_suffix('.result.json'), data)
        output.write_bytes(b'audio fixture')
        return stem, data['audio']

    def test_editing_one_line_invalidates_only_its_approval_and_rejects_old_takes(self):
        scene = self.save()
        first, second = scene['lines']
        old, _ = self.finish_take(scene, first, 'a')
        self.request('keeper', {'take': old})
        other, other_audio = self.finish_take(scene, second, 'b')
        self.request('keeper', {'take': other})
        scene = self.request('state')[1]['scenes'][0]
        reordered = self.save(scene, name='Pier', lines=list(reversed(scene['lines'])))
        second, first = reordered['lines']
        self.assertEqual(second['approved'], other_audio)
        self.assertTrue(first['approved'])

        edited = self.save(reordered, lines=[second, dict(first, text='Revised first line')])
        self.assertEqual(edited['lines'][0]['approved'], other_audio)
        self.assertIsNone(edited['lines'][1]['approved'])
        with self.assertRaises(HTTPError) as err:
            self.request('keeper', {'take': old})
        self.assertEqual(err.exception.code, 409)
        with self.assertRaises(HTTPError) as err:
            self.request('generate', dict(scene=scene['id'], line=first['id'], revision=first['revision']))
        self.assertEqual(err.exception.code, 409)
        with self.assertRaises(HTTPError) as err:
            self.request('export', {'take': old})
        self.assertEqual(err.exception.code, 409)
        self.assertEqual(len(self.request('state')[1]['outputs']), 2)

    def test_stale_scene_write_cannot_clear_another_tabs_edit(self):
        previous = self.save()
        self.save(previous, name='Renamed')
        with self.assertRaises(HTTPError) as err:
            self.save(previous, name='Stale name')
        self.assertEqual(err.exception.code, 409)
        self.assertEqual(self.request('state')[1]['scenes'][0]['name'], 'Renamed')

    def test_retrying_a_save_does_not_create_a_second_scene(self):
        draft = dict(id=uuid.uuid4().hex, version=0, name='Dock', lines=self.lines)
        first = self.save(draft)
        self.assertEqual(self.save(draft), first)
        self.assertEqual(self.request('state')[1]['scenes'], [first])

    def test_standalone_batch_has_one_durable_keeper(self):
        batch = uuid.uuid4().hex
        first, _ = self.finish_take(None, None, 'first', batch)
        second, audio = self.finish_take(None, None, 'second', batch)
        self.request('keeper', {'take': first})
        self.request('keeper', {'take': second})
        self.assertEqual(self.request('state')[1]['keepers'], {batch: audio})

    def test_scene_export_uses_the_kept_wav(self):
        scene = self.save()
        line = scene['lines'][0]
        first, _ = self.finish_take(scene, line, 'first')
        second, expected = self.finish_take(scene, line, 'second')
        self.request('keeper', {'take': second})
        with (patch.object(service, 'scene_image', return_value=self.root / 'scene.png'),
              patch.object(service.h3, 'export', return_value='new-workflow.json') as export):
            with self.assertRaises(HTTPError) as error:
                self.request('export', {'take': first, 'image': 'fixture'})
            self.assertEqual(error.exception.code, 409)
            result = self.request('export', {'take': second, 'image': 'fixture'})[1]
            self.assertEqual(result['audio'], expected)
            self.assertEqual(export.call_args.args[0], self.root / expected)

    def test_one_worker_keeps_completed_variants_even_if_the_last_fails(self):
        reference = self.root / 'ref.wav'
        row = {'speaker': 'Synthetic', 'transcript': '', 'name': 'reference'}

        def run_worker(args, **options):
            job = json.loads(Path(args[-1]).read_text(encoding='utf-8'))
            variants = job['variants']
            self.assertEqual(len({variant['seed'] for variant in variants}), 3)
            self.assertEqual(variants[0]['seed'], 7)
            for variant in variants[:2]:
                audio = Path(variant['output'])
                audio.write_bytes(b'completed output')
                core.write_json(audio.with_suffix('.timing.json'), {})
            Path(variants[2]['output']).write_bytes(b'interrupted output')
            return SimpleNamespace(returncode=1)

        (self.root / 'logs').mkdir()
        self.assertTrue(service.JOB_LOCK.acquire(blocking=False))
        with (patch.object(service.core, 'preset_reference', return_value=(reference, row)),
              patch.object(service.core, 'probe', return_value=8),
              patch.object(service, 'wait_for_h3'),
              patch.object(service.subprocess, 'run', side_effect=run_worker) as worker,
              patch.object(service.direction, 'measure_loudness', create=True, return_value=-21.0)):
            service.generate(dict(text='Test line', preset='synthetic', count=3, seed=7))
        self.assertEqual(worker.call_count, 1)
        state = self.request('state')[1]
        self.assertEqual(state['job']['state'], 'error')
        self.assertEqual(sorted(take['variant'] for take in state['outputs']), [1, 2])
        self.assertEqual(len({take['batch'] for take in state['outputs']}), 1)
