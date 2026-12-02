"""Foxo 入口：python -m foxo（专注日语 → 简体中文游戏原地翻译，启动直达主界面）"""

import sys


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
    from foxo.ui.settings_window import SettingsWindow
    from foxo.ui.widgets import apply_light_theme

    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    apply_light_theme(app)
    app.setWindowIcon(load_logo_icon(256))

    if len(sys.argv) == 3 and sys.argv[1] == '--component':
        from foxo._controls import run_component
        run_component(sys.argv[2])
        return
    window = SettingsWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
