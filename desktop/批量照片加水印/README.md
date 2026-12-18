# 批量照片加水印

> 成品窗口标题是「批量照片水印」，副标题「打卡相机风格 · 时间地点经纬度备注可改 · 批量自动处理」，
> Release 资产名 `批量照片加水印-v1.0.0-…`（80,729,505 B，旧版 `tool-20` 迁移）。
>
> 本目录源码**依据成品界面截图逐项校正**：上一轮按软件名猜的「加日期文字水印」实现
> 与真实成品不符，已重写为打卡相机风格。仍是重建的等价实现，**不是从 exe 反编译的原厂代码**。
>
> v1.0.2：把**软件界面上的字**从 Tk 默认约 10pt 调到 12pt，并加了 A-/A+ 调节与记忆。

## 这个软件是干什么的

给整批照片盖一块「打卡相机 / 今日水印」风格的深色半透明水印块，块里是若干行
「字段名：内容」，字段名、冒号、内容都能改，可增删行；字号、底色深浅、位置可调，
支持在预览里直接拖动水印块；批量输出保留原文件名，已存在自动跳过。

## 界面逐项对照

| 界面区域 | 对应实现 |
| --- | --- |
| 添加图片 / 添加文件夹 / 移除选中 / 共 N 张 | `App.add_images` `add_folder` `remove_selected` `_add` |
| 导入图片后显示预览（深色底、实时更新、可拖动水印块） | `App.refresh_preview` `on_drag_move`、`core.from_drag_px` |
| 水印内容「可增删行，字段名/冒号/内容都可改」 | `core.Row` `default_rows` `add_row` `remove_row` `edit_row` |
| 默认五行：时间 / 地点 / 经纬度 / 备注 / 站址 | `core.default_rows` |
| 「+ 添加一行」与每行 × | `add_row`（上限 12 行）/ `remove_row` |
| 字号（越大越醒目）1.0x | `Style.scale` `font_size` |
| 水印底色（越深越遮光）60% | `Style.shade` `bg_alpha` |
| 水印位置下拉（九宫格）+ 预览拖动 | `Style.position` / `Style.drag` + `anchor` |
| 显示右下角「今日水印」标识 | `Style.badge` `badge_text` |
| 输出目录（保留原文件名，已存在自动跳过） | `output_path` `plan` |
| 格式 JPG / 质量 95 | `FORMATS` `Style.fmt` `quality` `save_kwargs` |
| 批量添加水印 / 停止 / 进度条 | `App.start` `stop` `run`、`core.progress` |

## 每个文件是什么

| 文件 | 干什么 |
| --- | --- |
| `src/photo_watermark_core.py` | 行编辑、样式参数、水印块尺寸与锚点、批量计划、存盘参数；纯标准库 |
| `src/main.py` | Tkinter 界面（三栏布局、实时预览、拖动、批量线程、界面字体 A-/A+）+ 用 Pillow 画字存盘 |
| `tests/test_core.py` | 19 条自检，逐项覆盖上表 |
| `requirements.txt` | 图片编解码依赖 Pillow |
| `build.bat` | Windows 一键打包成 `批量照片加水印.exe`（PyInstaller） |
| `VERSION` | 版本号 |

## 界面字体（v1.0.2）

界面右上角有 **「界面字体  A- / 12pt / A+」**：

- 调的是**软件窗口里所有控件文字**（标签、按钮、输入框、列表、状态），
  **不是**水印块里的字 —— 水印字号仍由「样式 → 字号（越大越醒目）」滑杆管。
- 默认 **12pt**（旧版直接用 Tk 默认约 10pt，在显示屏上偏小）；范围 9~20pt。
- 点一下即时生效，并把大小记到 `~/.批量照片水印/settings.json`，
  下次打开不会「不知道怎么又变小了」；文件坏了或值越界会自动回退 12pt。
- 也可把该 json 删掉恢复默认。

## 怎么运行

```bat
pip install -r requirements.txt
python src/main.py
```

只跑核心逻辑自检（不装 Pillow、不需要 Windows 也能跑）：

```bat
python -m unittest discover -s tests -v
```

## 怎么出包

双击 `build.bat`，产物 `dist/批量照片加水印.exe`。按仓库规矩 exe 不入库，
成品只挂 Release：https://github.com/zqmxm/omni-repo/releases

## 依赖

- Pillow>=10（画字与读图）；PyInstaller 出包另需 `pyinstaller>=6,<7`
- 中文字体优先用 Windows `msyh.ttc` / `simhei.ttf`，Linux 用 `WenQuanYi Micro Hei`

## 边界（如实说明）

- 源码按界面截图对齐功能口径，已用 unittest + Pillow 真实绘制验证；历史成品 exe 与本次源码**不是同一次编译产物**。
- 截图里「支持拖拽导入图片」需要 `tkinterdnd2`，未安装时仍可用「添加图片/添加文件夹」按钮，不假装支持。
- 时间行默认填 EXIF/文件修改时间，内容本来就可手改；地点、经纬度、备注、站址由用户填，不联网查定位。
- 所有处理在本机完成，不联网、不上传照片。
