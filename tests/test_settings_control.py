import base64
import unittest
from unittest.mock import Mock, patch

import requests
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from foxo import activation
from foxo.ui.settings_button import SettingsButton


class SettingsControlTests(unittest.TestCase):
    def test_ordinary_click_still_opens_settings(self):
        app = QApplication.instance() or QApplication([])
        button = SettingsButton('gear', 'Settings')
        clicked = Mock()
        button.clicked.connect(clicked)
        with patch('foxo.ui.settings_button.QMessageBox.information'):
            QTest.mouseClick(button, Qt.RightButton)
            QTest.mouseDClick(button, Qt.RightButton)
        QTest.mouseRelease(button, Qt.RightButton)
        clicked.assert_not_called()
        QTest.mouseClick(button, Qt.LeftButton)
        clicked.assert_called_once()
        button.deleteLater()
        app.processEvents()

    def test_malformed_or_wrong_length_key_is_rejected(self):
        for key in ('', '!', '短', 'YQ==', None):
            reply = Mock(status_code=200)
            reply.json.return_value = {'key': key}
            with patch.object(activation.requests, 'post', return_value=reply):
                with self.assertRaisesRegex(ValueError, '无效数据'):
                    activation.redeem('123456')

    def test_network_diagnostics_and_valid_response(self):
        for error, text in [(requests.exceptions.SSLError(), 'HTTPS'), (requests.Timeout(), '超时')]:
            with patch.object(activation.requests, 'post', side_effect=error):
                with self.assertRaisesRegex(ValueError, text):
                    activation.redeem('123456')
        key = base64.urlsafe_b64encode(bytes(range(32))).decode()
        reply = Mock(status_code=200)
        reply.json.return_value = {'key': key}
        with patch.object(activation.requests, 'post', return_value=reply) as post:
            self.assertEqual(activation.redeem('123456'), key)
            self.assertFalse(post.call_args.kwargs['allow_redirects'])
