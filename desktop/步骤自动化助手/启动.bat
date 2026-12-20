@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 内置 Python 3.11 环境（自带 tkinter）
set "PYEXE=..\..\..\runtime-python311\python.exe"
set "TCL_LIBRARY=..\..\..\runtime-python311\Library\lib\tcl8.6"
set "TK_LIBRARY=..\..\..\runtime-python311\Library\lib\tk8.6"

if not exist "%PYEXE%" (
    echo [错误] 找不到内置 Python：%PYEXE%
    echo 请确认 runtime-python311 文件夹与 omni-repo-src 在同一级目录。
    pause
    exit /b 1
)

start "" "%PYEXE%" "src\main.py"
