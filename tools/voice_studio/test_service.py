import base64
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from PIL import Image
import service


class ServiceTests(unittest.TestCase):
    def test_missing_model_rejects_generation_before_queueing(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            server = service.ThreadingHTTPServer(('127.0.0.1', 0), service.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            with patch.object(service, 'ROOT', Path(tmp)), patch.object(service, 'PORT', server.server_port):
                thread.start()
                request = Request(f'http://127.0.0.1:{service.PORT}/api/generate',
                                  data=b'{"text":"A synthetic test line.","sample":"missing"}',
                                  headers={'Content-Type': 'application/json'})
                try:
                    with self.assertRaises(HTTPError) as error:
                        urlopen(request, timeout=2)
                    self.assertEqual(error.exception.code, 503)
                    self.assertIn('setup.ps1', json.load(error.exception)['error'])
                    self.assertFalse(service.JOB_LOCK.locked())
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()

    def test_recording_upload_stays_local_and_never_overwrites(self):
        original_root, original_port=service.ROOT,service.PORT
        with tempfile.TemporaryDirectory() as tmp:
            service.ROOT=Path(tmp)
            server=service.ThreadingHTTPServer(('127.0.0.1',0),service.Handler)
            service.PORT=server.server_port
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def upload(name,headers=None):
                return urlopen(Request(f'http://127.0.0.1:{service.PORT}/api/import?name={name}',data=b'synthetic test payload',headers={'Content-Type':'application/octet-stream',**(headers or {})}))
            try:
                names=[]
                for _ in range(2):
                    with upload('../test.mp4') as response:
                        names.append(json.load(response)['name'])
                self.assertNotEqual(*names)
                self.assertEqual(len(list((service.ROOT/'inbox/Imports').glob('*.mp4'))),2)
                self.assertFalse(list(service.ROOT.rglob('*.upload')))
                for name,headers,status in [('bad.exe',{},400),('good.wav',{'Origin':'https://example.com'},403)]:
                    with self.assertRaises(HTTPError) as error:upload(name,headers)
                    self.assertEqual(error.exception.code,status)
            finally:
                server.shutdown();server.server_close();thread.join()
                service.ROOT,service.PORT=original_root,original_port

    def test_audio_ranges_allow_seeking_without_reading_whole_recording(self):
        original_root, original_port = service.ROOT, service.PORT
        with tempfile.TemporaryDirectory() as tmp:
            service.ROOT = Path(tmp)
            (service.ROOT/'output').mkdir()
            payload = bytes(range(256))*8
            (service.ROOT/'output/test.wav').write_bytes(payload)
            server = service.ThreadingHTTPServer(('127.0.0.1', 0), service.Handler)
            service.PORT = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f'http://127.0.0.1:{service.PORT}/media/output/test.wav'
            try:
                for requested, first, last in [('bytes=100-199',100,199),('bytes=-32',2016,2047),('bytes=2000-',2000,2047)]:
                    with urlopen(Request(url,headers={'Range':requested})) as response:
                        self.assertEqual(response.status,206)
                        self.assertEqual(response.headers['Content-Range'],f'bytes {first}-{last}/2048')
                        self.assertEqual(response.read(),payload[first:last+1])
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url,headers={'Range':'bytes=3000-'}))
                self.assertEqual(error.exception.code,416)
            finally:
                server.shutdown();server.server_close();thread.join()
                service.ROOT, service.PORT = original_root, original_port

    def test_image_upload_and_invalid_inputs(self):
        original_root, original_port = service.ROOT, service.PORT
        with tempfile.TemporaryDirectory() as tmp:
            service.ROOT = Path(tmp)
            server = service.ThreadingHTTPServer(('127.0.0.1', 0), service.Handler)
            service.PORT = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def post(data):
                return urlopen(Request(f'http://127.0.0.1:{service.PORT}/api/image',
                    data=json.dumps(data).encode(), headers={'Content-Type': 'application/json'}))
            try:
                buffer = io.BytesIO()
                Image.new('RGB', (32, 48), 'blue').save(buffer, format='JPEG')
                with post({'data': base64.b64encode(buffer.getvalue()).decode()}) as response:
                    key = json.load(response)['image']
                with Image.open(service.scene_image(key)) as image:
                    self.assertEqual(image.size, (32, 48))
                    self.assertEqual(image.format, 'PNG')
                with self.assertRaises(HTTPError) as error:
                    post({'data': base64.b64encode(b'not an image').decode()})
                self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    post({'data': None})
                self.assertEqual(error.exception.code, 400)
                for headers in ({'Origin': 'https://other.example'}, {'Host': 'other.example'}):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(Request(f'http://127.0.0.1:{service.PORT}/api/state', headers=headers))
                    self.assertEqual(error.exception.code, 403)
                with self.assertRaises(HTTPError) as error:
                    urlopen(f'http://127.0.0.1:{service.PORT}/media/../outside.wav')
                self.assertEqual(error.exception.code, 404)
                with self.assertRaises(ValueError):
                    service.scene_image('../escape.png')
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                service.ROOT, service.PORT = original_root, original_port
