# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Foxo v0.1.0 (单文件 Foxo.exe)"""

import json
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

PROJ = os.path.abspath('.')

rapidocr_datas = collect_data_files('rapidocr_onnxruntime')
onnxrt_datas = collect_data_files('onnxruntime')
onnxrt_bins = collect_dynamic_libs('onnxruntime')

# Only ship the dictionaries the OCR client consumes. Local working files and
# reference catalogs are never build inputs.
source_data = Path(PROJ) / 'data'
seed_dir = Path(workpath) / 'seed'
seed_dir.mkdir(exist_ok=True)
pack_name = 'azur_promilia.json'
pack = json.loads((source_data / 'packs' / pack_name).read_text(encoding='utf-8'))
seed = {
    'terms': {src: dst for src, dst in pack['terms'].items() if isinstance(dst, str)},
    'entries': [
        {'src': entry['src'], 'dst': entry['dst']}
        for entry in pack['entries'] if entry.get('enabled', True)
    ],
}
(seed_dir / pack_name).write_text(json.dumps(seed, ensure_ascii=False), encoding='utf-8')
data_jsons = [
    (str(source_data / 'game_dict.json'), 'data'),
    (str(seed_dir / pack_name), 'data/packs'),
]

datas = [
    (os.path.join(PROJ, 'assets'), 'assets'),
] + data_jsons + rapidocr_datas + onnxrt_datas

hiddenimports = [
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
    [os.path.join(PROJ, 'foxo', '__main__.py')],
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
