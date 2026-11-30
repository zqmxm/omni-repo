@echo off
chcp 65001 >nul
rem PDF转Word —— Windows 本地打包（需先 pip install -r requirements.txt pyinstaller）
cd /d "%~dp0"
python build.py
if errorlevel 1 goto :fail
echo 完成：dist\PDF转Word.exe
exit /b 0
:fail
echo 打包失败，请看上面的报错
exit /b 1
