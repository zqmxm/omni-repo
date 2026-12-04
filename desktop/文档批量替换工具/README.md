# 文档批量替换工具（Windows 单文件 exe）

把 Word / Excel 里成批的「原文 → 新内容」一次性替换掉。**纯本地、不联网、不启动 Microsoft Office / WPS**，不需要在目标电脑装 Python 或任何依赖。

- 语言：Python 3.11 + PySide6
- 成品：`文档批量替换工具_增强版.exe`（单文件 / 无控制台黑框 / 双击即用）
- 版本：3.0.0
- 成品位置：本仓库 Releases → `文档批量替换工具-latest`（exe + 源码包 + 文件夹兜底版）

## 功能

| | |
| --- | --- |
| 支持格式 | `.docx/.docm/.dotx/.dotm/.xlsx/.xlsm/.xltx/.xltm`、旧版 `.doc/.xls` |
| 规则输入 | 左右两个大文本框，按行号一一对应；回车换行，可从 Excel 复制两列直接粘贴（Tab 自动分栏） |
| 拖入 | 整个窗口可拖入文件或文件夹 |
| 输出 | 默认原地替换；可勾「另存」生成新文件，同名自动 `(1)(2)` 不覆盖 |
| 撤销 | 「↶ 撤销上一次替换」按钮：处理前流式备份，字节级还原，可连续回退最多 10 步，关掉软件再打开仍可撤销 |
| 其他 | 「区分英文大小写」开关、替换文件名、Excel 数值/日期单元格精确匹配、运行日志落盘 |

旧版 `.doc` 变长替换时优先用本机 Word/WPS COM 保格式；WPS 的 `Find.Execute` 存在「假成功」，代码会读回校验并自动降级到 `.doc → .docx → core 替换 → .doc` 链路（见 `worddoc.py`）。

## 怎么跑

拖一批 docx/xlsx 进窗口 → 左栏写原文（每行一条）、右栏同一行写新内容 → 点「开始替换」（或 `Ctrl+Enter`）。右栏留空 = 删除该原文；填一个空格 = 替换为空格。

**先拿副本试**，尤其是账表类文件；文件被 WPS/Excel 占用时撤销会提示失败，关掉后重试即可。

## 自己打包（Windows）

```bat
python -m pip install -r requirements.txt
python core.py                         :: 内置自检，应 31 项全 PASS
python -m PyInstaller --clean --noconfirm 文档批量替换工具_增强版.spec
```

产物在 `dist/文档批量替换工具_增强版.exe`。`spec` 里 `console=False`（无黑框）、`upx=False`、hiddenimports 补齐 `pythoncom / win32com / olefile / xlrd / xlwt`。完整步骤见 `打包说明.md`。

回归测试：`python -W error::ResourceWarning -m unittest test_regression.py`（21 项）。

## 版本说明（3.0.0）

- 核心引擎含 11 项已复现 bug 的修复：`&amp;` 节点导致整篇不替换且计数虚报、占位符含数字被自身规则打碎、数值单元格子串误伤（`1111` 改坏 `11110`）、Excel `h:mm` 把分钟当月份、1900/1904 日期系统、嵌套 `<w:p>` 正则截断、OOXML 部件覆盖不全、二进制流被误改、xls 重建计数翻倍、XML 声明 `encoding="GBK"` 却按 UTF-8 写回、文件名非法字符崩溃。逐条见 `优化说明.md`。
- 界面：撤销按钮、区分大小写开关、整窗可拖、日志落盘、首次启动不再预置「右栏留空＝删除」的示例规则。
- `worddoc.py` 含 WPS 兼容降级链路；`core._patch_doc_piece_table` 会采纳 `worddoc.last_note`，避免降级时错报提示。

> 本软件是 Python/PySide6 版「文档批量替换工具」，与仓库历史里曾清理过的 Go 版「批量替换助手」不是同一个项目。

## 边界（如实说）

- Windows 实机双击、WPS 真实 `.doc/.xls`、Word COM 保格式路径未在 Linux 沙盒验证；依据是 Windows CI 编译 + 31 项自检 + 21 项回归 + PE/归档静态校验。
- 不带 OCR；扫描件、复杂多栏、公式只能按文本近似处理。
- 数值单元格只做**整串精确匹配**：想改 `120.786671` 里的 `120`，请把完整数字写进「原文」。
- 单文件 exe 启动需自解压；若目标机器弹 `Could not load embedded PKG archive`，改用 Release 里的文件夹版（onedir，结构上绕开这一类错误）。
- 无数字签名，SmartScreen 提示选「仍要运行」。

## 文件

| 文件 | 作用 |
| --- | --- |
| `app.py` | PySide6 图形界面与主线程逻辑 |
| `core.py` | 核心替换引擎（OOXML / 旧版 doc / xls）+ 撤销模块 + 内置自检 |
| `worddoc.py` | 旧版 .doc 保格式替换与 WPS 兼容降级 |
| `test_regression.py` | 21 项回归测试（含「原版确实失败」对照断言） |
| `requirements.txt` | 依赖清单 |
| `文档批量替换工具_增强版.spec` | PyInstaller 配置 |
| `打包说明.md` / `优化说明.md` | 打包步骤与全部优化说明 |
