import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from foxo import translation as tr
from foxo.config import config
from foxo.game_pack import GamePack
from foxo.local_ai import is_loopback_ai, visible_text


class LocalInferenceTests(unittest.TestCase):
    def test_loopback_scope(self):
        for url in ('http://localhost:11434/v1', 'http://127.0.0.1:1234/v1', 'http://[::1]/v1'):
            self.assertTrue(is_loopback_ai(url))
        for url in ('http://localhost.example/v1', 'http://localhost@other', 'file://localhost', ''):
            self.assertFalse(is_loopback_ai(url))

    def test_model_discovery_and_translation(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def respond(self, data):
                seen.append((self.path, self.headers.get('Authorization')))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def do_GET(self):
                self.respond({'data': [{'id': 'text-embedding-3'}, {'id': 'test-chat'},
                                       {'id': 'test-chat'}, {'id': 'reranker-v1'}]})

            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                self.respond({'choices': [{'message': {'content': '<think>hidden</think>测试'}}]})

        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            base = f'http://127.0.0.1:{server.server_port}/v1'
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(tr._session, 'trust_env', False):
                    self.assertEqual(tr.fetch_ai_models(base), (['test-chat'], ''))
                    self.assertEqual(tr.translate_ai('テスト用の例文', base_url=base, model='test-chat'), '测试')
                self.assertEqual(seen, [('/v1/models', None), ('/v1/chat/completions', None)])
            finally:
                server.shutdown()
                thread.join(2)

    def test_redirect_and_errors_are_not_models(self):
        with patch.object(tr._session, 'get') as get:
            for status in (302, 404, 500):
                get.return_value.status_code = status
                models, error = tr.fetch_ai_models('http://localhost:1234/v1')
                self.assertFalse(models)
                self.assertIn(str(status), error)
                self.assertFalse(get.call_args.kwargs['allow_redirects'])

    def test_stream_ignores_reasoning_before_json_and_callbacks(self):
        raw = '<think>{"0":"wrong"}</think>{"0":"正确"}'
        response = Mock()
        response.iter_lines.return_value = [
            ('data: ' + json.dumps({'choices': [{'delta': {'content': ch}}]})).encode()
            for ch in raw
        ]
        pairs, deltas = [], []
        result, _, err = tr._parse_sse_stream(
            response, time.perf_counter(), on_pair=lambda k, v: pairs.append((k, v)),
            on_delta=deltas.append)
        self.assertFalse(err)
        self.assertEqual(result, '{"0":"正确"}')
        self.assertEqual(''.join(deltas), result)
        self.assertEqual(pairs, [('0', '正确')])

    def test_truncated_and_formatted_output(self):
        self.assertEqual(visible_text('保留<THINK>未结束'), '保留')
        self.assertEqual(visible_text('<think>1<think>2</think>3</think>4'), '4')
        self.assertEqual(visible_text('<color=x>HP < 5</color>'), '<color=x>HP < 5</color>')

    def test_local_batch_preserves_order_without_parallel_fanout(self):
        texts = [str(i) for i in range(28)]
        with patch.object(tr, '_ai_batch_pool') as pool, patch.object(tr, 'translate_ai_chunk') as call:
            call.side_effect = lambda batch, *a, **kw: ({i: 'x'+s for i, s in batch}, None)
            out = tr.translate_ai_batch(texts, base_url='http://localhost:11434/v1', model='test')
            self.assertEqual(out, ['x'+s for s in texts])
            self.assertEqual(call.call_count, 3)
            pool.submit.assert_not_called()

    def test_preset_does_not_reuse_cloud_key_or_late_result(self):
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
        from foxo.ui import settings_window as ui
        app = QApplication.instance() or QApplication([])
        settings = dict(base_url='https://example.org/v1', api_key='example', model='example')
        with patch.dict(config, translation_source='ai', ai=settings), \
                patch.object(ui, 'save_config'), patch.object(ui._ModelFetchThread, 'start'):
            panel = ui.SettingsPanel(logo_icon=QIcon())
            try:
                table = panel._ai_preset_table
                table.cellClicked.emit(panel._ai_preset_rows['本地 LM Studio'], 0)
                worker = panel._model_fetch_thread
                self.assertEqual(worker._base_url, 'http://127.0.0.1:1234/v1')
                self.assertEqual(worker._api_key, '')
                table.cellClicked.emit(panel._ai_preset_rows['OpenRouter'], 0)
                worker.fetched.emit(['late-model'], '')
                self.assertEqual(config['ai']['model'], 'openai/gpt-4o-mini')
                self.assertEqual(panel._ai_model_combo.findText('late-model'), -1)
            finally:
                panel.deleteLater()
                app.processEvents()

    def test_pack_failure_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'pack.json'
            path.write_bytes(b'{}')
            pack = GamePack('test', {'terms': {'猫': '猫咪'}}, file_path=str(path))
            with patch('foxo.game_pack.os.replace', side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    pack.save()
            self.assertEqual(path.read_bytes(), b'{}')
            self.assertEqual(list(path.parent.iterdir()), [path])
            pack.save()
            self.assertEqual(json.loads(path.read_text('utf8')), pack.raw_data)
