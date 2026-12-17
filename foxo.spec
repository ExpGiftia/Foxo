# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Foxo v0.6.2-beta.2 (单文件 Foxo.exe)"""

import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

PROJ = os.path.abspath('.')

rapidocr_datas = collect_data_files('rapidocr_onnxruntime')
onnxrt_datas = collect_data_files('onnxruntime')
onnxrt_bins = collect_dynamic_libs('onnxruntime')

# Keep local configuration, caches and provisioning material out of releases.
release_files = [
    'LICENSE', 'NOTICE',
    'foxo/component.dat',
    'foxo/ocr_assets/PP-OCRv6_medium_rec_ja_ui.onnx',
    'foxo/ocr_assets/PP-OCRv5_server_rec_ja_ui.onnx',
    'foxo/ocr_assets/LICENSE-PaddleOCR.txt',
    'foxo/ocr_assets/NOTICE.txt',
    'assets/logo.png',
    'assets/providers/baidu.png',
    'assets/providers/deepl.png',
    'assets/providers/google_free.png',
    'assets/providers/mymemory.png',
    'assets/providers/youdao.jpg',
    'data/game_dict.json',
    'data/packs/azur_promilia.json',
    'data/references/azur_promilia.json',
]
datas = [
    (os.path.join(PROJ, path), os.path.dirname(path) or '.')
    for path in release_files
] + rapidocr_datas + onnxrt_datas

hiddenimports = [
    "foxo.activation",
    "cryptography.hazmat.primitives.ciphers.aead",
    "cryptography.exceptions",
    'rapidocr_onnxruntime',
    'rapidocr_onnxruntime.utils',
    'onnxruntime',
    'onnxruntime.capi',
    'PIL',
    'mss',
    'numpy',
    'cv2',
    'dxcam',
    'comtypes',
    'comtypes.client',
    'comtypes.stream',
] + collect_submodules('rapidocr_onnxruntime')

icon_path = os.path.join(PROJ, 'assets', 'logo.png')

a = Analysis(
    [os.path.join(PROJ, 'tools', 'windows_native.py')],
    pathex=[PROJ],
    binaries=onnxrt_bins,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'foxo_local_ui', 'tests', 'pytest', 'matplotlib', 'tkinter',
        'torch', 'torchvision', 'tensorflow', 'tensorboard',
        'pandas', 'scipy', 'sklearn', 'sympy',
        'IPython', 'jupyter', 'notebook',
        'win32com', 'pythoncom', 'pywintypes',
        'fsspec', 'pyarrow', 'openpyxl', 'xlrd',
        # 剔除未使用的重型 Qt 模块，避免单文件 exe 膨胀上百 MB
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineQuick',
        'PySide6.QtWebChannel',
        'PySide6.QtPdf',
        'PySide6.QtPdfWidgets',
        'PySide6.Qt3DCore',
        'PySide6.Qt3DRender',
        'PySide6.Qt3DInput',
        'PySide6.Qt3DLogic',
        'PySide6.Qt3DExtras',
        'PySide6.Qt3DAnimation',
        'PySide6.QtQuick',
        'PySide6.QtQuickWidgets',
        'PySide6.QtQuickControls2',
        'PySide6.QtQml',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        'PySide6.QtCharts',
        'PySide6.QtDataVisualization',
        'PySide6.QtGraphs',
        'PySide6.QtBluetooth',
        'PySide6.QtNfc',
        'PySide6.QtPositioning',
        'PySide6.QtLocation',
        'PySide6.QtSensors',
        'PySide6.QtSerialPort',
        'PySide6.QtSerialBus',
        'PySide6.QtSql',
        'PySide6.QtTest',
        'PySide6.QtWebSockets',
        'PySide6.QtDesigner',
        'PySide6.QtHelp',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'PySide6.QtNetwork',
        'PySide6.QtPrintSupport',
        'PySide6.QtRemoteObjects',
        'PySide6.QtScxml',
        'PySide6.QtStateMachine',
        'PySide6.QtTextToSpeech',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Foxo',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon=icon_path if os.path.exists(icon_path) else None,
)
