# -*- mode: python ; coding: utf-8 -*-
# 文件夹批量插字助手 v1.5 —— PyInstaller 单文件打包配置
# Windows: python -m PyInstaller --clean --noconfirm 文件夹批量插字助手.spec
a = Analysis(
    ['folder_inserter.py'],
    pathex=[], binaries=[], datas=[],
    hiddenimports=['PyQt5.QtCore', 'PyQt5.QtGui', 'PyQt5.QtWidgets', 'PyQt5.sip'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='文件夹批量插字助手',
    debug=False, bootloader_ignore_signals=False, strip=False,
    upx=False, upx_exclude=[], runtime_tmpdir=None,
    console=False, disable_windowed_traceback=False,
    argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None,
)
