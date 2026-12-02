import unittest
from unittest.mock import Mock, call, patch

from foxo import hotkey


class HotkeyFallbackTests(unittest.TestCase):
    def test_conflicts_are_resolved_per_key_and_released_on_exit(self):
        manager = hotkey.GlobalHotkeyManager()
        app = Mock()
        with patch.object(hotkey, 'user32') as win:
            win.RegisterHotKey.side_effect = [True, False, True, False, False]
            manager.register_defaults(app)
            manager.register_defaults(app)
            self.assertEqual(manager.shortcuts, {'F6': 'F6', 'F7': 'Ctrl+Alt+F7', 'F8': ''})
            base = hotkey.MOD_NOREPEAT
            fallback = base | hotkey.MOD_CONTROL | hotkey.MOD_ALT
            self.assertEqual(win.RegisterHotKey.call_args_list, [
                call(None, 9001, base, hotkey.VK_F6),
                call(None, 9002, base, hotkey.VK_F7), call(None, 9002, fallback, hotkey.VK_F7),
                call(None, 9003, base, hotkey.VK_F8), call(None, 9003, fallback, hotkey.VK_F8),
            ])
            manager.unregister_all(app)
            self.assertEqual(win.UnregisterHotKey.call_args_list, [call(None, 9001), call(None, 9002)])
            self.assertEqual(manager.shortcuts, {})
            app.removeNativeEventFilter.assert_called_once()
