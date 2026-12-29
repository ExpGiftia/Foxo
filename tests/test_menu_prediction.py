"""End-to-end worker signals with deterministic local frames and no network."""

import hashlib
from contextlib import ExitStack
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from foxo import capture, config as cfg, ocr_models, worker
from foxo.dxgi_capture import merge_nearby_rects
from foxo.game_pack import GamePack
from foxo.menu_prediction import fingerprint, MAX_PAGES
from foxo.ocr_catalog import Recognizer


def rect(x, y, w=120, h=28):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


class MenuTests(unittest.TestCase):
    def setUp(self):
        worker.reset_dedup_state()
        self.addCleanup(worker.reset_dedup_state)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(cfg.config, menu_prediction=True, enable_cache=False,
                                     ocr_rec_variant='ja_ui',
                                     enable_incremental_ocr=True, temporal_confirm_frames=1,
                                     active_game_pack='none', use_directml=False))
        stack.enter_context(patch.object(worker, '_HAS_DXGI', False))
        stack.enter_context(patch.object(worker, 'lookup_glossary_exact', side_effect=lambda text, dest=None: {
            '画面設定': '画面设置', '残り12回': '剩余12次', '残り13回': '剩余13次',
            'ゲームに戻る': '返回游戏'}[text]))
        self.events = []
        self.a = np.zeros((385, 641, 3), np.uint8)
        self.a[30:46, 48:112] = 230
        self.a[280:295, 419:477] = 240
        self.b = 255 - self.a
        self.rows = [(rect(25, 22), '画面設定', .99), (rect(390, 272), '残り12回', .99)]

    def scan(self, frame, rows=(), *, force=False, pos=(17, 32), pid=2):
        self.events.clear()
        errors = []
        w = worker.TranslationWorker('ja', 'zh-CN', mode='window', target_hwnd=1,
                                     target_pid=pid, force_refresh=force)
        w.result_ready.connect(lambda b, t, s: self.events.append((t, b)))
        w.finished_error.connect(errors.append)

        def recognize(image, *args, **kwargs):
            self.events.append(('ocr', image.shape))
            return rows, 1

        with patch.object(worker, 'is_window_valid', return_value=True), \
                patch.object(worker, 'get_window_rect', return_value=(*pos, 641, 385)), \
                patch.object(w, '_safe_capture_region', return_value=frame), \
                patch.object(worker, '_run_ocr_on_image', side_effect=recognize):
            w.run()
        self.assertEqual(errors, [])
        return [t for t, _ in self.events]

    def test_missing_overlay_is_repaired_without_new_ocr(self):
        self.scan(self.a, self.rows)
        overlay = Mock(labels=[], _stale_labels={})
        self.assertTrue(worker.reconcile_menu_overlay(overlay))
        self.assertEqual(self.scan(self.a), ['画面设置', '剩余12次'])
        for text in ['剩余12次', '画面设置']:
            label = Mock()
            label.text.return_value = text
            overlay.labels.append(label)
        self.assertFalse(worker.reconcile_menu_overlay(overlay))
        self.assertEqual(self.scan(self.a), [])

    def test_scene_switch_keeps_previous_menu_and_unknown_page_runs_ocr(self):
        self.scan(self.a, self.rows)
        w = worker.TranslationWorker('ja', 'zh-CN')
        w._clear_overlay_and_state(keep_pages=True)
        self.assertEqual(self.scan(self.a), ['画面设置', '剩余12次'])
        w._clear_overlay_and_state(keep_pages=True)
        self.assertEqual(self.scan(self.b, [(rect(25, 22), 'ゲームに戻る', .99)]),
                         ['ocr', '返回游戏'])
        worker.invalidate_visible_menu()
        self.assertEqual(self.scan(self.a), ['画面设置', '剩余12次'])

    def test_popup_outside_old_boxes_and_after_empty_frame(self):
        self.scan(self.a, self.rows)
        popup = self.a.copy()
        popup[170:174, 240:246] = 255
        self.assertTrue(worker.menu_text_changed(popup))
        self.assertFalse(worker.menu_text_changed(self.a))
        worker.reset_dedup_state()
        self.scan(self.a)
        self.assertIn('ocr', self.scan(popup, [(rect(210, 162), 'ゲームに戻る', .99)]))

    def test_single_character_menu_change_is_not_ocr_jitter(self):
        with patch.object(worker, 'lookup_glossary_exact', side_effect=lambda text, dest=None: {
                '機能を有効にする': '启用功能', '機能を無効にする': '禁用功能'}[text]):
            self.scan(self.a, [(rect(25, 22), '機能を有効にする', .99)])
            page = self.a.copy()
            page[35:40, 76:80] = 0
            self.assertEqual(self.scan(page, [(rect(25, 22), '機能を無効にする', .99)]),
                             ['ocr', '禁用功能'])
            self.assertEqual(self.scan(self.a), ['启用功能'])

    def test_popup_changes_surrounding_tiles_but_keeps_verified_button(self):
        self.scan(self.a, self.rows)
        popup = self.b.copy()
        popup[17:58, 17:155] = self.a[17:58, 17:155]
        with patch.object(worker, 'frame_hash_distance', return_value=40):
            events = self.scan(popup, self.rows[:1])
        self.assertEqual(events[:2], ['画面设置', 'ocr'])
        self.assertNotIn('剩余12次', events)
        self.assertEqual(self.scan(self.a), ['画面设置', '剩余12次'])

    def test_retry_only_failed_text_and_keep_completed_label(self):
        with patch.object(worker, 'lookup_glossary_exact', side_effect=lambda t, dest=None: (
                '画面设置' if t == '画面設定' else None)), \
                patch.object(worker, 'translate_one', side_effect=[None, None, '剩余12次']) as net:
            self.assertEqual(self.scan(self.a, self.rows), ['ocr', '画面设置'])
            memory = worker._state.menu_memory
            self.assertEqual(self.scan(self.a, self.rows), [])
            self.assertEqual(net.call_count, 1)
            for n in (2, 3):
                with patch.object(worker.time, 'monotonic', return_value=memory.retry_at + 0.1):
                    events = self.scan(self.a, self.rows)
                self.assertEqual(net.call_count, n)
                self.assertIn('画面设置', events)
            self.assertIn('剩余12次', events)
            self.assertFalse(memory.failures)
            self.assertIsNone(memory.retry_at)

    def test_backoff_bound_and_manual_retry(self):
        with patch.object(worker, 'lookup_glossary_exact', return_value=None), \
                patch.object(worker, 'translate_one', return_value=None) as net:
            self.scan(self.a, self.rows[:1])
            memory = worker._state.menu_memory
            for _ in range(2):
                with patch.object(worker.time, 'monotonic', return_value=memory.retry_at + .1):
                    self.scan(self.a, self.rows[:1])
            self.assertIsNone(memory.retry_at)
            for _ in range(5):
                self.scan(self.a, self.rows[:1])
            self.assertEqual(net.call_count, 3)
            self.scan(self.a, self.rows[:1], force=True)
            self.assertEqual(net.call_count, 4)

    def test_animation_outside_buttons_does_not_cancel_slow_translation(self):
        import time
        bg = self.a.copy()
        bg[100:250] = 255
        def slow(*args):
            time.sleep(.26)
            return '画面设置'
        with patch.object(worker, 'lookup_glossary_exact', return_value=None), \
                patch.object(worker, 'translate_one', side_effect=slow) as net, \
                patch.object(worker.TranslationWorker, '_grab_check_frame', return_value=('ok', bg)), \
                patch.object(worker, 'frame_hash_distance', return_value=50):
            self.assertEqual(self.scan(self.a, self.rows[:1]), ['ocr', '画面设置'])
            self.assertEqual(net.call_count, 1)

    def test_incomplete_saved_menu_falls_back_to_ocr(self):
        import json
        from foxo import translate_cache
        from foxo.menu_prediction import MenuMemory

        self.scan(self.a, self.rows)
        label = dict(worker._state.last_anchored_items[0])
        sig = fingerprint(self.a)
        for key, value in [('suppressed', None), ('cx', None), ('w', 'bad'),
                           ('box', [[0, float('nan')]] * 4), ('translated', '')]:
            with self.subTest(key=key):
                broken = dict(label)
                if value is None:
                    del broken[key]
                else:
                    broken[key] = value
                data = json.dumps([label, broken], default=lambda v: v.tolist()).encode()
                payload = hashlib.sha256(data).digest() + data
                with patch.object(translate_cache, 'menu_read', return_value=payload):
                    memory = MenuMemory('test', b'test')
                    self.assertIsNone(memory.predict(sig, self.a.shape))
                    self.assertFalse(memory.pages)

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
                self.assertEqual(self.scan(self.a, pid=99), ['画面设置', '剩余12次'])
                worker.reset_dedup_state()
                with patch.dict(cfg.config, enable_cache=False):
                    self.assertIn('ocr', self.scan(self.a, self.rows))
                worker.reset_dedup_state()
                with patch.dict(cfg.config, ocr_rec_variant='cpu_fast'):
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
        cfg.config['ocr_rec_variant'] = 'ja_server'
        self.assertIn('ocr', self.scan(self.a, self.rows))
        self.assertIn('ocr', self.scan(self.a, self.rows, pid=3))
        self.assertIn('ocr', self.scan(self.a, self.rows, pos=(90, 100), pid=3))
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


