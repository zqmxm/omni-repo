@echo off
chcp 65001 >nul
rem 批量替换助手 v3.3.1 —— Windows 本地打包（需要 Go 1.21+）
cd /d "%~dp0"
if not exist dist mkdir dist
go build -trimpath -ldflags="-H windowsgui -s -w" -o "dist\批量替换助手.exe" ./src
if errorlevel 1 goto :fail
go build -trimpath -ldflags="-s -w" -o "dist\批量替换助手-CLI.exe" ./src
if errorlevel 1 goto :fail
echo 完成：dist\批量替换助手.exe（窗口版）、dist\批量替换助手-CLI.exe（命令行版）
exit /b 0
:fail
echo 打包失败，请看上面的报错
exit /b 1
