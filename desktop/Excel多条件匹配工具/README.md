# Excel 多条件匹配工具 v1.0.1

给两张 Excel/CSV 表指定多列作为匹配条件，把右表指定列的值补回左表，支持预览匹配结果、另存结果或写入原表。

## 来源与源码说明

- 本工具原版于 2026-12-14 以成品 exe 形式发布（Release `Excel多条件匹配工具-v1.0.0-20261214-160812-346163004`），**原厂源码从未入库**。
- 本目录保存的是与 v1.0.1 修复版 exe 一一对应的还原资料：
  - `bytecode/app.pyc`、`bytecode/matcher_core.pyc`：从修复版 exe 的 PyInstaller 归档中精确提取的 Python 3.11 字节码（已补 16 字节 pyc 文件头）。
  - `bytecode/app.asm`、`bytecode/matcher_core.asm`：完整反汇编清单，便于逐条核对与重建。
  - `legacy/`：Git 历史 `82393489c1` 中曾存在、后于 `e66319c464` 删除的简化重建实现，供参考（与成品 exe 并非同一次编译产物）。
  - 说明：现有开源反编译器对 Python 3.11 的 `PUSH_EXC_INFO`、`POP_JUMP_FORWARD_IF_NOT_NONE` 等指令支持不完整，无法可靠还原出可直接运行的 `.py` 源码，故以精确 `.pyc` + 完整反汇编 `.asm` 作为源码级备份；如后续有完整反编译工具，可从 `bytecode/*.pyc` 直接重建。
- `修复说明.md`：v1.0.1 修复内容、字节级补丁与校验值。

## v1.0.1 修复

修复「切换工作表后条件下拉框仍显示旧表表头」的问题：工作表切换回调现在同时调用 `_reload_headers()` 与 `on_file_loaded(self)`，刷新表头及所有列下拉框。详见 `修复说明.md`。

## 环境

- Python 3.11（与成品 exe 内嵌解释器一致）
- `openpyxl`、`tkinterdnd2`（可选，用于拖放文件）
- 打包：`pyinstaller`

## 使用

从本工具 Release 下载 `excelduotiaojianpipaigongju-windows-x64.exe` 直接运行。

1. 分别载入目标表与数据源表，选择各自工作表。
2. 添加一个或多个条件列对（左表条件列 ↔ 右表条件列），选择要搬回的值列和写入列。
3. 点「预览匹配结果」确认匹配数，再点「开始匹配」。
4. 不勾选「写入原表」时，结果另存为同目录 `*_匹配结果.xlsx`。

## 校验

| 文件 | 大小（字节） | SHA-256 |
|---|---|---|
| 原版 exe（Release v1.0.0） | 12,958,541 | `16896b18f7ba76fe378b7b04c8ce493f45fe6c373b171ace3b4a636be8360d72` |
| 修复版 exe（Release v1.0.1） | 12,977,934 | `73d3fb1aaa8c0ae37673b86745c2fe3eca46e7415506f5b8c35d597a0a435c28` |