class UpstreamRegressionTests(unittest.TestCase):
    def test_diagnostic_exports_redact_provider_fields(self):
        from foxo.logger import sanitize_log_text, sanitize_config_snapshot
        dummy = 'sample-value-000'
        for name in ('app_id', 'app_key', 'x-api-key', 'app_secret'):
            self.assertNotIn(dummy, sanitize_log_text(name + '=' + dummy))
            self.assertNotIn(dummy, str(sanitize_config_snapshot({'service': {name: dummy}})))

    def test_right_aligned_hud_with_no_glossary(self):
        # Geometry from the upstream v0.7 1440p keybind menu regression.
        items = [(rect(125, 25, 98), 'キボに乗る'), (rect(17, 61, 198), 'マウント管理（長押し）'),
                 (rect(51, 101, 166), 'キボとスターリンク'), (rect(141, 138, 78), 'エモート'),
                 (rect(123, 172, 102), 'キボを召喚')]
        with patch.dict(cfg.config, active_game_pack='none'):
            self.assertEqual(len(worker._merge_lines_into_paragraphs(items)), 5)
            self.assertEqual([a['align'] for a in worker._infer_box_alignments(items)], ['right'] * 5)

    def test_reset_revalidates_weights_even_when_size_and_mtime_are_preserved(self):
        model = Recognizer('test', 'sample.onnx', hashlib.sha256(b'good').hexdigest())
        with tempfile.TemporaryDirectory() as folder, patch.dict(ocr_models.RECOGNIZERS, test=model):
            path = Path(folder, model.filename)
            path.write_bytes(b'good')
            self.assertEqual(ocr_models.get_v5_rec_path(folder, variant='test'), str(path))
            stat = path.stat()
            path.write_bytes(b'bad!')
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            worker.reset_ocr_engine()
            self.assertIsNone(ocr_models.get_v5_rec_path(folder, variant='test'))

    def test_public_numeric_templates_preserve_fixed_and_repeated_slots(self):
        old = GamePack('azur_promilia', {})
        self.assertEqual(old.match_term('残り12回'), '剩余12次')
        self.assertEqual(old.match_term('残り13回'), '剩余13次')
        pack = GamePack('demo', {'terms': {'残り{0}回': '剩余{0}次',
            '第2章 残り{0}/{1}回': '第二章 共{1}次，剩余{0}次', '残り{0}回（{0}）': '剩余{0}次'}})
        self.assertEqual(pack.match_term('残り12回'), '剩余12次')
        self.assertEqual(pack.match_term('第2章 残り3/12回'), '第二章 共12次，剩余3次')
        self.assertIsNone(pack.match_term('第1章 残り3/12回'))
        self.assertIsNone(pack.match_term('残り3回（4）'))

    def test_contained_dirty_rect_is_merged(self):
        self.assertEqual(merge_nearby_rects([(0, 0, 500, 50), (100, 0, 50, 50)]), [(0, 0, 500, 50)])

    def test_worker_closes_its_mss_on_early_exit(self):
        instance = Mock()
        with patch.object(capture, '_tls', Mock(mss=instance)), \
                patch.object(worker, 'is_window_valid', return_value=False):
            worker.TranslationWorker('ja', 'zh-CN', mode='window').run()
            instance.close.assert_called_once()
            self.assertFalse(hasattr(capture._tls, 'mss'))

    def test_interrupted_config_save_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, 'config.json')
            with patch.object(cfg, 'CONFIG_FILE', str(file)):
                cfg.save_config({'ok': True})
                before = file.read_bytes()
                with self.assertRaises(TypeError):
                    cfg.save_config({'bad': object()})
                self.assertEqual(file.read_bytes(), before)
                self.assertEqual(list(Path(folder).iterdir()), [file])
