#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 PDF转Word 打成 Windows 单文件 exe（PyInstaller 6.x）。

用法：python build.py
产物：dist/PDF转Word.exe
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "PDF转Word"
ENTRY = os.path.join(HERE, "pdf2word_gui.py")
DIST = os.path.join(HERE, "dist")
WORK = os.path.join(HERE, "build")
SPEC = os.path.join(HERE, "build")

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm", "--clean",
    "--onefile", "--windowed",
    "--name", NAME,
    "--distpath", DIST,
    "--workpath", WORK,
    "--specpath", SPEC,
    "--hidden-import", "pymupdf",
    "--hidden-import", "docx",
    "--hidden-import", "lxml",
    "--hidden-import", "PIL.Image",
    "--hidden-import", "pythoncom",
    "--hidden-import", "win32com.client",
    "--collect-binaries", "pymupdf",
    "--exclude-module", "tkinter",
    ENTRY,
]
print("执行：", " ".join(cmd))
subprocess.check_call(cmd, cwd=HERE)
target = os.path.join(DIST, NAME + ".exe")
if not os.path.isfile(target):
    raise SystemExit("打包失败：找不到 " + target)
print("完成：%s（%d 字节）" % (target, os.path.getsize(target)))
