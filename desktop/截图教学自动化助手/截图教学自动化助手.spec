# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件 exe，含 rapidocr 中文 OCR 模型。"""
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = []
datas += collect_data_files('rapidocr_onnxruntime')
datas += collect_data_files('onnxruntime')

hiddenimports = []
hiddenimports += collect_submodules('rapidocr_onnxruntime')
hiddenimports += ['websocket', 'PIL.Image', 'cv2']

a = Analysis(
    ['src/main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'scipy', 'tkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='截图教学自动化助手',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
