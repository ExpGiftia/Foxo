"""Entry point for the Windows Nuitka onefile build."""
import sys
from pathlib import Path


def launch():
    if '__compiled__' in globals():
        # The updater must copy the outer executable, not the extracted payload.
        sys.frozen = True
        sys.executable = str(Path(sys.argv[0]).resolve())
        sys._MEIPASS = str(Path(__file__).resolve().parent)

    if sys.argv[1:] == ['--build-smoke-test']:
        from PySide6.QtWidgets import QApplication
        from foxo.config import APP_DIR, BUNDLE_DIR
        from foxo.ui.settings_window import SettingsWindow
        from foxo.ui.widgets import apply_light_theme
        from foxo._controls import SettingsButton as NativeButton
        from foxo.ui.settings_button import SettingsButton
        from foxo.ocr_models import get_v5_rec_path
        from foxo import __version__
        import cv2
        import onnxruntime
        from rapidocr_onnxruntime import RapidOCR

        app = QApplication([])
        apply_light_theme(app)
        button = SettingsButton('gear', 'Settings')
        if not isinstance(button, NativeButton):
            raise RuntimeError('Settings control unavailable')
        for variant in ('ja_ui', 'server'):
            if not get_v5_rec_path(variant=variant):
                raise RuntimeError(f'Missing or invalid OCR model: {variant}')
        for asset in ('assets/logo.png', 'LICENSE', 'NOTICE', 'foxo/component.dat',
                      'data/game_dict.json', 'data/packs/azur_promilia.json',
                      'data/references/azur_promilia.json'):
            if not (Path(BUNDLE_DIR) / asset).is_file():
                raise FileNotFoundError(asset)
        if Path(APP_DIR).resolve() != Path(sys.argv[0]).resolve().parent:
            raise RuntimeError('Invalid application directory')
        Path('smoke-version.txt').write_text(__version__, encoding='utf-8')
        return

    from foxo.__main__ import main
    main()


if __name__ == '__main__':
    if sys.argv[1:] == ['--build-smoke-test']:
        import traceback
        try:
            launch()
        except Exception:
            Path('startup-error.txt').write_text(traceback.format_exc(), encoding='utf-8')
            sys.exit(1)
    else:
        launch()
