@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 文件归档助手强 …
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name "文件归档助手强" src/main.py
echo 成品在 dist\文件归档助手强.exe （按仓库规矩不入库，只挂 Release）
pause
