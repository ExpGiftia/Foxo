"""Foxo 入口：python -m foxo（专注日语 → 简体中文游戏原地翻译，启动直达主界面）"""

import sys
from pathlib import Path


def _set_windows_app_id(app_id='Foxo.OverlayTranslator'):
    """为 Windows 进程注册独立 AppUserModelID，避免任务栏聚合显示为 Python 默认图标"""
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(str(app_id))
        return True
    except Exception:
        return False


def main():
    _set_windows_app_id()
    from PySide6.QtWidgets import QApplication
    from foxo.logo import load_logo_icon
    from foxo.ui.widgets import apply_light_theme
    from foxo.config import DATA_DIR, config, game_dict, load_game_dict
    from foxo.glossary_resources import missing_files

    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    apply_light_theme(app)
    app.setWindowIcon(load_logo_icon(256))

    data = Path(DATA_DIR)
    if missing_files(data):
        from foxo.ui.glossary_setup import GlossarySetup
        mirror = config.get('glossary_mirror')
        setup = GlossarySetup(data, config.get('glossary_resource_url', ''),
                              mirror if isinstance(mirror, dict) else {})
        if not setup.exec():
            return
        game_dict.update(load_game_dict())
    from foxo.ui.settings_window import SettingsWindow
    window = SettingsWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
