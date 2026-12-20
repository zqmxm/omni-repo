# -*- mode: python ; coding: utf-8 -*-
"""步骤自动化助手 PyInstaller 打包配置（onefile / noconsole）。"""
import os
from pathlib import Path

# 运行环境根目录（拼装的 Python 3.11 + tkinter + 依赖）
ENV = Path(r"C:/Users/Administrator/WorkBuddy/2026-12-12-14-17-43/runtime-python311")
ROOT = Path(r"C:/Users/Administrator/WorkBuddy/2026-12-12-14-17-43/omni-repo-src/desktop/步骤自动化助手")

tcl_lib = ENV / "Library/lib/tcl8.6"
tk_lib = ENV / "Library/lib/tk8.6"

# 需要显式打包的 DLL（拼装环境不在标准位置）
extra_binaries = []
for dll in [
    "zlib.dll", "ffi.dll", "libssl-3-x64.dll", "libcrypto-3-x64.dll",
]:
    for d in [ENV, ENV / "Library/bin", ENV / "DLLs"]:
        if (d / dll).exists():
            extra_binaries.append((str(d / dll), "."))
            break

# 打包前设置环境变量，让 PyInstaller 能分析到 tcl/tk
os.environ["TCL_LIBRARY"] = str(tcl_lib)
os.environ["TK_LIBRARY"] = str(tk_lib)

a = Analysis(
    [str(ROOT / "src/main.py")],
    pathex=[str(ROOT / "src")],
    binaries=extra_binaries,
    datas=[
        (str(tcl_lib), "tcl8.6"),
        (str(tk_lib), "tk8.6"),
    ],
    hiddenimports=["pyautogui", "pyscreeze", "PIL", "pyperclip", "cv2", "numpy"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(ROOT / "runtime_hook.py")],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="步骤自动化助手",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
