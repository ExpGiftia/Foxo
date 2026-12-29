"""Foxo 入口：python -m foxo（日文游戏屏幕翻译，支持简体中文和英语，启动直达主界面）"""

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
    if getattr(sys, 'frozen', False):
        try:
            from foxo.integrity import verify_client
            verify_client(sys.executable, extracted=sys._MEIPASS)
        except Exception:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, '文件签名或运行库校验失败，请重新获取完整发行包。\n'
                'Signature or runtime verification failed. Reinstall the official package.',
                'Foxo', 0x10)
            sys.exit(2)
    _set_windows_app_id()
    from foxo.updates import mark_update_startup
    root = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
    if not getattr(sys, 'frozen', False):
        root = root.parent
    mark_update_startup(root, 'starting')
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication(sys.argv)
    if len(sys.argv) == 4 and sys.argv[1] == '--apply-client-update':
        from foxo.updates import run_helper
        from foxo.glossary_resources import ResourceError
        try:
            run_helper(sys.argv[2], sys.argv[3])
        except ResourceError as exc:
            from foxo.i18n import tr
            QMessageBox.warning(None, 'Foxo', tr(str(exc)))
        except Exception:
            QMessageBox.warning(None, 'Foxo', '客户端替换未完成。请检查 Foxo.exe 和 .foxo-client-update 中的备份。')
        return
    from foxo.glossary_update import recover
    try:
        recover(root / 'data')
    except Exception:
        QMessageBox.warning(None, 'Foxo', '未能恢复上次词库更新，请关闭其他 Foxo 进程并检查 data 目录的写入权限。')
        return
    from foxo.logo import load_logo_icon
    from foxo.ui.widgets import apply_light_theme
    from foxo.config import DATA_DIR, config, game_dict, load_game_dict
    from foxo.glossary_resources import missing_files

    if config.get('diagnostic_logging'):
        from foxo.logger import install_logging, shutdown_logging
        install_logging()
        app.aboutToQuit.connect(shutdown_logging)
    app.setStyle('Fusion')
    apply_light_theme(app)
    app.setWindowIcon(load_logo_icon(256))

    data = Path(DATA_DIR)
    if missing_files(data):
        from foxo.ui.glossary_setup import GlossarySetup
        mirror = config.get('glossary_mirror')
        setup = GlossarySetup(data, config.get('glossary_resource_url', ''),
                              mirror if isinstance(mirror, dict) else {})
        QTimer.singleShot(3000, lambda: mark_update_startup(root, 'ready'))
        if not setup.exec():
            return
        game_dict.update(load_game_dict())
    from foxo.ui.settings_window import SettingsWindow
    window = SettingsWindow()
    from foxo.ui.theme import apply_theme_to_widget_tree
    apply_theme_to_widget_tree(window)
    window.show()
    QTimer.singleShot(3000, lambda: mark_update_startup(root, 'ready'))
    window.check_updates_on_start()
    if getattr(sys, 'frozen', False):
        def cleanup_helper():
            try:
                helper = root / '.foxo-client-update' / 'FoxoUpdater.exe'
                if helper.resolve() == helper:
                    helper.unlink(missing_ok=True)
            except OSError:
                pass
        QTimer.singleShot(5000, cleanup_helper)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
