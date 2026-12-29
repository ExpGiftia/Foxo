"""Optional Japanese OCR translations. Keep the key outside the portable app."""

import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


CONTEXT = b'Foxo/glossary/v1/azur_promilia/ja/zh-CN'


def key_path():
    root = os.environ.get('LOCALAPPDATA')
    return (Path(root) if root else Path.home() / '.local' / 'share') / 'Foxo' / 'keys' / 'azur_promilia.key'


ENGLISH_CONTEXT = b'Foxo/glossary/v1/azur_promilia/ja/en'


def english_path():
    return key_path().parent.parent / 'glossaries' / 'ja_en.fgx'


def read_glossary(path, *, context=CONTEXT):
    """Only authenticated entries are eligible for local matching."""
    try:
        key = key_path()
        if not key.is_file() or not path.is_file():
            return {}
        if key.stat().st_size != 32 or not 28 < path.stat().st_size <= 32 * 1024 * 1024:
            raise ValueError('Invalid resource size')
        data = path.read_bytes()
        content = AESGCM(key.read_bytes()).decrypt(data[:12], data[12:], context)
        pairs = json.loads(content)
        if not isinstance(pairs, dict) or not all(
            source.strip() and isinstance(target, str) and target.strip()
            for source, target in pairs.items()
        ):
            raise ValueError('Invalid dictionary')
        return pairs
    except (InvalidTag, OSError, ValueError):
        print('[GamePack] 加密扩展词库校验失败，使用基础词库。')
        return {}
