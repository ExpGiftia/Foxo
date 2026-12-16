"""Regression checks for the portable client and upstream integration."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from foxo.config import DEFAULT_CONFIG, config
from foxo.ui import theme
from installer.build_installer import collect_app_files


class IntegrationTests(unittest.TestCase):
    def test_installer_excludes_unrelated_dist_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('Foxo.exe', 'config.json', 'Foxo-Setup.exe', 'client.log'):
                (Path(tmp) / name).touch()
            self.assertEqual([row[0] for row in collect_app_files(tmp)],
                             ['Foxo.exe', 'LICENSE', 'NOTICE'])

    def test_optional_features_are_off_by_default(self):
        self.assertFalse(DEFAULT_CONFIG['diagnostic_logging'])
        self.assertFalse(DEFAULT_CONFIG['clipboard_enabled'])

    def test_theme_switch_preserves_original_palette(self):
        with patch.dict(config, ui_theme='soft_porcelain'):
            self.assertEqual(theme.tqss('background: #FAF8F5'), 'background: #FFF8F2')
            config['ui_theme'] = 'classic'
            self.assertEqual(theme.tqss('background: #FAF8F5'), 'background: #FAF8F5')
