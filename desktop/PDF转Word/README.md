# PDF转Word

一个纯本地运行的 Windows 桌面小工具：**PDF 与 Word 互相转换**，不用联网、不传文件到服务器。

> 软件本名就是「PDF转Word」——PDF / Word 是文件格式名，属于软件名本身，不是英文代号。
> 仓库目录、exe 文件名、Release 标题、流水线名全部用这个名字。

## 这个软件能干什么

- **PDF 转 Word**：高清图片版，版式 100% 还原，默认 300 dpi（可选 150/200/300/400）
  - 每页作为「衬于文字下方、绝对定位」的锚定图插入，逐页独立分节，不会被 Word/WPS 跨页裁切
  - 超大页面自动等比缩到 Word 允许的 22 英寸内，避免生成几亿像素的图撑爆内存
  - 生成后自动校验：页图数 / 图片数 / 分节数必须与源 PDF 页数一致，不合格直接删掉坏文件
  - 注意：这是图片版，文字**不可编辑**，但版式不会乱
- **Word 转 PDF**：成品固定是**图片版 PDF** —— 每页一张整页图，**文字不可选中、不可编辑、不可搜索**
  - 先排出版式：装了 Microsoft Word 就优先用本机 Word 引擎（最准确）；没装就用内置引擎（支持图片版 Word、普通文字/表格 Word，不依赖系统字体）
  - 再把版式**逐页栅格化**成图片写入最终 PDF，并强制校验：每页必须有图、绝不能残留文字层，不合格直接删掉坏文件
  - 图片清晰度可选 150 / 200 / 300 / 400 dpi（默认 300）；本工具生成的图片版 Word 会原样搬图，不二次压缩
  - 支持 `.doc` `.docx`（无 Word 引擎时 `.doc` 需先另存为 `.docx`）
- 支持拖入 / 添加多个文件，也可把文件直接拖到 exe 图标上启动
- 默认输出到桌面，也可自选文件夹；同名文件自动加时间戳，绝不覆盖旧文件

## 文件都是干什么的

| 文件 | 大白话说明 |
| --- | --- |
| `pdf2word_gui.py` | 主程序，图形界面 + 全部转换逻辑，就这一个 `.py` |
| `requirements.txt` | 依赖清单 |
| `build.py` | 打包脚本：用 PyInstaller 生成单文件 exe |
| `build.bat` | Windows 上双击即可打包（内部调用 build.py） |
| `tests/test_core.py` | 11 项自检：折行、页图、顺序、跨页、命令行 + Word→PDF 图片版校验 |
| `VERSION` | 当前版本号 |
| `优化说明.md` | 每一版改了什么、验证到哪一步（含 v1.0.5 图片版改造） |

## 怎么运行（普通用户）

去本仓库 **Releases** 页下载显示名为 **PDF转Word** 的 exe，双击就打开窗口。

1. 选「转换方向」：PDF 转 Word / Word 转 PDF（Word 转 PDF 固定输出图片版）
2. 把文件拖进虚线框，或点「添加…」
3. 选好输出文件夹（默认桌面）
4. 点「开始转换」，日志区会逐页显示进度

命令行模式（脚本里批量用）：

```
PDF转Word.exe --cli 文件1.pdf 文件2.docx --dpi 300 --image-dpi 200 --out D:\输出
PDF转Word.exe 文件1.pdf 文件2.docx --out D:\输出
PDF转Word.exe --to-pdf 合同.docx --image-dpi 150
PDF转Word.exe --help
```

不带 `--cli` 也能直接给文件参数，会按后缀自动判断方向，PDF 和 Word 可以混着传。
`--dpi` 控制 PDF→Word 清晰度，`--image-dpi` 控制 Word→PDF 图片版清晰度（默认 300）。

## 依赖

**运行时零外部软件**：exe 是单文件，不需要装 Python、Office、WPS 或 .NET。
只有从源码编译/打包时才需要 Python 3.10+ 和 `requirements.txt` 里的库。

## 怎么测试

```
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

自检覆盖：PDF→Word 页图与分节校验、图片版 Word 被编辑后页图不丢、英文/中文混排不被横向裁切、
段落/表格/图片顺序保真、超长表格跨页不丢字、命令行混合输入双方向出结果，
以及 **Word→PDF 成品必须是图片版（无文字层、每页有整页图）**、dpi 生效、文字版 PDF 会被校验拒绝。
本仓库 CI 在 Windows 上每次改这个目录都会自动跑一遍。

## 怎么出包

Windows 本地：双击 `build.bat`，或执行 `python build.py`，产物在 `dist/PDF转Word.exe`。

CI：`.github/workflows/PDF转Word.yml` 会自动测试并打出 exe；
`build-manifest.json` 里也登记了，`auto-backup.yml` 会自动新建**独立 Release**（v2 永不覆盖历史）。

成品 exe **不入库**（仓库只放纯文本），只挂到 GitHub Release；源码随 commit 留在
`desktop/PDF转Word/`。密钥、token、keystore 一律不入库。

## 这一版改了什么

**v1.0.5（当前）**：Word 转 PDF 改为固定输出图片版，详见 `优化说明.md` 最后一节。

v1.0.4 修的两条最要紧的问题：

1. 内置排版折行宽度原来用 `Font.text_length()`，对英文只算约一半宽，导致英文行撑出页面右边距被裁；
   改成按 `china-s` 实际渲染的「每字符全角等宽」计算，实测超宽行数从 8 行降到 0。
2. 本工具生成的 Word 用 `<wp:anchor>` 锚定页图，而 `python-docx` 的 `inline_shapes` 读不到它；
   原来一旦用户在 Word 里加了一行字，转回 PDF 时页图全丢。现在直接解析 OOXML 关系取图，
   实测加字后页图 2/2 保留、文字另起一页。

## 如实说的边界

- PDF→Word 是**图片版**，文字不能编辑，文件会比原 PDF 大不少（300 dpi 更明显）
- **Word 转 PDF 是图片版**：成品里的文字是像素，不能选中、不能复制、不能编辑、不能搜索，文件也会比文字版大（dpi 越高越大）
- 无 Word 引擎时，普通 Word 的内置排版只保留文字、表格的基本结构与位置，复杂排版（分栏、页眉页脚、艺术字）做不到 100% 还原
- `.doc` 老格式在没有 Word 引擎时必须先另存为 `.docx`
- 加密 PDF 需要先解密
