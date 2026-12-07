# 扫描全能王去水印 批量工具 v2.2 — 源码打包说明

> 这是一份**完整可直接打包的 Electron 项目源码**。请保留目录结构，不要改动文件名。

## 一、项目是什么

一个 Windows 桌面 EXE 工具：批量把图片上传到扫描全能王官方接口去水印，结果保存到本地。无需 key、无需登录。

## 二、目录结构（请原样保留）

```
项目根目录/
├── package.json          ← 项目配置 + 打包配置（必读）
├── README-打包说明.md    ← 本文件
├── 使用说明.md           ← 给最终用户的功能说明
├── build/
│   └── icon.ico          ← 软件图标（256×256，打包必需）
└── src/
    ├── main.js           ← 主进程：网络请求、去水印、校验、批量调度、IPC
    ├── preload.js        ← 预加载：暴露 API 给界面
    ├── renderer.js       ← 渲染进程：界面交互逻辑
    ├── index.html        ← 界面结构
    └── styles.css        ← 界面样式
```

## 三、打包成 EXE 的步骤

### 1. 环境要求
- Node.js 18+（建议 20 或 22）、npm 9+
- Windows 10/11 x64

### 2. 安装依赖
在项目根目录执行：

```bash
npm install
```

只需要 `devDependencies`（electron 28.3.3、electron-builder 24.13.3）。**本项目没有运行时第三方依赖**——代码只用了 Node 内置模块（https/fs/path/crypto）和 Electron 内置 API，所以不需要装其他包。

如果下载 Electron 慢，用国内镜像（Linux/macOS 写法）：

```bash
ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ \
ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/ \
npm install
```

Windows CMD 写法：

```cmd
set ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/
set ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/
npm install
```

### 3. 打包

```bash
npm run dist
```

产出在 `dist/` 目录：
- `扫描全能王去水印批量工具 2.2.0.exe`（免安装版，双击即用）
- `扫描全能王去水印批量工具 Setup 2.2.0.exe`（NSIS 安装版）

### 4. 开发调试（可选）

```bash
npm start
```

## 四、关键注意事项（打包失败的常见原因）

1. **环境变量 `ELECTRON_RUN_AS_NODE`**：如果当前终端预设了这个变量，打包前必须清掉，否则 electron-builder 会异常。
   - Linux/macOS/Git Bash：`env -u ELECTRON_RUN_AS_NODE npm run dist`
   - Windows CMD：`set ELECTRON_RUN_AS_NODE=`
2. **`package.json` 的 `main` 字段**必须是 `src/main.js`，不要改。
3. **`build.files`** 已配置包含 `src/**/*` 和 `package.json`，图标路径 `build/icon.ico` 必须存在。
4. **不要用 `npm config set electron_mirror`**（npm 10 不支持该配置项），请用上面的环境变量方式。
5. `productName`、`appId` 可按需改名，但改 `productName` 后 EXE 文件名会跟着变。

## 五、核心实现说明（供二次开发）

去水印调用链（官方 AI Tools 接口，mode=10 是去水印）：

```
1. POST https://ai-tools.camscanner.com/v1/tools/upload_file/execute
   Content-Type: application/octet-stream
   Body: 图片二进制
   → 取 tool_result.data.file_id

2. POST https://ai-tools.camscanner.com/v1/tools/enhance_image/execute
   Content-Type: application/json
   Body: {"file_id": "<上一步的id>", "enhance_mode": 10, "output_mode": "raw"}
   → 直接返回处理后的图片二进制
```

- `src/main.js` 里 `post()` 封装 HTTPS 请求；`looksUnchanged()` 用 Electron 的 `nativeImage.toBitmap()` 比较原图与结果图像素，判断服务端是否原样返回（未去除），避免误报成功。
- 单张失败会自动重试（次数界面可调 0~5）；遇 429 限流会退避等待。
- 仅支持 jpg/jpeg/png，单张 ≤40MB。

## 六、合规

图片会上传到扫描全能王服务端处理，请仅处理自己有版权或已获授权的素材。
