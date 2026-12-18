# desktop/ · Windows 桌面程序 / exe

放 Python（PyInstaller）、Electron、Tauri、Go、Rust 等**桌面端**源码。一个软件一个子目录，例如 `desktop/img-tool/`。

## Python → exe 配方

```
desktop/img-tool/
├── README.md
├── requirements.txt
├── src/main.py
└── build.spec（可选）
```

本地（Windows，Python 3.10~3.12）：

```bat
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name MyTool src/main.py
:: 产物 dist/MyTool.exe
```

CI 自动出包：新建 `.github/workflows/<name>.yml`，参考下面骨架（务必带路径过滤 + 手动触发）：

```yaml
name: Build MyTool EXE
on:
  push:
    paths: ["desktop/img-tool/**", ".github/workflows/<name>.yml"]
  workflow_dispatch:
permissions:
  contents: read
jobs:
  build:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r desktop/img-tool/requirements.txt "pyinstaller>=6,<7"
      - run: pyinstaller --onefile --windowed --name MyTool desktop/img-tool/src/main.py
      - uses: actions/upload-artifact@v4
        with:
          name: MyTool-Windows-x64
          path: dist/MyTool.exe
```

打 tag 时想发到 Releases，再加一个 `softprops/action-gh-release@v2` 步骤即可。

## Go → exe 配方（无第三方依赖，可交叉编译）

```
desktop/自动操作助手/
├── README.md
├── VERSION
├── src/main.go
├── src/main_test.go
├── build.bat（Windows 本地打包）
└── build.sh（Linux/Mac 交叉编译）
```

Windows 本地双击 `build.bat`，或在 Linux/Mac 上执行 `bash build.sh`：

```
go build -ldflags="-H=windowsgui -s -w" -o "dist/软件本名.exe" ./src
```

CI 用 `actions/setup-go@v5` + `go test` + 上面的构建命令，参考 `.github/workflows/自动操作助手.yml`。

## 规则

- `*.exe` / `*.msi` / `build/` / `dist/` **不入库**，一律走 Artifact / Release
- 源码、依赖清单、构建脚本、README 必须入库
- 不要写死本机绝对路径；中文路径读写用 `Path` / Unicode-safe API

## 本目录已有的软件（归档）

| 软件 | 目录 | 一句话说明 | 成品在哪 |
| --- | --- | --- | --- |
| 文件区域批量重命名 | `desktop/文件区域批量重命名/` | 从 PDF / Word / Excel 的固定位置读文字，给整批文件各自改名 | Releases → `文件区域批量重命名-latest` |
| 文档批量替换工具 | `desktop/文档批量替换工具/` | 批量替换 Word / Excel 里的原文，带撤销键，单文件 exe | Releases → `文档批量替换工具-latest` |
| 文件夹批量插字助手 | `desktop/文件夹批量插字助手/` | 批量在子文件夹名称指定位置插字 / 删字，带预览与撤销，单文件 exe | Releases → `文件夹批量插字助手-latest` |
| 扫描全能王去水印批量工具 | `desktop/扫描全能王去水印批量工具/` | 批量把图片交给扫描全能王官方接口处理，结果收回到输出文件夹 | Releases → `扫描全能王去水印批量工具-v2.7.0-*` |
| 夸克PDF批量助手强版 | `desktop/夸克PDF批量助手强版/` | 16 种 PDF / Office / 图片批量转换、修复与加密处理 | Releases → `夸克PDF批量助手强版-v1.0.0-*` |
| 智能网页自动化助手 | `desktop/智能网页自动化助手/` | 录制式网页点击/输入、循环执行、自动定位自愈、日志上报与安全自更新 | Releases → `智能网页自动化助手-v1.0.0-*` |

这些都是**已经产出成品的归档**：源码在本目录，exe 只在 Release（仓库不收二进制）。成品含内置中文 OCR 模型 / 纯本地文件操作，CI 无法重建，所以没接 `build-manifest.json` 自动构建，也没加 workflow；后续每次更新都会**新增一个独立 Release**，历史保留。

几个目录里都有 `README.md`（怎么用、每个文件是什么）、`VERSION`、`CHECKSUMS.md`（成品校验值）；历史源码只在各自目录内备查，不要拿去编译。

