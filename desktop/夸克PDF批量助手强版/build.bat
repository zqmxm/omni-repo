@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m pip install "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name 夸克PDF批量助手强版 src/main.py
if errorlevel 1 exit /b 1
if exist "dist\夸克PDF批量助手强版.exe" move /Y "dist\夸克PDF批量助手强版.exe" "夸克PDF批量助手强版.exe"
echo 打包完成：夸克PDF批量助手强版.exe
