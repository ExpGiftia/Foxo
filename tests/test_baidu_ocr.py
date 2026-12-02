"""Offline contract tests for the Baidu relay and the desktop F8 path."""
import base64
import json
import unittest
from io import BytesIO
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import numpy as np
from PIL import Image

from deploy.baidu_ocr import server
from foxo import ocr_cloud
from foxo.config import config
from foxo.ocr_baidu import BaiduRelay
from foxo.ui.settings_window import SettingsWindow


class BaiduTests(unittest.TestCase):
    def setUp(self):
        self.provider = server.Baidu("mock-app", "mock-secret")
        self.app = server.application(self.provider, "mock-relay")
        self.relay = BaiduRelay("https://relay.invalid/ocr/baidu", "mock-relay")
        self.frame = np.zeros((32, 64, 3), dtype=np.uint8)

    def invoke(self, raw, bearer="mock-relay"):
        start = Mock()
        body, = self.app({"PATH_INFO": "/ocr/baidu", "REQUEST_METHOD": "POST",
                          "CONTENT_TYPE": "image/jpeg", "CONTENT_LENGTH": str(len(raw)),
                          "HTTP_AUTHORIZATION": "Bearer " + bearer,
                          "wsgi.input": BytesIO(raw)}, start)
        return start.call_args.args[0], json.loads(body)

    def test_desktop_to_relay_to_baidu(self):
        seen = []
        def post(url, **args):
            seen.append(url)
            self.assertFalse(args["allow_redirects"])
            if url == self.relay.url:
                self.assertEqual(args["headers"]["Authorization"], "Bearer mock-relay")
                status, data = self.invoke(args["data"])
                return Mock(status_code=int(status[:3]), json=lambda: data)
            if url == server.TOKEN_URL:
                self.assertEqual(args["data"], {"grant_type": "client_credentials",
                                 "client_id": "mock-app", "client_secret": "mock-secret"})
                data = {"access_token": "mock-access", "expires_in": 3600}
            else:
                self.assertEqual(url, server.OCR_URL)
                self.assertEqual(args["params"], {"access_token": "mock-access"})
                form = parse_qs(args["data"])
                self.assertEqual(form["language_type"], ["JAP"])
                self.assertEqual(form["probability"], ["true"])
                image = Image.open(BytesIO(base64.b64decode(form["image"][0])))
                self.assertEqual((image.format, image.size), ("JPEG", (64, 32)))
                data = {"words_result": [{"words": "設定", "probability": {"average": .94},
                         "location": {"left": 4, "top": 3, "width": 20, "height": 10}}]}
            return Mock(status_code=200, json=lambda: data)
        with patch.object(server.requests, "post", side_effect=post):
            for _ in range(2):
                self.assertEqual(ocr_cloud.recognize(self.frame, "ja", self.relay),
                                 [([[4, 3], [24, 3], [24, 13], [4, 13]], "設定", .94)])
        self.assertEqual(seen.count(server.TOKEN_URL), 1)

    def test_relay_rejects_before_using_quota(self):
        with patch.object(server.requests, "post") as post:
            self.assertEqual(self.invoke(b"x", "wrong")[0], "401 Unauthorized")
            self.assertEqual(self.invoke(b"invalid jpeg")[0], "400 Bad Request")
            with self.assertRaises(ValueError):
                BaiduRelay("http://relay.invalid/", "mock")
            with self.assertRaises(ValueError):
                self.relay.recognize(self.frame[:5], "ja")
            post.assert_not_called()

    def test_invalid_token_once_then_quota_error(self):
        responses = [{"access_token": "first", "expires_in": 1000}, {"error_code": 110},
                     {"access_token": "second", "expires_in": 1000}, {"error_code": 17}]
        with patch.object(server.requests, "post", side_effect=[
                Mock(status_code=200, json=Mock(return_value=r)) for r in responses]) as post:
            self.assertEqual(self.provider.recognize("form"), ("502 Bad Gateway", {"error_code": 17}))
            self.assertEqual(post.call_args_list[-1].kwargs["params"], {"access_token": "second"})
            self.assertEqual(post.call_count, 4)

    def test_provider_only_sent_on_opted_in_manual_refresh(self):
        ui = Mock(running=True, worker=None)
        ui.settings_panel.baidu_relay_token = "mock-relay"
        ui.settings_panel.cloud_ocr_key = "unrelated-google-key"
        ui.overlay.is_user_hidden.return_value = False
        with patch.dict("os.environ", FOXO_BAIDU_RELAY_URL=self.relay.url), patch.dict(
                config, cloud_ocr_provider="baidu", cloud_ocr_on_refresh=True):
            SettingsWindow.force_refresh_translation(ui, allow_cloud=False)
            ui.dispatch_worker.assert_called_with(force_refresh=True, cloud_ocr_key=None)
            SettingsWindow.force_refresh_translation(ui)
            ui.dispatch_worker.assert_called_with(force_refresh=True, cloud_ocr_key=self.relay)
