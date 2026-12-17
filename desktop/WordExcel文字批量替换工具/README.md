# WordExcel文字批量替换工具

> 由旧版 `tool-09` 迁移而来，Release 里长期只有成品、没有源码。
> 本次按 Release 名称、附件体积（38,139,311 B）与同批已入库工具的技术栈分析后，
> **重建了一套等价实现**：功能口径与成品一致，但不是从 exe 反编译出来的原厂代码。

## 这个软件是干什么的

批量替换 Word / Excel 里的文字，区分大小写、支持整词匹配与另存不覆盖。

功能点：
- 多行替换规则
- 大小写/整词开关
- 单元格文本替换
- 另存副本不覆盖原件

## 每个文件是什么

| 文件 | 干什么 |
| --- | --- |
| `src/office_replace_core.py` | 真正干活的算法/规则，纯标准库可运行，不依赖 Windows |
| `src/main.py` | 双击运行的图形界面（Tkinter），选文件、看日志、开跑 |
| `tests/test_core.py` | 自检：`python -m unittest discover -s tests -v` |
| `requirements.txt` | 出包/完整功能需要的依赖（核心算法不装也能跑自检） |
| `build.bat` | Windows 一键打包成 `WordExcel文字批量替换工具.exe`（PyInstaller） |
| `VERSION` | 当前版本号 |

## 怎么运行

```bat
pip install -r requirements.txt
python src/main.py
```

只跑核心逻辑自检（不需要装任何依赖、不需要 Windows）：

```bat
python -m unittest discover -s tests -v
```

## 怎么出包

双击 `build.bat`，产物在 `dist/WordExcel文字批量替换工具.exe`。按仓库规矩 exe 不入库，
成品只挂 Release：`https://github.com/zqmxm/omni-repo/releases`。

## 依赖

- python-docx>=1.1
- openpyxl>=3.1
PyInstaller 出包另需 `pyinstaller>=6,<7`。

## 边界（如实说明）

- 核心算法是重建实现，已用 unittest 覆盖主要分支；成品 exe 是历史构建，二者不是同一次编译产物。
- 涉及 PDF / Office / 图片编解码的部分由可选依赖执行，未装依赖时界面会给出中文提示，不会假装成功。
- 所有文件操作都在本机完成，不联网、不上传文件内容。
