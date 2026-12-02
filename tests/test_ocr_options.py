import base64
import hashlib
import tempfile
import unittest
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import numpy as np
from PIL import Image

from foxo import ocr_cloud, ocr_models, worker
from foxo.config import config
from foxo.ui.settings_window import SettingsWindow


class TestOcrOptions(unittest.TestCase):
    def test_optional_download_rejects_corruption_and_reuses_verified_weights(self):
        payload = b'valid test contents'
        response = MagicMock(status_code=200, headers={})
        model = replace(ocr_models.RECOGNIZERS['mobile'], sha256=hashlib.sha256(payload).hexdigest())
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            ocr_models.RECOGNIZERS, mobile=model
        ), patch.object(ocr_models.requests, 'get', return_value=response) as get:
            path = Path(folder, model.filename)
            path.write_bytes(b'previous contents')
            response.iter_content.return_value = [b'incomplete']
            with self.assertRaisesRegex(RuntimeError, 'SHA-256'):
                ocr_models.download_v5_rec_model(folder, variant='mobile')
            self.assertEqual(path.read_bytes(), b'previous contents')
            response.iter_content.return_value = [payload]
            self.assertEqual(ocr_models.download_v5_rec_model(folder, variant='mobile'), str(path))
            self.assertTrue(get.call_args.args[0].endswith('/' + path.name))
            get.reset_mock()
            self.assertEqual(ocr_models.download_v5_rec_model(folder, variant='mobile'), str(path))
            get.assert_not_called()
            self.assertTrue(Path(ocr_models.download_v5_rec_model(folder, variant='ja_ui')).is_file())
            get.assert_not_called()
            with patch.dict(config, ocr_rec_variant='mobile'):
                self.assertEqual(ocr_models.get_v5_rec_path(folder), str(path))

    def test_server_uses_bundled_japanese_model_even_with_legacy_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(ocr_models.requests, 'get') as get:
            Path(folder, 'ch_PP-OCRv5_rec_server.onnx').write_bytes(b'legacy cache')
            with patch.dict(config, ocr_rec_variant='server'):
                path = Path(ocr_models.download_v5_rec_model(folder))
            self.assertEqual(path.name, 'PP-OCRv5_server_rec_ja_ui.onnx')
            self.assertEqual(path.parent.name, 'ocr_assets')
            get.assert_not_called()

    def test_cpu_preset_preserves_directml_preference(self):
        with patch.dict(config, ocr_rec_variant='cpu_fast', use_directml=True):
            self.assertFalse(ocr_models.directml_requested())
            config['ocr_rec_variant'] = 'mobile'
            self.assertTrue(ocr_models.directml_requested())

    def test_legacy_engine_always_migrates_to_local_v5(self):
        import json
        from foxo import config as cfg

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, 'config.json')
            for engine in ('auto', 'winrt', 'rapidocr', 'rapidocr_v5'):
                path.write_text(json.dumps({'ocr_engine': engine, 'winrt_scale': 1.5,
                                            'cloud_ocr_on_refresh': True}), encoding='utf8')
                with patch.object(cfg, 'CONFIG_FILE', str(path)):
                    loaded = cfg.load_config()
                self.assertEqual(loaded['ocr_engine'], 'rapidocr_v5')
                self.assertEqual(loaded['ocr_rec_variant'], 'ja_ui')
                self.assertTrue(loaded['cloud_ocr_on_refresh'])
                self.assertNotIn('winrt_scale', loaded)

    def test_missing_v5_does_not_silently_use_another_recognizer(self):
        with patch.dict(config, ocr_engine='rapidocr_v5', ocr_rec_variant='ja_ui'), patch.object(worker, 'get_v5_rec_path', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'PP-OCRv6'):
                worker._get_ocr()

    def test_missing_model_keeps_settings_visible_without_starting_capture(self):
        ui = Mock(running=False)
        ui.isVisible.return_value = True
        with patch.dict(config, ocr_rec_variant='ja_ui'), patch('foxo.ui.settings_window.get_v5_rec_path', return_value=None):
            SettingsWindow.start_translation(ui)
        self.assertFalse(ui.running)
        self.assertIn('PP-OCRv6', ui.status_label.setText.call_args.args[0])
        ui.hide.assert_not_called()
        ui.check_and_dispatch.assert_not_called()
        ui.tray.showMessage.assert_not_called()

    def test_cloud_image_request_and_line_coordinates(self):
        line_box = {'vertices': [{}, {'x': 28}, {'x': 28, 'y': 24}, {'y': 24}]}
        word = {'boundingBox': line_box, 'symbols': [
            {'text': '設'}, {'text': '定', 'property': {'detectedBreak': {'type': 'LINE_BREAK'}}},
        ]}
        data = {'pages': [{'blocks': [{'paragraphs': [{'words': [word]}]}]}]}
        with patch.object(ocr_cloud.requests, 'post') as post:
            reply = post.return_value.__enter__.return_value
            reply.status_code = 200
            reply.json.return_value = {'responses': [{'fullTextAnnotation': data}]}
            result = ocr_cloud.recognize(np.zeros((32, 64, 3), dtype=np.uint8), 'ja', 'test')
            request = post.call_args.kwargs['json']['requests'][0]
            self.assertEqual(request['imageContext']['languageHints'], ['ja'])
            self.assertEqual(Image.open(BytesIO(base64.b64decode(request['image']['content']))).size, (64, 32))
            self.assertEqual(result, [([[0, 0], [28, 0], [28, 24], [0, 24]], '設定', 1.0)])
            reply.status_code = 429
            with self.assertRaisesRegex(RuntimeError, '429'):
                ocr_cloud.recognize(np.zeros((2, 2, 3), dtype=np.uint8), 'ja', 'test')

    def test_only_manual_opted_in_refresh_dispatches_cloud_key(self):
        ui = Mock(running=True, worker=None)
        ui.settings_panel.cloud_ocr_key = 'example'
        ui.overlay.is_user_hidden.return_value = False
        for enabled, manual, expected in [(False, True, None), (True, False, None), (True, True, 'example')]:
            with self.subTest(enabled=enabled, manual=manual), patch.dict(config, cloud_ocr_on_refresh=enabled):
                SettingsWindow.force_refresh_translation(ui, allow_cloud=manual)
                ui.dispatch_worker.assert_called_with(force_refresh=True, cloud_ocr_key=expected)
                ui.reset_mock()

    def test_region_cloud_result_keeps_screen_offset(self):
        frame = np.zeros((100, 160, 3), dtype=np.uint8)
        line = ([[10, 8], [60, 8], [60, 30], [10, 30]], '設定', 1.0)
        w = worker.TranslationWorker('ja', 'zh-CN', mode='region', region=(35, 50, 160, 100),
                                     provider='mymemory', force_refresh=True, cloud_ocr_key='test')
        results = []
        w.result_ready.connect(lambda box, text, style: results.append((box, text)))
        worker.reset_dedup_state()
        self.addCleanup(worker.reset_dedup_state)
        with patch.object(worker, '_HAS_DXGI', False), patch.object(w, '_safe_capture_region', return_value=frame), \
             patch.object(ocr_cloud, 'recognize', return_value=[line]) as recognize, \
             patch.object(worker, 'lookup_glossary_exact', return_value='设置'), \
             patch.object(worker, '_run_ocr_on_image') as local:
            w.run()
            local.assert_not_called()
            recognize.assert_called_once()
            self.assertEqual(results, [([[45, 58], [95, 58], [95, 80], [45, 80]], '设置')])
