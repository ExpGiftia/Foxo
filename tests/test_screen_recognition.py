import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from foxo import ocr_advanced, ocr_cloud, worker
from foxo.capture import frame_hash, frame_hash_local_distance
from foxo.config import config
from foxo.dxgi_capture import compute_dirty_rects
from foxo.game_pack import GamePackManager


def rect(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


class TestScreenRecognition(unittest.TestCase):
    def setUp(self):
        worker.reset_dedup_state()
        self.addCleanup(worker.reset_dedup_state)

    def test_empty_ocr_never_displays_a_glossary_or_cached_entry(self):
        frame = np.zeros((80, 160, 3), np.uint8)
        w = worker.TranslationWorker('ja', 'zh-CN', mode='region', region=(0, 0, 160, 80),
                                     force_refresh=True)
        results, statuses = [], []
        w.result_ready.connect(lambda *item: results.append(item))
        w.finished_status.connect(statuses.append)
        with patch.object(w, '_safe_capture_region', return_value=frame), \
                patch.object(worker, '_HAS_DXGI', False), \
                patch.object(worker, '_run_ocr_on_image', return_value=([], 1.0)) as local, \
                patch.object(worker, '_cache_get_batch') as cache, \
                patch.object(worker, 'get_translate_pool') as pool, \
                patch.object(ocr_cloud, 'recognize') as cloud:
            w.run()
        local.assert_called_once()
        cloud.assert_not_called()
        cache.assert_not_called()
        pool.assert_not_called()
        self.assertFalse(results)
        self.assertIn('OCR 识别中...', statuses)

    def test_level_prefix_does_not_make_a_japanese_label_a_hostname(self):
        for label in ('Lv.1牧場', '推奨Lv.40', '地属性共鳴Lv.1ダメージ', '星識レベルがLv.2に到達'):
            self.assertFalse(worker._is_url_or_meaningless(label))
            self.assertTrue(worker._should_translate(label, 'ja', 'zh-CN'))
        for text in ('example.com', 'menu.example.jp', 'https://example.jp', 'Lv.50'):
            self.assertTrue(worker._is_url_or_meaningless(text))

    def test_empty_region_never_falls_through_to_desktop_capture(self):
        w = worker.TranslationWorker('ja', 'zh-CN', mode='region', region=None)
        errors = []
        w.finished_error.connect(errors.append)
        with patch.object(w, '_safe_capture_fullscreen') as grab:
            w.run()
        grab.assert_not_called()
        self.assertTrue(errors)

    def test_small_frames_and_partial_edge_blocks(self):
        for h, w in ((21, 19), (100, 100), (127, 99)):
            a = np.zeros((h, w, 3), np.uint8)
            b = a.copy()
            b[(h-1)//32*32:, (w-1)//32*32:] = 255
            self.assertEqual(compute_dirty_rects(a, b), [((w-1)//32*32, (h-1)//32*32,
                                                          (w-1)%32+1, (h-1)%32+1)])
            self.assertGreater(frame_hash_local_distance(frame_hash(a), frame_hash(b)), 0)

    def test_menu_neighbors_and_numbers_do_not_reuse_incorrect_translation(self):
        box = rect(0, 0, 120, 20)
        lines = [(box, '強化開始'), (rect(0, 24, 120, 20), '強化中止')]
        with patch.object(worker.pack_manager, 'literal_translation',
                          side_effect=lambda s: {'強化開始':'开始强化','強化中止':'中止强化'}.get(s)):
            self.assertEqual(len(worker._merge_lines_into_paragraphs(lines)), 2)
            for old, new in [('強化開始', '強化中止'), ('属性補正-12.3%', '属性補正123%'),
                             ('残り1/23回', '残り12/3回')]:
                prev = dict(text=old, norm=worker._normalize_ocr_text(old), box=box, cx=60, cy=10,
                            translated='开始强化')
                self.assertFalse(worker._match_prev_anchored_items([(box, new)], [prev])[1])

    def test_dynamic_menu_values_require_a_complete_unambiguous_label(self):
        from foxo.game_pack import _fill_local_numbers, _local_numeric_templates

        templates = _local_numeric_templates({
            'あと{1}分{0}秒': '还有{1}分{0}秒',
            '能力{0}、上限{0}': '能力{0}，上限{0}',
            '第1章・残り{0}回': '第1章剩余{0}次',
            '第{0}章・残り2回': '章节{0}，剩余2次',
            '{0}枚~{1}枚': '{0}至{1}张',
        })
        self.assertEqual(_fill_local_numbers('あと12分3秒', templates), '还有12分3秒')
        self.assertEqual(_fill_local_numbers('10枚~15枚', templates), '10至15张')
        self.assertEqual(_fill_local_numbers('能力3.5、上限3.5', templates), '能力3.5，上限3.5')
        for s in ('能力3、上限4', '第1章・残り2回', '第4章・残り3回', 'あと12分3秒後'):
            self.assertIsNone(_fill_local_numbers(s, templates))

    def test_local_glossary_is_exact_pack_specific_and_excluded_from_ai_prompt(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            packs, local = data/'packs', data/'local_glossaries'
            packs.mkdir()
            local.mkdir()
            (packs/'test.json').write_text('{"terms":{}}', encoding='utf8')
            (local/'test.json').write_text(json.dumps({'画面変更':'切换画面'}), encoding='utf8')
            manager = GamePackManager(str(packs))
            with patch.dict(config, active_game_pack='test'):
                self.assertEqual(manager.match_active('画面変更'), '切换画面')
                self.assertIsNone(manager.match_active('画面変更点'))
                self.assertNotIn('画面変更', manager.get_active_terms())
            with patch.dict(config, active_game_pack='none'):
                self.assertIsNone(manager.match_active('画面変更'))

    def test_low_confidence_recheck_keeps_original_box_and_text(self):
        frame = np.zeros((120, 160, 3), np.uint8)
        for h in (17, 30):
            box = rect(20, 20, 90, h)
            responses = [([[box, '設定画面', '0.6']], 0),
                         ([[rect(0, 0, 4, 4), '別の項目', 0.99],
                           [rect(0, 0, 100, 20), '誤読', 0.1]], 0)]
            model = Mock(side_effect=responses)
            self.assertEqual(ocr_advanced.multi_scale_ocr(model, frame, {}),
                             [(box, '設定画面', 0.6)])

    def test_temporal_filter_requires_consecutive_frames(self):
        self.assertFalse(ocr_advanced.temporal_filter(['設定画面'], 2))
        self.assertEqual(ocr_advanced.temporal_filter(['設定画面'], 2), {'設定画面'})
        ocr_advanced.temporal_filter([], 2)
        self.assertFalse(ocr_advanced.temporal_filter(['設定画面'], 2))

    def test_recognition_only_recheck_respects_coordinates_and_budget(self):
        image = np.zeros((100, 200, 3), np.uint8)
        box = rect(5, 5, 32, 10)
        model = Mock(return_value=([['修行クエスト', .99]], None))
        hits = worker._recheck_short_labels(model, image, [(box, '修行クスト', .88)] * 3, .5)
        self.assertEqual([line[1] for line in hits], ['修行クエスト', '修行クエスト', '修行クスト'])
        self.assertEqual(model.call_count, 2)
        self.assertEqual(model.call_args.args[0].shape, (24, 68, 3))
        self.assertEqual(model.call_args.kwargs, dict(use_det=False, use_cls=False))

    def test_wide_box_with_missing_kana_gets_a_second_optical_read(self):
        image = np.zeros((100, 300, 3), np.uint8)
        box = rect(30, 20, 200, 30)
        model = Mock(return_value=([['修行クエスト', .999]], None))
        self.assertEqual(worker._recheck_short_labels(model, image, [(box, '修行ト', .956)], 1)[0][1],
                         '修行クエスト')
        model.return_value = ([['素材アイテム', .999]], None)
        self.assertEqual(worker._recheck_short_labels(model, image, [(box, '修行ト', .956)], 1)[0][1],
                         '修行ト')

    def test_incremental_ocr_preserves_the_box_of_an_unchanged_button(self):
        frame = np.zeros((360, 640, 3), np.uint8)
        first = rect(20, 30, 100, 30)
        previous = None
        with patch.dict(config, enable_incremental_ocr=True, temporal_confirm_frames=1), \
                patch.object(worker, '_HAS_DXGI', False), \
                patch.object(worker, '_run_ocr_on_image', side_effect=[([(first, '設定画面', 1)], 1),
                                                                      ([], 1), ([], 1)]) as recognize, \
                patch.object(worker, 'lookup_glossary_exact', return_value='设置'):
            for i in range(3):
                frame[256:288, 480:512] = i * 100
                w = worker.TranslationWorker('ja', 'zh-CN', mode='fullscreen', initial_frame=frame.copy())
                w.run()
                current = worker._state.prev_ocr_results[0][0]
                if previous is not None:
                    self.assertEqual(current, previous)
                previous = current
            self.assertEqual(recognize.call_count, 3)

    def test_cloud_line_propagates_confidence(self):
        word = {'confidence': 0.5, 'boundingBox': {'vertices': [{}, {'x': 100, 'y': 20}]},
                'symbols': [{'text': '設', 'confidence': 0.1}, {'text': '定'}]}
        self.assertAlmostEqual(list(ocr_cloud._lines({'words':[word]}))[0][2], .3)
