import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import numpy as np

from foxo import worker
from foxo.config import backup_api_error, config


class TestBackupAPI(unittest.TestCase):
    def enter(self, manager):
        result = manager.start()
        self.addCleanup(manager.stop)
        return result

    def test_only_uncached_text_reaches_backup(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                received.append((self.path, self.headers.get('Authorization'), body))
                response = {'choices': [{'message': {'content': json.dumps({'0': '新菜单'})}}]}
                data = json.dumps(response).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        backup = dict(enabled=True, base_url=f'http://127.0.0.1:{server.server_port}/v1',
                      api_key='backup-test-only', model='backup-model')

        frame = np.zeros((450, 460, 3), dtype=np.uint8)
        labels = ('画面切替', 'テスト済み', 'テスト追加', 'テスト追加')
        lines = [([[10,y],[130,y],[130,y+30],[10,y+30]], text, 1.0)
                 for y, text in zip((10, 120, 230, 340), labels)]
        w = worker.TranslationWorker('ja', 'zh-CN', mode='region', region=(35, 50, 460, 450),
                                     provider='mymemory', force_refresh=True)
        results, errors, cache = [], [], {'テスト済み': '缓存结果'}
        w.result_ready.connect(lambda box, text, style: results.append((box, text, style)))
        w.finished_error.connect(errors.append)
        worker.reset_dedup_state()
        self.addCleanup(worker.reset_dedup_state)

        def store(texts, translations, *args, **kwargs):
            cache.update(zip(texts, translations))

        self.enter(patch.dict(config, glossary_miss_api=backup, ai={'api_key': 'primary-test-only'}))
        self.enter(patch.object(worker, '_HAS_DXGI', False))
        self.enter(patch.object(w, '_safe_capture_region', return_value=frame))
        self.enter(patch.object(worker, '_run_ocr_on_image', return_value=(lines, 1.0)))
        self.enter(patch.object(worker, 'lookup_glossary_exact', side_effect=lambda s, dest=None: {'画面切替': '切换画面'}.get(s)))
        self.enter(patch.object(worker, '_cache_get_batch',
                                side_effect=lambda texts, *_: ([cache.get(t) for t in texts], None)))
        self.enter(patch.object(worker, '_cache_put_batch', side_effect=store))
        w.run()
        self.assertEqual(errors, [])
        self.assertEqual([r[1] for r in results], ['切换画面', '缓存结果', '新菜单', '新菜单'])
        self.assertEqual(len(received), 1)
        path, auth, body = received[0]
        self.assertEqual((path, auth, body['model']), ('/v1/chat/completions', 'Bearer backup-test-only', 'backup-model'))
        self.assertEqual(json.loads(body['messages'][1]['content']), {'0': 'テスト追加'})
        self.assertNotIn('Glossary', body['messages'][0]['content'])
        self.assertNotIn('切替', str(body))
        worker.reset_dedup_state()
        w.run()
        self.assertEqual(cache['テスト追加'], '新菜单')
        self.assertEqual(len(received), 1)

    def test_invalid_backup_and_loopback(self):
        settings = dict(model='test', api_key='', base_url='http://[::1]:8000/v1')
        self.assertFalse(backup_api_error(settings))
        self.assertTrue(backup_api_error(dict(settings, base_url='http://relay.example/v1', api_key='mock')))
        for url in ('', 'https://localhost.example/v1', 'https://host:bad/v1', 'https://host/v1?key=1'):
            self.assertTrue(backup_api_error(dict(settings, base_url=url)))
