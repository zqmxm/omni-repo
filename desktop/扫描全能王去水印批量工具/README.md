# 扫描全能王去水印批量工具

Windows 桌面 Electron 工具，批量把图片交给扫描全能王官方 AI Tools 接口处理，结果保存到本地输出文件夹。

- 完整打包说明：`README-打包说明.md`
- 最终用户使用说明：`使用说明.md`
- 主程序入口：`src/main.js`（`package.json` 的 `main` 字段）

## 本机打包（Windows 10/11 x64，Node 20+）

```cmd
set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
set ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/
set ELECTRON_RUN_AS_NODE=
npm install
npm run dist
```

产物在 `dist/`：`扫描全能王去水印批量工具 2.2.0.exe`（免安装版）与
`扫描全能王去水印批量工具 Setup 2.2.0.exe`（NSIS 安装版）。

本仓库由 `.github/workflows/扫描全能王去水印批量工具.yml` 在 `windows-latest` 上自动构建，
两个 exe 作为 workflow Artifact 提供，不入库（二进制不提交）。

## 合规

图片会上传到扫描全能王服务端处理，请仅处理自己有版权或已获授权的素材。
本工具调用的是官方公开接口，不涉及破解、不绕过账号与会员校验；
「移除他人版权水印、绕过平台保护」不在本仓库支持范围内。
