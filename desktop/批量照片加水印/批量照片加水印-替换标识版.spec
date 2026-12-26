# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['src/main.py'],
    # 使用与原版一致的 PyQt5 5.15.11（5.15.12 在 Python 3.13 下 QApplication 会原生崩溃）
    pathex=['local_site'],
    binaries=[],
    datas=[('assets/fonts', 'fonts'), ('assets/badge_topright.png', '.'), ('assets/badge_bottomright.png', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='批量照片加水印-替换标识版',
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
