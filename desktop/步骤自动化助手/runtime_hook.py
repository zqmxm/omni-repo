"""PyInstaller 运行时钩子：修复拼装 Python 环境的 tcl/tk 路径。"""
import os
import sys

if getattr(sys, "frozen", False):
    base = sys._MEIPASS
    os.environ["TCL_LIBRARY"] = os.path.join(base, "tcl8.6")
    os.environ["TK_LIBRARY"] = os.path.join(base, "tk8.6")
