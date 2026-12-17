@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 批量水印工作室单文件版 …
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name "批量水印工作室单文件版" src/main.py
echo 成品在 dist\批量水印工作室单文件版.exe （按仓库规矩不入库，只挂 Release）
pause
