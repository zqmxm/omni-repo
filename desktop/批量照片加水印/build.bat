@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 批量照片加水印 v1.6.0 ...
pip install -r requirements.txt
pyinstaller --noconfirm --clean "批量照片加水印-替换标识版.spec"
echo 成品在 dist\批量照片加水印-替换标识版.exe （按仓库规矩不入库，只挂 Release）
pause
