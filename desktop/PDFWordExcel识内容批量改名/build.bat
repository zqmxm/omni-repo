@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 PDFWordExcel识内容批量改名 …
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name "PDFWordExcel识内容批量改名" src/main.py
echo 成品在 dist\PDFWordExcel识内容批量改名.exe （按仓库规矩不入库，只挂 Release）
pause
