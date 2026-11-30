#!/usr/bin/env bash
# 批量替换助手 v3.3.1 —— Linux/macOS 交叉编译出 Windows exe（需要 Go 1.21+）
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p dist
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 \
  go build -trimpath -ldflags="-H windowsgui -s -w" -o "dist/批量替换助手.exe" ./src
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 \
  go build -trimpath -ldflags="-s -w" -o "dist/批量替换助手-CLI.exe" ./src
echo "完成：dist/批量替换助手.exe（窗口版）、dist/批量替换助手-CLI.exe（命令行版）"
