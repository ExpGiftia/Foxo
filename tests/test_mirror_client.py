import hashlib
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from PySide6.QtGui import QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from foxo.config import config
from foxo.glossary_resources import ResourceError
from foxo.ui.settings_window import SettingsPanel
from foxo.ui.update_window import UpdateWindow
from foxo.updates import check, file_hash, restart_replacement, stage_client


class MirrorClientTests(unittest.TestCase):
    def test_failed_start_restores_previous_executable(self):
        for failure in ('rejected', 'crashed', 'hung', 'before_entry', 'early_zero', 'ready_crash'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target, backup, receipt = root / 'Foxo.exe', root / 'previous.exe', root / 'startup-12345678'
                target.write_bytes(b'MZ-broken')
                backup.write_bytes(b'previous')
                receipt.mkdir()
                real_popen = subprocess.Popen
                launches = []
                def launch(args, **kwargs):
                    if args[0] != str(target):
                        return real_popen(args, **kwargs)
                    launches.append(target.read_bytes())
                    if len(launches) == 2:
                        return
                    if failure == 'rejected':
                        raise OSError('fixture: invalid executable')
                    if failure == 'early_zero':
                        return real_popen([sys.executable, '-c', 'raise SystemExit(0)'])
                    if failure == 'ready_crash':
                        (receipt / 'ready').touch()
                        (receipt / 'starting').touch()
                        return real_popen([sys.executable, '-c', 'raise SystemExit(27)'])
                    if failure != 'before_entry':
                        (receipt / 'starting').touch()
                    cmd = 'raise SystemExit(22)' if failure == 'crashed' else 'import time;time.sleep(30)'
                    return real_popen([sys.executable, '-c', cmd])
                with patch('subprocess.Popen', side_effect=launch), self.assertRaisesRegex(ResourceError, '已恢复'):
                    with patch('foxo.updates._require_signed'):
                        restart_replacement(target, backup, file_hash(target), receipt, timeout=0.6)
                self.assertEqual(launches, [b'MZ-broken', b'previous'])
                self.assertEqual(target.read_bytes(), b'previous')

    def test_settings_and_dialog(self):
        app = QApplication.instance() or QApplication([])
        with patch.dict(config, client_update_source='github'), patch('foxo.ui.settings_window.save_config'):
            panel = SettingsPanel(logo_icon=QIcon())
            panel._switch_tab('update')
            source = panel._content_frame.findChild(QComboBox)
            entry = panel._content_frame.findChild(QLineEdit)
            self.assertTrue(entry.isHidden())
            source.setCurrentIndex(source.findData('mirror'))
            self.assertFalse(entry.isHidden())
            entry.setText('test-key')
            self.assertEqual(panel.update_cdk, 'test-key')
            self.assertNotIn('test-key', str(config))
            dialog = UpdateWindow(Path.cwd(), config, panel, panel.update_cdk)
            self.assertEqual(dialog.kind.currentData(), 'client')
            self.assertEqual(dialog.cdk.echoMode(), QLineEdit.Password)
            self.assertEqual(dialog.cdk.text(), 'test-key')
            dialog.reject()
            self.assertTrue(dialog.cancel.is_set())
            source.setCurrentIndex(source.findData('github'))
            self.assertTrue(entry.isHidden())
            panel.close()
            app.processEvents()

    def test_source_and_key_gate(self):
        settings = {'client_update_source': 'mirror', 'update_catalog_url': 'https://example.invalid/catalog'}
        info = {'version_name': 'v99', 'url': 'https://example.invalid/file', 'sha256': '1'*64}
        with patch('foxo.updates.mirror_latest', return_value=info) as fetch, patch('foxo.updates.from_catalog') as direct:
            self.assertIsNone(check(Path.cwd(), 'client', settings).source)
            self.assertEqual(check(Path.cwd(), 'client', settings, 'test-key').source, info['url'])
            self.assertEqual(fetch.call_args.args, ({'rid':'Foxo','os':'win','arch':'x64','channel':'stable'}, 'test-key', ''))
            info.pop('url')
            self.assertIsNone(check(Path.cwd(), 'client', settings, 'test-key').source)
            direct.assert_not_called()

    def test_confirmed_mirror_update(self):
        app = QApplication.instance() or QApplication([])
        def finish(dialog):
            deadline = time.monotonic() + 5
            while dialog.timer.isActive() and time.monotonic() < deadline:
                QTest.qWait(20)
            self.assertFalse(dialog.timer.isActive())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / 'portable.zip'
            with ZipFile(package, 'w') as archive:
                archive.writestr('Foxo-v99/Foxo.exe', b'MZ-test')
            info = {'url': package, 'version_name': 'v99', 'sha256': hashlib.sha256(package.read_bytes()).hexdigest()}
            with patch('foxo.updates.mirror_latest', return_value=info) as api, patch(
                    'foxo.ui.update_window.start_client_update') as handoff:
                dialog = UpdateWindow(root, {'client_update_source': 'mirror'}, None, 'session-key')
                dialog.lookup()
                finish(dialog)
                self.assertEqual(api.call_args.args[1], '')
                self.assertTrue(dialog.controls[-1].isEnabled())
                exe = root / 'Foxo.exe'
                exe.write_bytes(b'MZ-old')
                with patch('sys.frozen', True, create=True), patch('sys.executable', str(exe)):
                    dialog.apply()
                    finish(dialog)
                self.assertTrue(dialog.restart)
                self.assertEqual(api.call_args.args[1], 'session-key')
                staged = root / '.foxo-client-update' / 'next.exe'
                self.assertEqual(staged.read_bytes(), b'MZ-test')
                handoff.assert_called_once_with(root, staged, hashlib.sha256(b'MZ-test').hexdigest(), 'v99')
                app.processEvents()

    def test_portable_package_preserves_user_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'update.zip'
            target = root / 'next.exe'
            payload = b'MZ-test'
            with ZipFile(archive, 'w') as z:
                z.writestr('Foxo-win-x64/Foxo.exe', payload)
                z.writestr('../config.json', b'unrelated')
            self.assertEqual(stage_client(archive, target), hashlib.sha256(payload).hexdigest())
            self.assertEqual(target.read_bytes(), payload)
            self.assertFalse((root / 'config.json').exists())
            with ZipFile(archive, 'a') as z:
                z.writestr('Foxo.exe', b'MZ-duplicate')
            with self.assertRaises(ResourceError):
                stage_client(archive, target)
            self.assertEqual(target.read_bytes(), payload)
