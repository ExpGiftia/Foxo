import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from foxo.english_descriptions import ENGLISH_DESCRIPTIONS
from foxo.english_ui import ENGLISH_TERMS
from foxo.game_pack import GamePackManager
from foxo.japanese_ui import UI_LABELS
from foxo.sealed_glossary import CONTEXT, ENGLISH_CONTEXT, english_path, key_path


class EnglishDescriptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(__file__).resolve().parents[1] / 'data' / 'packs'
        cls.chinese = json.loads((folder / 'azur_promilia.json').read_text('utf8'))
        cls.pack = GamePackManager(str(folder)).get_active_pack('en')

    def test_public_glossary_coverage_without_personal_files(self):
        self.assertFalse(self.pack.local_terms)
        self.assertTrue(set(UI_LABELS).union(self.chinese['terms']).issubset(ENGLISH_TERMS))
        self.assertFalse(ENGLISH_DESCRIPTIONS.keys() & ENGLISH_TERMS.keys())
        for entry in self.chinese['entries']:
            source = entry['src']
            with self.subTest(title=entry['title']):
                target = self.pack.terms[source]
                slots = r'\{\d+\}'
                self.assertCountEqual(re.findall(slots, source), re.findall(slots, target))
                self.assertEqual(source.count('%'), target.count('%'))
                self.assertTrue(target.isascii() and target.strip())
                values = [str(n+11) for n in range(12)]
                self.assertEqual(self.pack.match(source.format(*values)), target.format(*values))

    def test_gear_condition_does_not_swap_threshold_and_bonus(self):
        text = 'セット効果（2）：装備者の防御力+13%。装備者の効果命中が50%を超えると、防御力は追加で+17%。'
        self.assertEqual(self.pack.match(text),
                         "2-Piece Bonus: DEF +13%. If the wearer's Effect Hit Rate exceeds 50%, "
                         "gain an additional 17% DEF.")

    def test_wrapped_and_full_width_descriptions(self):
        source = '装備者の攻撃力が１２．５％、\n会心率が７％上昇する。'
        self.assertEqual(self.pack.match(source), "Increases the wearer's ATK by 12.5% and CRIT Rate by 7%.")
        self.assertIsNone(self.pack.match(source.replace('１２', '１\n２')))
        self.assertIsNone(self.pack.match('装備者の攻撃力が12%、会心率が%上昇する。'))
        self.assertEqual(self.pack.match('キヤラクター'), 'Characters')

    def test_reordered_skill_values(self):
        self.assertEqual(self.pack.match('回復を受ける味方のHPが30%以下の時、回復効果が12%上昇する。'),
                         'Healing increases by 12% when the recipient is at or below 30% HP.')
        self.assertEqual(self.pack.match('敵に物理防御力の45%の物理ダメージ《地》を与える。'
                                         '命中時に同調の印《地》を2つ獲得し、操作キャラに物理防御力の25%分の耐久値を持つシールドを付与する（8秒間）。'),
                         'Deal Earth Physical DMG equal to 45% of Physical DEF. On hit, gain 2 Earth Resonance Marks '
                         'and shield the active character for 25% of Physical DEF for 8s.')

    def test_optional_english_file_isolated_and_builtin_first(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, LOCALAPPDATA=root):
            key_path().parent.mkdir(parents=True)
            key = AESGCM.generate_key(bit_length=256)
            key_path().write_bytes(key)
            path = english_path()
            path.parent.mkdir(parents=True)
            data = json.dumps({'試験装備': 'Test Gear', '設定': 'Wrong', '残り{0}回': 'Wrong {0}'}).encode()
            manager = GamePackManager()
            for context in (ENGLISH_CONTEXT, CONTEXT):
                nonce = os.urandom(12)
                path.write_bytes(nonce + AESGCM(key).encrypt(nonce, data, context))
                manager.reload()
                en = manager.get_active_pack('en')
                expected = 'Test Gear' if context == ENGLISH_CONTEXT else None
                self.assertEqual(en.match('試験装備'), expected)
                self.assertEqual(en.match('設定'), 'Settings')
                self.assertEqual(en.match('残り4回'), 'Attempts left: 4')
                self.assertNotIn('試験装備', manager.get_active_terms('en'))
                self.assertNotEqual(manager.get_active_pack('zh-CN').match('試験装備'), 'Test Gear')
