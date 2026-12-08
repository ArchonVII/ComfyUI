import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import download_weights


class ModelDownloadTests(unittest.TestCase):
    def test_reassembles_ranges_and_reuses_verified_file(self):
        expected = b'verified model weights'
        digest = hashlib.sha256(expected).hexdigest()

        def serve_range(_url, start, end, path):
            path.write_bytes(expected[start:end + 1])

        with TemporaryDirectory() as folder, patch.object(download_weights, 'CHUNK_BYTES', 7):
            model = Path(folder) / 'model.safetensors'
            with patch.object(download_weights, 'download_range', side_effect=serve_range) as fetch:
                download_weights.download_weight('https://example.invalid/model', model, len(expected), digest)
                self.assertEqual(model.read_bytes(), expected)
                self.assertEqual(fetch.call_count, 4)
                download_weights.download_weight('https://example.invalid/model', model, len(expected), digest)
                self.assertEqual(fetch.call_count, 4)

    def test_checksum_failure_keeps_existing_weights(self):
        expected = b'new model weights'
        digest = hashlib.sha256(expected).hexdigest()

        def serve_corrupt_range(_url, start, end, path):
            path.write_bytes(b'x' * (end - start + 1))

        with TemporaryDirectory() as folder:
            model = Path(folder) / 'model.safetensors'
            model.write_bytes(b'existing model')
            with patch.object(download_weights, 'download_range', side_effect=serve_corrupt_range):
                with self.assertRaisesRegex(RuntimeError, 'Checksum mismatch'):
                    download_weights.download_weight('https://example.invalid/model', model, len(expected), digest)
            self.assertEqual(model.read_bytes(), b'existing model')
            self.assertEqual(list(model.parent.iterdir()), [model])
