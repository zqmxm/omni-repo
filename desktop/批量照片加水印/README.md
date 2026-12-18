# 批量照片加水印（PyQt5 版 v1.5.0）

按原版 v1.0.0 成品对齐重写：PyQt5 + Python 3.13 + 内置微软雅黑 + Pillow，
打卡相机风格多行水印，图形界面与命令行自检。

## 功能对照（与原版主脚本字节码常量逐项核对）

| 界面区域 / 行为 | 实现 |
| --- | --- |
| 水印内容（可增删行，字段名 / 冒号 / 内容都可改） | 行编辑区：字段名、分隔符、内容三个输入框 + 删除，最多 12 行；「添加一行」 |
| 默认 5 行 | 时 间 / 地 点 / 经纬度 / 备 注 / 站 址，内容按原版默认值 |
| 字号（越大越醒目） | 0.5x~3.0x，默认 1.0x |
| 水印底色（越深越遮光） | 0~90%，默认 60% |
| 水印位置 | 左上 / 右上 / 左下 / 右下 4 角，默认右下角 |
| 预览里直接拖动 | 自绘预览画布，鼠标拖动水印块改归一化位置 |
| 显示右下角「今日水印」标识 | 复选框，默认开 |
| 图片列表 | 添加图片 / 添加文件夹（递归）/ 移除选中 / 拖拽导入，共 N 张 |
| 批量与输出 | 输出目录、保留原文件名、已存在自动跳过、JPG/PNG、质量、批量添加水印、停止、进度条 |
| 支持格式 | png / jpg / jpeg / bmp / webp / tif / tiff |
| 内置字体 | `assets/fonts/msyh.ttc`、`msyhbd.ttc`（与原版归档内逐字节一致，QFontDatabase 加载 + PIL 绘字） |
| EXIF 方向 | `ImageOps.exif_transpose` 自动修正 |
| 命令行自检 | `--selftest` 验字体内置、中文渲染、批量输出，写 `wm_selftest.txt`，打印 SELFTEST_PASS/FAIL |
| 界面字体 | 原版 QSS 12px 偏小，默认 **20px**，QSS 联动放大按钮/输入框/列表行高/滑块/复选框；右上角 A- / A+（12~36px，每点 ±2px），记忆到 `~/.批量照片水印/settings.json` |
| 右下角角标 | 按原版复刻：小号淡黄「今日水印」+「相机 真实可验」深色小标签，固定在整图右下角（不随水印块锚点/拖动移动），短边 2.4% 自适应 |
| 窗口布局 | 三栏 QSplitter 按 2:5:4 等比缩放，右侧设置区可滚动；初始窗口按屏幕可用区 88% 且限制极端长宽比；「⛶ 适应屏幕」/ F11 全屏 |

## 文件

```
src/main.py                  PyQt5 主程序（QSS / 预览 / 拖动 / 批量线程 / 自检）
src/photo_watermark_core.py  纯标准库核心算法
tests/test_core.py           23 条自检
assets/fonts/msyh.ttc        内置微软雅黑（19.7 MB）
assets/fonts/msyhbd.ttc      内置微软雅黑粗体（16.9 MB）
requirements.txt / build.bat / VERSION
```

## 运行与打包

```bat
pip install -r requirements.txt
python src/main.py
build.bat
```

打包后 exe 约 80 MB（与原版同量级，主要是内置字体）。CI 由
`.github/workflows/批量照片加水印.yml` 在 windows-latest + Python 3.13 上自检并出包。

## 与原版的关系

技术栈、字体、EXIF 修正、自检、界面文案按原版对齐；**不是从原 exe 反编译的源码**，
是按归档常量与界面截图重写的等价实现。原版成品仍在历史 Release
`批量照片加水印-v1.0.0-20261214-160812-820522284`。

## 标识原件（v1.5.0）

`assets/badge_original.png` 是 1920×2560 的透明 RGBA 叠加层，含右上红色 logo、左下橙色竖条与字段标签、右下「今日水印 / 相机 真实可验」角标。
勾选「显示「今日水印」标识原件」＝把该层按图片尺寸缩放后叠到最上层；不勾选＝完全不叠加任何标识（水印内容块照常绘制）。
打包时通过 `--add-data "assets/badge_original.png;."` 内嵌，`--selftest` 会验证勾选/不勾选的像素差异。
