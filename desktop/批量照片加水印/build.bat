@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :err
python -m unittest discover -s tests -v || goto :err
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "批量照片加水印" ^
  --add-data "assets/fonts;fonts" ^
  --add-data "assets/badge_original.png;." ^
  src/main.py || goto :err
echo.
echo 打包完成：dist\批量照片加水印.exe
echo 自检方法：批量照片加水印.exe --selftest
goto :eof
:err
echo 打包失败，请查看上方错误信息
exit /b 1
