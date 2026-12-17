@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m pip install "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name 智能网页自动化助手 ^
  --add-data "config;config" ^
  --add-data "rules;rules" ^
  --add-data "flows;flows" ^
  src/main.py
if errorlevel 1 exit /b 1
if exist "dist\智能网页自动化助手.exe" move /Y "dist\智能网页自动化助手.exe" "智能网页自动化助手.exe"
echo 打包完成：智能网页自动化助手.exe
