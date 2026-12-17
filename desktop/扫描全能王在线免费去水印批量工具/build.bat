@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 扫描全能王在线免费去水印批量工具 …
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name "扫描全能王在线免费去水印批量工具" src/main.py
echo 成品在 dist\扫描全能王在线免费去水印批量工具.exe （按仓库规矩不入库，只挂 Release）
pause
