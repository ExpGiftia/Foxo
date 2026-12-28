import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from foxo import __version__, integrity as sig, updates


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / 'Foxo.exe'
        self.key = ec.generate_private_key(ec.SECP256R1())
        public = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.enterContext(patch.object(sig, 'PUBLIC_KEY', public))
        self.libraries = {}
        for name in sig.LIBRARIES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            self.libraries[name] = hashlib.sha256(name.encode()).hexdigest()
        self.sign()

    def sign(self, version=__version__, key=None):
        raw = b'MZ-test'
        data = json.dumps(dict(version=version, sha256=hashlib.sha256(raw).hexdigest(),
                               size=len(raw), libraries=self.libraries)).encode()
        signature = (key or self.key).sign(sig.DOMAIN + data, ec.ECDSA(hashes.SHA256()))
        self.file.write_bytes(raw + data + signature + sig.FOOTER.pack(len(data), len(signature), sig.MAGIC))

    def test_signed_launch_and_damaged_runtime(self):
        self.assertEqual(sig.verify_client(self.file, extracted=self.root), __version__)
        path = self.root / sig.LIBRARIES[-1]
        path.write_bytes(b'changed')
        with self.assertRaises(sig.IntegrityError):
            sig.verify_client(self.file, extracted=self.root)
        path.unlink()
        with self.assertRaises(sig.IntegrityError):
            sig.verify_client(self.file, extracted=self.root)

    def test_unsigned_truncated_modified_and_wrong_key(self):
        raw = self.file.read_bytes()
        for data in (b'', b'MZ', raw[:-1], raw + b'x', b'X' + raw[1:],
                     raw[:14] + b'!' + raw[15:], raw[:-25] + bytes([raw[-25] ^ 1]) + raw[-24:]):
            self.file.write_bytes(data)
            with self.assertRaises(sig.IntegrityError):
                sig.verify_client(self.file)
        self.sign(key=ec.generate_private_key(ec.SECP256R1()))
        with self.assertRaises(sig.IntegrityError):
            sig.verify_client(self.file)

    def test_update_binding_and_rollback(self):
        for v in ['0.7.2', __version__, '9.0.0-beta.1']:
            self.sign(v)
            with self.assertRaises(sig.IntegrityError):
                sig.verify_client(self.file, newer=True)
        self.sign('9.0.0')
        self.assertEqual(sig.verify_client(self.file, newer=True, expected='v9.0.0'), '9.0.0')
        with self.assertRaises(sig.IntegrityError):
            sig.verify_client(self.file, newer=True, expected='v9.0.1')

    def test_helper_and_staged_file_checked_before_launch(self):
        helper = self.root / 'FoxoUpdater.exe'
        helper.write_bytes(self.file.read_bytes())
        with patch.object(updates.sys, 'executable', str(helper)), patch.object(updates.subprocess, 'Popen') as launch:
            self.file.write_bytes(b'MZ-fake')
            with self.assertRaises(updates.ResourceError):
                updates.start_client_update(self.root, self.file, updates.file_hash(self.file), '9.0.0')
            launch.assert_not_called()
            self.sign('9.0.0')
            updates.start_client_update(self.root, self.file, updates.file_hash(self.file), '9.0.0')
            launch.assert_called_once()
            helper.write_bytes(b'MZ-fake')
            with self.assertRaises(updates.ResourceError):
                updates.start_client_update(self.root, self.file, updates.file_hash(self.file), '9.0.0')
            launch.assert_called_once()
