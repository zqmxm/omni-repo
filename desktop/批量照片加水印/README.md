# 批量照片加水印

> 由旧版 `tool-20` 迁移而来，Release 里长期只有成品、没有源码。
> 本次按 Release 名称、附件体积（80,729,505 B）与同批已入库工具的技术栈分析后，
> **重建了一套等价实现**：功能口径与成品一致，但不是从 exe 反编译出来的原厂代码。

## 这个软件是干什么的

给整批照片加日期或文字水印，自动读拍摄日期，位置字号一键设定。

功能点：
- 拍摄日期/自定义文字
- 四角位置
- 字号自适应
- 批量不覆盖

## 每个文件是什么

| 文件 | 干什么 |
| --- | --- |
| `src/photo_watermark_core.py` | 真正干活的算法/规则，纯标准库可运行，不依赖 Windows |
| `src/main.py` | 双击运行的图形界面（Tkinter），选文件、看日志、开跑 |
| `tests/test_core.py` | 自检：`python -m unittest discover -s tests -v` |
| `requirements.txt` | 出包/完整功能需要的依赖（核心算法不装也能跑自检） |
| `build.bat` | Windows 一键打包成 `批量照片加水印.exe`（PyInstaller） |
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

双击 `build.bat`，产物在 `dist/批量照片加水印.exe`。按仓库规矩 exe 不入库，
成品只挂 Release：`https://github.com/zqmxm/omni-repo/releases`。

## 依赖

- Pillow>=10
PyInstaller 出包另需 `pyinstaller>=6,<7`。

## 边界（如实说明）

- 核心算法是重建实现，已用 unittest 覆盖主要分支；成品 exe 是历史构建，二者不是同一次编译产物。
- 涉及 PDF / Office / 图片编解码的部分由可选依赖执行，未装依赖时界面会给出中文提示，不会假装成功。
- 所有文件操作都在本机完成，不联网、不上传文件内容。
