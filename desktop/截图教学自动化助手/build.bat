@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   截图教学自动化助手 - 打包
echo ============================================
echo.

python -m PyInstaller --clean --noconfirm "截图教学自动化助手.spec"
if errorlevel 1 (
    echo [错误] 打包失败
    pause
    exit /b 1
)

echo.
echo [完成] exe 已生成：dist\截图教学自动化助手.exe
pause
