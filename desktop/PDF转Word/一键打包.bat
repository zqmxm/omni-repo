@echo off
chcp 65001 >nul
rem ============================================================
rem  PDF / Word 互转 v1.1.1 —— Windows 一键打包
rem  双击本文件即可，产物在 dist\PDF转Word.exe
rem  需要 Python 3.10~3.12 已加入 PATH
rem ============================================================
cd /d "%~dp0"
echo [1/2] 安装依赖（首次较慢）...
python -m pip install -r requirements.txt
if errorlevel 1 goto :fail
echo [2/2] PyInstaller 打包单文件 exe（无黑框）...
python -m PyInstaller --clean --noconfirm PDF转Word.spec
if errorlevel 1 goto :fail
echo.
echo   完成！产物：dist\PDF转Word.exe
echo   若双击弹 "Could not load PyInstaller's embedded PKG archive"，
echo   改用文件夹版命令，见 打包说明.md 第 3 节。
goto :end
:fail
echo.
echo   打包失败，请把上面的报错截图发我。本目录不写入任何临时 exe。
:end
pause
