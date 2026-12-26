@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
pyinstaller --noconfirm --clean --onefile --windowed --name "Excel多条件匹配工具" --hidden-import=openpyxl --hidden-import=tkinterdnd2 src\app.py
echo 构建完成: dist\Excel多条件匹配工具.exe
pause
