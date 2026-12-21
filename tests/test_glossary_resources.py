import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

from foxo import glossary_resources as resources
from foxo.updates import check


class GlossaryResourceTests(unittest.TestCase):
    def test_slow_stream_and_oversized_metadata(self):
        response = MagicMock()
        response.raw.read1.return_value = b'x'
        with patch.object(resources.time, 'monotonic', side_effect=[0, 1, 2, 3]):
            with self.assertRaisesRegex(resources.ResourceError, '超时'):
                list(resources.response_chunks(response, 3, 16))
        response.raw.read1.return_value = b'123'
        with self.assertRaisesRegex(resources.ResourceError, '上限'):
            list(resources.response_chunks(response, float('inf'), 2))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / 'data'
        self.source = self.root / resources.PACK_NAME
        files = {name: ('text ' + name).encode() for name in resources.DICTIONARIES}
        with ZipFile(self.source, 'w') as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        self.payload = self.source.read_bytes()
        self.digest = hashlib.sha256(self.payload).hexdigest()
        metadata = {n: (len(b), hashlib.sha256(b).hexdigest()) for n, b in files.items()}
        constants = patch.multiple(resources, PACK_BYTES=len(self.payload),
                                   PACK_SHA256=self.digest, DICTIONARIES=metadata)
        constants.start()
        self.addCleanup(constants.stop)

    def test_install_preserves_edits_and_reuses_completed_setup_offline(self):
        self.data.mkdir()
        edited = self.data / 'game_dict.json'
        edited.write_text('{}')
        resources.install(self.data, self.source)
        self.assertEqual(edited.read_text(), '{}')
        self.assertEqual(resources.missing_files(self.data), [])
        with patch.object(resources.requests, 'get', side_effect=AssertionError):
            resources.install(self.data, 'https://example.invalid/pack')
        self.assertEqual(resources.nearby_pack(self.root / 'Foxo'), self.source)

    def test_corruption_or_interruption_publishes_no_files(self):
        self.source.write_bytes(self.payload[:-1])
        with self.assertRaises(resources.ResourceError):
            resources.install(self.data, self.source)
        self.source.write_bytes(self.payload)
        with self.assertRaises(InterruptedError):
            resources.install(self.data, self.source, lambda _: self.interrupt())
        self.assertEqual(len(resources.missing_files(self.data)), 3)
        self.assertEqual(list(self.data.iterdir()), [])

    @staticmethod
    def interrupt():
        raise InterruptedError

    def test_mirror_may_repackage_but_cannot_change_the_glossary(self):
        buf = io.BytesIO()
        with ZipFile(buf, 'w') as archive:
            archive.writestr('game_dict.json', b'changed')
        blob = buf.getvalue()
        with patch.object(resources, '_download', return_value=blob):
            with self.assertRaises(resources.ResourceError):
                resources.install(self.data, 'https://example.invalid',
                                  mirror_digest=hashlib.sha256(blob).hexdigest())
        self.assertEqual(len(resources.missing_files(self.data)), 3)

    def mirror(self, response, cdk='', settings=None, status=200):
        reply = MagicMock()
        reply.__enter__.return_value = reply
        reply.status_code = status
        reply.raw.read1.side_effect = [json.dumps(response).encode(), b'']
        with patch.object(resources.requests, 'get', return_value=reply) as fetch:
            result = check(self.root, 'glossary', {'glossary_mirror': settings or {'rid': 'Demo'}}, cdk)
        return result, fetch.call_args

    def test_full_download_request_and_optional_fields(self):
        url = 'https://example.invalid/download'
        result, call = self.mirror({'code': 0, 'data': {'version_name': 'v1', 'url': url,
                                  'sha256': self.digest, 'update_type': 'full'}},
                                  'test-key', {'rid': 'Demo', 'channel': 'beta'})
        self.assertEqual((result.source, result.digest), (url, self.digest))
        self.assertEqual(call.kwargs['params'], {'channel': 'beta', 'cdk': 'test-key'})
        self.assertFalse(call.kwargs['allow_redirects'])
        result, call = self.mirror({'code': 0, 'data': {'version_name': 'v1'}})
        self.assertIsNone(result.source)
        self.assertEqual(call.kwargs['params'], {})

    def test_mirror_errors_and_incomplete_metadata(self):
        for code, status in [(7001, 403), (7002, 403), (8001, 404), (7003, 200)]:
            with self.subTest(code=code), self.assertRaises(resources.ResourceError):
                self.mirror({'code': code}, status=status)
        for extra in [{'update_type': 'incremental', 'sha256': self.digest}, {'sha256': 'bad'}]:
            with self.subTest(extra=extra), self.assertRaises(resources.ResourceError):
                self.mirror({'code': 0, 'data': {'url': 'https://example.invalid',
                                                  'version_name': 'v1', **extra}})
