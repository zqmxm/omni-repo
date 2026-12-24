# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 单文件打包配置：剔除用不到的 ONNX 布局模型与软件 OpenGL 库。"""
import os

NAME = "模板方案批量生成器"
ROOT = SPECPATH  # noqa: F821

HIDDEN = [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "openpyxl", "xlrd", "xlwt", "olefile", "pymupdf", "docx",
    "pythoncom", "win32com.client", "worddoc", "doc_engine",
    "pdf_engine", "rules", "generator",
]

EXCLUDES = [
    "PIL", "numpy", "matplotlib", "scipy", "pandas",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQml",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtNfc",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtTest",
    "PySide6.QtDesigner", "PySide6.QtUiTools", "PySide6.QtHelp",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtTextToSpeech",
    "PySide6.QtSql", "PySide6.QtNetwork", "PySide6.QtOpenGL",
    "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtXml",
]

# 这些资源仅供 PyMuPDF 的表格/版面识别与 Qt 软件 OpenGL 兜底使用，本软件不涉及
DROP_PARTS = ("onnx", "mupdf-devel", "opengl32sw.dll", "layout\\resources", "layout/resources")


def _keep(item):
    name = str(item[0]).lower()
    return not any(part in name for part in DROP_PARTS)


a = Analysis(  # noqa: F821
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[],
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)
a.datas = [d for d in a.datas if _keep(d)]
a.binaries = [b for b in a.binaries if _keep(b)]
a.zipfiles = [z for z in a.zipfiles if _keep(z)]

pyz = PYZ(a.pure, a.zipped_data, cipher=None)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name=NAME,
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
)
