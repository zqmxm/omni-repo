# PDF / Word 互转工具 v1.1.2

单文件 Python 源码，图形界面（PySide6）+ 命令行两种模式，**纯本地转换，不联网**。

## v1.1.2 修复

- 修复崩溃日志链：`sys.excepthook` 里改用 `format_exception` 传入完整三元组，`main` 顶层导入 `QMessageBox`，崩溃时能看到真实堆栈并弹出提示（旧版日志只有 `NoneType: None` 且二次抛 NameError）。
- 内置排版引擎补 VML(`v:imagedata`) 图片解析：WPS / 老版 Word 生成的 docx 图片不再被静默丢弃；表格单元格内图片同样保留，合并单元格去重。
- `fit_page_size` 加零/负尺寸保护，畸形 PDF 不再除零崩溃。
- 图片版 PDF 内存估算改用每页真实尺寸，不再固定按 A4，大幅面 PDF 自动降 dpi 生效。
- GUI 拖目录时文件计数只统计真正加入的文件。

## 功能

- **PDF → Word**：按每页真实尺寸建分节，整页高清图插入 .docx（保留版式，图片版不可编辑文字）
- **Word → PDF**：优先调用本机 Word/WPS COM 排出准确版式，不可用时用内置引擎兜底；
  最终输出**无文字层的图片版 PDF**（每页整页 JPEG，q=92）
- 混合尺寸 PDF 不拉伸、超大页数自动降 dpi、临时文件+校验+原子替换（中途失败不留半个文件）
- Word 进程用「快照差集」识别并延时兜底清理，不残留进程
- 同名输出自动加 `_1` `_2`，绝不覆盖

## 两种用法

双击 exe → 图形界面；或命令行（拖拽到 exe 图标也会走命令行分支）：

```bat
PDF转Word.exe 文件.pdf --out D:\输出 --dpi 300
PDF转Word.exe 文件.docx --to-pdf --out D:\输出 --image-dpi 300
```

## 依赖

见 `requirements.txt`。`pywin32` 仅 Windows 可用；Linux/macOS 上仍能跑命令行模式
（Word→PDF 会自动走内置排版引擎），只是没有图形界面。

## 打包

见 `打包说明.md`，含 onefile / onedir 两条完整命令与已知环境问题的兜底。
