"""Offline Windows x64 client integrity checks. The signing key stays off-device."""
import hashlib
import hmac
import json
import re
import struct
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from packaging.version import Version

from foxo import __version__
from foxo.release_public import PUBLIC_KEY

MAGIC = b'FOXO-SIG-01'
DOMAIN = b'Foxo/windows-x64/stable/client/v1\0'
FOOTER = struct.Struct('>IH11s')
LIBRARIES = (
    'python312.dll', 'PySide6/Qt6Core.dll', 'PySide6/Qt6Gui.dll',
    'PySide6/Qt6Widgets.dll', 'PySide6/plugins/platforms/qwindows.dll',
    'cv2/cv2.pyd', 'onnxruntime/capi/onnxruntime.dll',
)


class IntegrityError(ValueError):
    pass


def digest(stream, length):
    result = hashlib.sha256()
    while length:
        chunk = stream.read(min(length, 1024 * 1024))
        if not chunk:
            raise IntegrityError('Unexpected end of file')
        result.update(chunk)
        length -= len(chunk)
    return result.hexdigest()


def _verify(path, expected, newer, extracted):
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), PUBLIC_KEY)
    with Path(path).open('rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(-FOOTER.size, 2)
        n, m, magic = FOOTER.unpack(stream.read(FOOTER.size))
        length = size - FOOTER.size - n - m
        if magic != MAGIC or not 0 < n <= 4096 or not 8 <= m <= 72 or length < 2:
            raise IntegrityError('Invalid signature footer')
        stream.seek(length)
        manifest, signature = stream.read(n), stream.read(m)
        public.verify(signature, DOMAIN + manifest, ec.ECDSA(hashes.SHA256()))
        info = json.loads(manifest)
        target = info['version']
        if (not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', target)
                or (expected is not None and Version(target) != Version(expected))
                or (newer and Version(target) <= Version(__version__))
                or (not newer and target != __version__)):
            raise IntegrityError('Version mismatch')
        stream.seek(0)
        if info['size'] != length or not hmac.compare_digest(digest(stream, length), info['sha256']):
            raise IntegrityError('Client digest mismatch')
    libs = info['libraries']
    if not isinstance(libs, dict) or set(libs) != set(LIBRARIES):
        raise IntegrityError('Invalid library manifest')
    if extracted is not None:
        root = Path(extracted).resolve(strict=True)
        for name in LIBRARIES:
            file = root / name
            if file.resolve(strict=True) != file:
                raise IntegrityError('Unexpected library link')
            with file.open('rb') as f:
                if not hmac.compare_digest(hashlib.file_digest(f, 'sha256').hexdigest(), libs[name]):
                    raise IntegrityError('Library mismatch: ' + name)
    return target


def verify_client(path, *, expected=None, newer=False, extracted=None):
    try:
        return _verify(path, expected, newer, extracted)
    except IntegrityError:
        raise
    except (InvalidSignature, OSError, ValueError, TypeError, KeyError, struct.error, OverflowError) as exc:
        raise IntegrityError('Missing or invalid release signature') from exc
