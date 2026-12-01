"""Korean source selection and synthetic menu regression tests."""
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from foxo import ocr_winrt
from foxo.translation import build_ai_system_prompt, lookup_glossary_exact
from foxo.worker import _run_ocr_on_image, _should_translate


class KoreanMenuTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / 'fixtures' / 'korean-menu.png'
        with Image.open(path) as image:
            self.menu = np.array(image.convert('RGB'))

    def test_missing_recognizer(self):
        with patch.object(ocr_winrt, 'has_language', return_value=False):
            with self.assertRaisesRegex(RuntimeError, '韩语'):
                _run_ocr_on_image(self.menu, 'ko', 'window')

    def test_glossary_and_filter(self):
        with patch('foxo.translation.game_dict', {'설정': '日服占位'}):
            self.assertIsNone(lookup_glossary_exact('설정', src='ko'))
            self.assertNotIn('日服占位', build_ai_system_prompt('ko', 'zh-CN'))
        for label in ('설정', '확인', '보상 120개'):
            self.assertTrue(_should_translate(label, 'ko', 'zh-CN'))

    @unittest.skipUnless(ocr_winrt.has_language('ko'), 'Windows Korean OCR required')
    def test_recognize_menu(self):
        lines, _ = _run_ocr_on_image(self.menu, 'ko', 'window')
        text = ''.join(line[1] for line in lines).replace(' ', '')
        for label in ('설정', '확인', '보상120개'):
            self.assertIn(label, text)
