import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from foxo.game_pack import GamePackManager
from foxo.sealed_glossary import CONTEXT, read_glossary


class SealedGlossaryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.asset = self.root / 'assets/glossaries/azur_promilia.fgx'
        self.asset.parent.mkdir(parents=True)
        self.key = self.root / 'private.key'
        key_path = patch('foxo.sealed_glossary.key_path', return_value=self.key)
        key_path.start()
        self.addCleanup(key_path.stop)
        key = AESGCM.generate_key(256)
        self.key.write_bytes(key)
        nonce = os.urandom(12)
        pairs = {'例題': '示例', '残り{0}回': '剩余{0}次', '基本': '扩展', '選択': '选择'}
        content = json.dumps(pairs).encode()
        self.asset.write_bytes(nonce + AESGCM(key).encrypt(nonce, content, CONTEXT))

    def test_missing_wrong_key_and_tampered_data(self):
        self.assertEqual(read_glossary(self.asset)['例題'], '示例')
        data = self.asset.read_bytes()
        self.asset.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        self.assertEqual(read_glossary(self.asset), {})
        self.asset.write_bytes(data)
        self.key.write_bytes(os.urandom(32))
        self.assertEqual(read_glossary(self.asset), {})
        self.key.unlink()
        self.assertEqual(read_glossary(self.asset), {})

    def test_pack_precedence_reload_and_prompt_isolation(self):
        packs = self.root / 'packs'
        packs.mkdir()
        name = 'azur_promilia.json'
        (packs / name).write_text(json.dumps({'terms': {'基本': '基础'}}), encoding='utf8')
        local = self.root / 'local_glossaries'
        local.mkdir()
        (local / name).write_text(json.dumps({'選択': '自定义'}), encoding='utf8')
        with patch('foxo.game_pack.BUNDLE_DIR', self.root):
            manager = GamePackManager(str(packs))
            pack = manager.get_pack('azur_promilia')
            self.assertEqual(pack.match('基本'), '基础')
            self.assertEqual(pack.match('選択'), '自定义')
            self.assertEqual(pack.match('残り42回'), '剩余42次')
            self.assertNotIn('例題', pack.terms)
            self.assertNotIn('例題', json.dumps(pack.raw_data, ensure_ascii=False))
            self.key.unlink()
            manager.reload()
            self.assertIsNone(manager.get_pack('azur_promilia').match('例題'))
            self.assertEqual(manager.get_pack('azur_promilia').match('選択'), '自定义')
