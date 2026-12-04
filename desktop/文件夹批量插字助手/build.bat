@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :fail
python selfcheck.py || goto :fail
python -m PyInstaller --onefile --windowed --name "文件夹批量插字助手" folder_inserter.py || goto :fail
echo 完成：dist\文件夹批量插字助手.exe
exit /b 0
:fail
echo 打包失败，请看上面的报错
exit /b 1
