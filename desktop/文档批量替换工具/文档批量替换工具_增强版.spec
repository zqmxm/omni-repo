# -*- mode: python ; coding: utf-8 -*-
# v3：UPX 关闭；补齐所有 hiddenimports
a = Analysis(
    ['app.py'], pathex=[], binaries=[], datas=[],
    hiddenimports=['pythoncom', 'win32com.client', 'win32com',
                   'olefile', 'xlrd', 'xlwt'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='文档批量替换工具_增强版',
    debug=False, bootloader_ignore_signals=False, strip=False,
    upx=False, upx_exclude=[], runtime_tmpdir=None,
    console=False, disable_windowed_traceback=False,
    argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None,
)
