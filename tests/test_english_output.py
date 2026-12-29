import json
import tempfile
import threading
import unittest
from pathlib import Path
from queue import SimpleQueue
from unittest.mock import patch

from foxo import config as settings
from foxo.config import config
from foxo.english_ui import ENGLISH_TERMS
from foxo.game_pack import pack_manager
from foxo.translation import build_ai_system_prompt, lookup_glossary_exact, translate_one
from foxo.worker import _should_translate


class EnglishOutput(unittest.TestCase):
    def test_load_and_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.json'
            with patch.object(settings, 'CONFIG_FILE', str(path)):
                for lang, expected in [('en', 'en'), ('zh-CN', 'zh-CN'), ('bad', 'zh-CN')]:
                    path.write_text(json.dumps({'dest_lang': lang}), 'utf8')
                    self.assertEqual(settings.load_config()['dest_lang'], expected)

    def test_all_english_labels_and_templates(self):
        with patch.dict(config, dest_lang='en'):
            for source, target in ENGLISH_TERMS.items():
                with self.subTest(key=source):
                    text = source.format(*range(17, 29))
                    self.assertTrue(target.isascii())
                    self.assertTrue(_should_translate(text, 'ja', 'en'))
                    self.assertEqual(pack_manager.literal_translation(text), target.format(*range(17, 29)))
                    self.assertEqual(lookup_glossary_exact(text), target.format(*range(17, 29)))

    def test_language_isolation(self):
        with patch.dict(config, active_game_pack='azur_promilia', dest_lang='en'), \
                patch.dict(settings.game_dict, {'試験文字列': '中文独有词条'}):
            self.assertEqual(translate_one('バッグ', 'ja', 'en'), 'Backpack')
            self.assertEqual(translate_one('バッグ', 'ja', 'zh-CN'), '背包')
            self.assertIsNone(lookup_glossary_exact('試験文字列', dest='en'))
            self.assertNotIn('中文独有词条', build_ai_system_prompt('ja', 'en'))
            self.assertIn('English', build_ai_system_prompt('ja', 'en'))
            self.assertEqual(lookup_glossary_exact('会心ダメージ－５．５％'), 'CRIT DMG -5.5%')
            self.assertFalse(_should_translate('Already in English', 'ja', 'en'))
            self.assertEqual(lookup_glossary_exact('残り45個', dest='en'), '45 left')
            self.assertEqual(lookup_glossary_exact('スタミナ 120/180'), 'Stamina 120/180')
            config['dest_lang'] = 'zh-CN'
            self.assertEqual(lookup_glossary_exact('残り45個'), '剩余45个')

    def test_api_test_uses_selected_language(self):
        from foxo.ui import translation_test_dialog as dialog
        with patch.dict(config, dest_lang='en'), \
                patch.object(dialog, 'translate_mymemory', return_value='Back') as mm, \
                patch.object(dialog, 'translate_ai_chunk', return_value=({0: 'Back'}, '')) as ai:
            for provider in ('mymemory', 'ai'):
                result, _ = dialog._measure(provider, '戻る', {}, SimpleQueue(), threading.Event())
                self.assertEqual(result, 'Back')
            mm.assert_called_once_with('戻る', 'ja', 'en')
            self.assertEqual(ai.call_args.args[2:4], ('ja', 'en'))

    def test_selection_survives_reopening_the_tab(self):
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
        from foxo.ui import settings_window as ui
        app = QApplication.instance() or QApplication([])
        with patch.dict(config, translation_source='mymemory', dest_lang='zh-CN'), \
                patch.object(ui, 'save_config'):
            panel = ui.SettingsPanel(logo_icon=QIcon())
            try:
                panel._target_combo.setCurrentIndex(1)
                self.assertEqual(config['dest_lang'], 'en')
                panel.translation_running = True
                panel._switch_tab('provider')
                self.assertFalse(panel._target_combo.isEnabled())
                self.assertEqual(panel._target_combo.currentData(), 'en')
                panel.translation_running = False
                panel._switch_tab('provider')
                panel._target_combo.setCurrentIndex(0)
                self.assertEqual(config['dest_lang'], 'zh-CN')
            finally:
                panel.deleteLater()
                app.processEvents()
