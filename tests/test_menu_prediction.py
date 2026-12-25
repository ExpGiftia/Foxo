"""End-to-end worker signals with deterministic local frames and no network."""

from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from foxo import config as cfg, worker
from foxo.menu_prediction import fingerprint, MAX_PAGES


def rect(x, y, w=120, h=28):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


class MenuTests(unittest.TestCase):
    def setUp(self):
        worker.reset_dedup_state()
        self.addCleanup(worker.reset_dedup_state)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(cfg.config, menu_prediction=True, enable_cache=False,
                                     ocr_engine='rapidocr', capture_engine='mss',
                                     enable_incremental_ocr=True, temporal_confirm_frames=1,
                                     active_game_pack='none', use_directml=False))
        stack.enter_context(patch.object(worker, '_HAS_DXGI', False))
        stack.enter_context(patch.object(worker, 'lookup_glossary_exact', side_effect={
            '画面設定': '画面设置', '残り12回': '剩余12次', '残り13回': '剩余13次',
            'ゲームに戻る': '返回游戏'}.__getitem__))
        self.events = []
        self.a = np.zeros((385, 641, 3), np.uint8)
        self.a[30:46, 48:112] = 230
        self.a[280:295, 419:477] = 240
        self.b = 255 - self.a
        self.rows = [(rect(25, 22), '画面設定', .99), (rect(390, 272), '残り12回', .99)]

    def scan(self, frame, rows=(), *, force=False, pos=(17, 32), hwnd=1):
        self.events.clear()
        errors = []
        w = worker.TranslationWorker('ja', 'zh-CN', mode='window', target_hwnd=hwnd,
                                     force_refresh=force)
        w.result_ready.connect(lambda b, t, s: self.events.append((t, b)))
        w.finished_error.connect(errors.append)

        def recognize(image, *args, **kwargs):
            self.events.append(('ocr', image.shape))
            return rows, 1

        with patch.object(worker, 'is_window_foreground', return_value=True), \
                patch.object(worker, 'is_window_valid', return_value=True), \
                patch.object(worker, 'get_window_rect', return_value=(*pos, 641, 385)), \
                patch.object(w, '_safe_capture_region', return_value=frame), \
                patch.object(worker, '_run_ocr_on_image', side_effect=recognize):
            w.run()
        self.assertEqual(errors, [])
        return [t for t, _ in self.events]

    def test_persistent_exact_page_and_clear(self):
        from foxo import translate_cache as db
        with tempfile.TemporaryDirectory() as folder, patch.object(db, '_conn', None), \
                patch.object(db, '_CACHE_DB', str(Path(folder) / 'test.sqlite')), \
                patch.dict(cfg.config, enable_cache=True):
            try:
                self.scan(self.a, self.rows)
                self.assertTrue(db._conn)
                db._conn.close()
                db._conn = None
                worker.reset_dedup_state()
                self.assertEqual(self.scan(self.a, hwnd=99), ['画面设置', '剩余12次'])
                worker.reset_dedup_state()
                with patch.dict(cfg.config, enable_cache=False):
                    self.assertIn('ocr', self.scan(self.a, self.rows))
                worker.reset_dedup_state()
                with patch.dict(cfg.config, ocr_engine='winrt'):
                    self.assertIn('ocr', self.scan(self.a, self.rows))
                db.clear()
                worker.reset_dedup_state()
                self.assertIn('ocr', self.scan(self.a, self.rows))
            finally:
                db.clear()

    def test_counter_update_does_not_repaint_partial_menu_before_ocr(self):
        self.scan(self.a, self.rows)
        changed = self.a.copy()
        changed[287, 449] = 0
        events = self.scan(changed, [(rect(24, 28), '残り13回', .99)])
        self.assertEqual(events[0], 'ocr')
        self.assertIn('剩余13次', events)
        self.assertNotIn('剩余12次', events)

    def test_return_to_menu_skips_ocr_and_keeps_screen_coordinates(self):
        self.assertEqual(self.scan(self.a, self.rows), ['ocr', '画面设置', '剩余12次'])
        boxes = self.events[1:]
        self.scan(self.b, [(rect(25, 22), 'ゲームに戻る', .99)])
        self.assertEqual(self.scan(self.a), ['画面设置', '剩余12次'])
        self.assertEqual(self.events, boxes)
        self.assertEqual(self.scan(self.a), [])  # no overlay churn
        self.assertEqual(worker._state.last_texts, ['画面設定', '残り12回'])

    def test_preview_precedes_crop_and_never_shows_old_number(self):
        self.scan(self.a, self.rows)
        changed = self.a.copy()
        changed[287, 449] = 0
        self.assertTrue(worker.menu_text_changed(changed))
        self.scan(self.b, [(rect(25, 22), 'ゲームに戻る', .99)])
        events = self.scan(changed, [(rect(24, 28), '残り13回', .99)])
        self.assertEqual(events[:2], ['画面设置', 'ocr'])
        self.assertNotIn('剩余12次', events)
        self.assertIn('剩余13次', events)
        self.assertLess(self.events[1][1][1], changed.shape[1])

    def test_single_changed_label_and_unknown_page_are_rescanned(self):
        self.scan(self.a, self.rows[1:])
        changed = self.a.copy()
        changed[287, 449] ^= 1
        self.assertEqual(self.scan(changed, [(rect(390, 272), '残り13回', .99)]),
                         ['ocr', '剩余13次'])
        self.assertEqual(self.scan(self.b), ['ocr'])

    def test_force_refresh_stop_and_model_change_invalidate_predictions(self):
        self.scan(self.a, self.rows)
        self.assertIn('ocr', self.scan(self.a, self.rows, force=True))
        self.assertIsNone(worker._state.menu_memory)
        worker.reset_dedup_state()
        self.assertIn('ocr', self.scan(self.a, self.rows))
        cfg.config['ocr_engine'] = 'winrt'
        self.assertIn('ocr', self.scan(self.a, self.rows))
        self.assertIn('ocr', self.scan(self.a, self.rows, hwnd=3))
        self.assertIn('ocr', self.scan(self.a, self.rows, pos=(90, 100), hwnd=3))
        self.assertGreaterEqual(self.events[1][1][0][0], 90)

    def test_disable_and_multi_frame_confirmation(self):
        for args in [dict(menu_prediction=False),
                     dict(enable_temporal_filter=True, temporal_confirm_frames=2)]:
            worker.reset_dedup_state()
            with patch.dict(cfg.config, **args):
                self.scan(self.a, self.rows)
                self.assertIsNone(worker._state.menu_memory)

    def test_bounds_and_edge_pixel(self):
        self.scan(self.a, self.rows)
        memory = worker._state.menu_memory
        old = fingerprint(self.a)
        for k in range(1, MAX_PAGES + 1):
            self.a[-1, -1] = k
            memory.learn(fingerprint(self.a), self.a, worker._state.last_anchored_items, self.rows)
        self.assertNotIn(old, memory.pages)
        self.assertEqual(len(memory.pages), MAX_PAGES)
        self.assertEqual(memory.predict(old, self.a.shape).dirty, [(640, 384, 1, 1)])

    def test_clear_only_selected_pack_and_reject_late_writes(self):
        from foxo import translate_cache as db
        with tempfile.TemporaryDirectory() as folder, patch.object(db, '_conn', None), \
                patch.object(db, '_CACHE_DB', str(Path(folder) / 'menus.db')):
            try:
                epoch = db.menu_epoch()
                db.menu_write('a', b'first', epoch, 'first')
                db.menu_write('b', b'second', epoch, 'second')
                self.assertEqual(db.stats('first')['entries'], 1)
                db.clear('first')
                db.menu_write('a', b'late', epoch, 'first')
                self.assertIsNone(db.menu_read('a', db.menu_epoch()))
                self.assertEqual(db.menu_read('b', db.menu_epoch()), b'second')
                self.assertEqual(db.stats_by_pack(), {'second': 1})
            finally:
                db.clear()

    def test_abort_during_prediction_never_repaints(self):
        self.scan(self.a, self.rows)
        memory = worker._state.menu_memory
        predict = memory.predict

        def reset(*args):
            worker.reset_dedup_state()
            return predict(*args)

        with patch.object(memory, 'predict', side_effect=reset):
            self.assertEqual(self.scan(self.a), [])
        self.assertIsNone(worker._state.menu_memory)
        self.assertIsNone(worker._state.prev_frame)

    def test_clipboard_echo_is_not_learned(self):
        with patch.object(worker, 'lookup_clipboard_echo', return_value='临时回显'):
            self.scan(self.a, self.rows)
        self.assertFalse(worker._state.menu_memory.pages)

    def test_default_path_skips_fingerprinting(self):
        self.assertFalse(cfg.DEFAULT_CONFIG['menu_prediction'])
        with patch.dict(cfg.config, menu_prediction=False), patch.object(worker, 'fingerprint') as fp:
            self.assertEqual(self.scan(self.a, self.rows), ['ocr', '画面设置', '剩余12次'])
            fp.assert_not_called()

    def test_corrupt_persisted_page_falls_back_to_ocr(self):
        from foxo import translate_cache as db
        with patch.dict(cfg.config, enable_cache=True), patch.object(db, 'menu_read', return_value=b'corrupt'), \
                patch.object(db, 'menu_write'):
            self.assertEqual(self.scan(self.a, self.rows), ['ocr', '画面设置', '剩余12次'])
