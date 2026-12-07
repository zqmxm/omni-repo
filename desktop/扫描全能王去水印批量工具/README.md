# 扫描全能王去水印批量工具

Electron 桌面工具 v2.7.0，批量把 jpg / jpeg / png 交给扫描全能王官方 AI Tools 接口处理，结果仅保存在本地输出文件夹。

- 主程序入口：`src/main.js`（`package.json` 的 `main` 字段）
- 两个处理平台：直出模式 / 文件模式，链路异常自动切换；3 个同服务接入点故障转移
- 校验结果：云端原样返回判为「未去除」，不误报成功
- 失败重试 0–5 次、429 退避、节奏控制、进度条、实时日志

## 本机打包（Windows 10/11 x64，Node 18+，推荐 20）

```cmd
set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
set ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/
set ELECTRON_RUN_AS_NODE=
npm install
npm run dist
```

产物：`dist/扫描全能王去水印批量工具 2.7.0.exe`（免安装绿色版）与
`dist/扫描全能王去水印批量工具 Setup 2.7.0.exe`（NSIS 安装版）。

本仓库由 `.github/workflows/扫描全能王去水印批量工具.yml` 在 `windows-latest` 上自动打包，
两个 exe 与 `CHECKSUMS.txt` 发布到独立 Release，并同时作为 workflow Artifact 保留。
二进制不入库（仓库规范：源码进目录，成品走 Release）。

## 合规

图片会上传到扫描全能王服务端处理，请仅处理自己有版权或已获授权的素材。
本工具调用官方公开接口、免密钥，不涉及破解，也不绕过账号与会员校验。
