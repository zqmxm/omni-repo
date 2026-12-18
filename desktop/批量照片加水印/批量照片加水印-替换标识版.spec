# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['src/main.py'],
    # PyQt5 从 pip 安装；如离线可把 pyd/Qt 放到 local_site 并取消下一行注释
    # pathex=['local_site'],
    pathex=[],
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
