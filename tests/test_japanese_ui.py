import unittest

from foxo.game_pack import GamePack
from foxo.japanese_ui import UI_LABELS


class JapaneseUiTests(unittest.TestCase):
    def setUp(self):
        self.pack = GamePack('azur_promilia', {'meta': {'src_lang': 'ja'}})

    def test_labels_and_numbers(self):
        for source, expected in UI_LABELS.items():
            with self.subTest(source=source):
                text = source.format(13, 27)
                self.assertEqual(self.pack.literal_translation(text), expected.format(13, 27))

    def test_ocr_variations(self):
        for text, expected in [('ゲ-ムに戻る', '返回游戏'), ('画 面 設 定', '画面设置'),
                               ('残り １２ 分 ３ 秒', '剩余12分3秒'),
                               ('会心ダメージ－５．５％', '暴击伤害-5.5%'),
                               ('残り回数： ３／５', '剩余次数:3/5')]:
            self.assertEqual(self.pack.match_term(text), expected)
            self.assertEqual(self.pack.literal_translation(text), expected)

    def test_no_unsafe_join(self):
        for text in ('画面\n設定', '残り1 2秒', '会心率±10%', '会心率+5%追加', '会心率5%', '123'):
            self.assertIsNone(self.pack.literal_translation(text))

    def test_custom_and_pack_priority(self):
        pack = GamePack('azur_promilia', {'terms': {'画面設定': '显示选项'}})
        self.assertEqual(pack.literal_translation('画面 設定'), '显示选项')
        pack.local_terms['画面設定'] = '画面选项'
        self.assertEqual(pack.literal_translation('画面 設定'), '画面选项')

    def test_language_and_pack_scope(self):
        for name, lang in [('other', 'ja'), ('azur_promilia', 'ko')]:
            pack = GamePack(name, {'meta': {'src_lang': lang}})
            self.assertIsNone(pack.literal_translation('画面設定'))
