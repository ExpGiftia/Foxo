import unittest
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication

from foxo import capture, worker, wgc_capture
from foxo.config import config
from foxo.ui.overlay import TranslationOverlay
from foxo.ui.settings_window import SettingsWindow


class StabilityTests(unittest.TestCase):
    def test_blocker_and_click_through(self):
        with patch.object(capture, 'user32') as api, patch.object(capture, '_dwm', return_value=False), \
                patch.object(capture, 'get_window_process_id', side_effect=lambda h: h), \
                patch.object(capture, 'get_window_rect', return_value=(0, 0, 800, 600)):
            api.IsIconic.return_value = False
            api.GetWindow.side_effect = [2, 0]
            api.GetWindowLongW.return_value = capture.WS_EX_TRANSPARENT
            self.assertFalse(capture.window_obscured(1))
            api.GetWindow.side_effect = [2, 0]
            api.GetWindowLongW.return_value = 0
            self.assertTrue(capture.window_obscured(1))

    def test_transient_occlusion_does_not_clear(self):
        ui = Mock(running=True, mode='window', worker=None, _obscured_frames=0)
        ui.overlay.is_user_hidden.return_value = False
        with patch('foxo.ui.settings_window.is_window_valid', return_value=True), \
                patch('foxo.ui.settings_window.window_obscured', side_effect=[True, True, True, False]), \
                patch('foxo.ui.settings_window.reset_dedup_state'):
            SettingsWindow.check_and_dispatch(ui)
            ui.overlay.clear_labels.assert_not_called()
            for _ in range(3):
                SettingsWindow.check_and_dispatch(ui)
            ui.overlay.clear_labels.assert_called_once()
            ui.dispatch_worker.assert_called_once()

    def test_missing_wgc_frame_never_samples_overlay(self):
        w = worker.TranslationWorker('ja', 'zh-CN', mode='window', target_hwnd=1)
        with patch.object(worker, 'window_obscured', return_value=False), \
                patch.object(wgc_capture, 'is_available', return_value=True), \
                patch.object(wgc_capture, 'capture_window_wgc', return_value=None) as window, \
                patch.object(worker, 'capture_region') as desktop, \
                patch.object(worker, 'capture_region_dxgi') as dxgi:
            for engine in ('dxgi', 'wgc'):
                with patch.dict(config, capture_engine=engine):
                    w.require_window_capture = engine == 'dxgi'
                    self.assertIsNone(w._safe_capture_region(0, 0, 640, 480, True))
            self.assertEqual(window.call_count, 2)
            desktop.assert_not_called()
            dxgi.assert_not_called()

    def test_new_labels_are_visible_without_animation(self):
        app = QApplication.instance() or QApplication([])
        overlay = TranslationOverlay()
        try:
            overlay.resize(800, 600)
            overlay.begin_batch(1)
            overlay.add_result([[10, 10], [120, 10], [120, 40], [10, 40]], '返回游戏')
            self.assertEqual(overlay.labels[0]._get_fade_opacity(), 1.0)
        finally:
            overlay.close()
            app.processEvents()
