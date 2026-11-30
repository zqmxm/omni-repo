# PDF转Word

PDF / Word 互转图形界面工具（Windows 单文件 exe）。

## 能干什么

- **PDF → Word**：高清图片版，版式 100% 还原，逐页锚定不裁切，默认 300 dpi
- **Word → PDF**：优先用本机 Word/WPS 引擎；没装也能转，内置引擎支持文字版、表格、图片版 Word
- 支持拖入多个文件、拖文件夹、直接把文件拖到 exe 图标上启动
- 默认输出到桌面，同名文件自动加时间戳不覆盖

## 怎么运行

双击 `PDF转Word.exe` 即可，无需安装 Python、无需装 Office。

命令行：
```
PDF转Word.exe --cli 文件.pdf --dpi 300 --out D:\输出
PDF转Word.exe --cli 文件.docx --to-pdf
```
不带 `--cli` 且参数含 `--dpi/--out/--to-pdf/--help` 也会自动进命令行模式。

## 源码怎么打包

在 Windows 上安装依赖后：
```
pip install -r requirements.txt "pyinstaller>=6,<7"
pyinstaller --noconfirm --clean --onefile --windowed --name "PDF转Word" --collect-all PySide6 pdf2word_gui.py
```
产物在 `dist/PDF转Word.exe`。本仓库 CI 会自动完成这一步。

## 这一版修了什么

见仓库里 `pdf2word_全部优化说明.md`。核心两处：英文/数字不再被横向裁切；图片版 Word 被编辑后转回 PDF 不再丢页面图。另修了排版顺序、表格跨页、CLI 混合输入、图标路径等。

## 验证

27 项回归全过（PDF→Word、图片版往返、英文折行、表格跨页、inline 图片、CLI 双方向）。GUI 窗口与 Word COM 路径需在 Windows 实机确认。