- [PDF转Word](PDF转Word/) — PDF / Word 互转工具 v1.1.1（图片版保真、命令行/图形界面）

## 源码补全归档（20 个）

以前只挂 Release 成品、没有源码目录的软件，现已各自补齐 `desktop/<软件名>/`：

- [Excel多条件匹配工具](Excel多条件匹配工具/) — 给两张表（Excel/CSV）指定多列作为匹配条件，把右表的指定列搬回左表，另存结果
- [PDF去章](PDF去章/) — 批量去掉 PDF 页面里的红色印章/签章，按红色像素区域白化，不改变页面尺寸
- [PDF无痕改字工具](PDF无痕改字工具/) — 批量替换 PDF 里的文字，保持原版式与字号，替换文字等长或自动补空白
- [PDFExcel识内容批量改名](PDFExcel识内容批量改名/) — 读 PDF 首页文字或 Excel 指定单元格里的内容，批量给文件改成可读的名字
- [PDFWordExcel识内容批量改名](PDFWordExcel识内容批量改名/) — 同时支持 PDF / Word / Excel 三类文件，从内容里挑出标题或指定单元格文字批量改名
- [PDFWord识内容批量改名](PDFWord识内容批量改名/) — 从 PDF / Word 的内容里识别标题文字，批量重命名文件，内置大模型 OCR 兜底
- [PDF识内容批量改名](PDF识内容批量改名/) — 专用于 PDF：读首页或指定页的文字内容，取前若干个有效字符给文件批量改名
- [WordExcel文字批量替换工具](WordExcel文字批量替换工具/) — 批量替换 Word / Excel 里的文字，区分大小写、支持整词匹配与另存不覆盖
- [一键FTP服务器](一键FTP服务器/) — 一键在本机开一个 FTP 服务，选好共享文件夹和端口就能让同一局域网的设备传文件
- [图片框选改字](图片框选改字/) — 在图片上框出一块区域，用底色盖住原文字并写入新文字，适合改截图里的少量文字
- [夸克PDF批量助手](夸克PDF批量助手/) — 批量处理 PDF：合并、拆分、转图片、压缩、加密解密，队列式一次跑完
- [扫描全能王在线免费去水印批量工具](扫描全能王在线免费去水印批量工具/) — 把整批图片交给在线去水印接口处理，自动分批、重试并收回结果
- [扫描全能王离线AI批量无痕去水印](扫描全能王离线AI批量无痕去水印/) — 完全离线地去掉图片上的水印，用邻域像素填充掩盖水印区域，不联网不上传
- [批量复制源文件改名工具](批量复制源文件改名工具/) — 按源文件的名字给复制出来的副本改名，支持模板变量与序号，不覆盖原件
- [批量水印工作室单文件版](批量水印工作室单文件版/) — 批量给图片加文字/图片水印：位置、透明度、旋转、平铺都可调，单文件绿色版
- [批量照片加水印](批量照片加水印/) — 打卡相机风格：多行字段可删改、字号/底色深浅/拖动定位、保留原名且已存在自动跳过；v1.6.0 按原版对齐为 PyQt5 + 内置微软雅黑 + EXIF 修正 + --selftest，界面字体默认 20px 且控件联动放大，三栏等比缩放 + 右侧滚动 + 适应屏幕/F11 全屏
- [文件复制到平级文件夹](文件复制到平级文件夹/) — 把选中的每个文件复制进与它同级的同名文件夹里，一次处理一整批
- [文件夹顺序排列工具](文件夹顺序排列工具/) — 给一堆文件夹加 01、02、03 这样的数字前缀，按你定的顺序排好，可一键去掉前缀
- [文件归档助手](文件归档助手/) — 按文件类型或日期把散落的文件自动归到对应文件夹，重名不覆盖
- [文件归档助手强](文件归档助手强/) — 增强版归档：多条正则规则按顺序匹配，支持排除名单、 dry-run 预览与一键撤销

每个目录都有 README、VERSION、src/、tests/、requirements.txt、build.bat；核心算法纯标准库，CI 统一跑 unittest。成品 exe 仍在历史 Release（不入库）。
