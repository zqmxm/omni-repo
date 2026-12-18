# 透明橡皮擦

Windows 桌面小工具：像抠图一样擦掉图片里不要的像素。
**擦掉的地方是透明的（alpha = 0），不是白色。** 界面用灰白棋盘格表示透明区域。
既能手动擦，也能**一键自动抠掉背景**。

## 功能

- 打开 PNG / JPG / JPEG / BMP / WebP，也支持把图片直接拖进窗口
- **一键抠图（新）**：点工具栏的「一键抠图」或按 Ctrl+K，自动把与背景相连的区域擦成透明；
  旁边「力度」滑杆（25~125，默认 70）往右拉擦得更多，抠不干净/擦过头就调力度再点一次；
  结果与安卓端「自动抠图」用的是同一套算法（见 `src/autocut_core.py`）
- 按住鼠标左键擦除，笔刷大小可调（**1~300 px**，滑杆小尺寸段为指数映射，1 px 也能精确选中），边缘可柔化
- 工具栏 `−` / `+` 或键盘 `[` / `]` 逐像素微调笔刷
- 快速拖动不会断点；Ctrl+Z 撤销、Ctrl+Shift+Z 重做（最多 50 步）；一键抠图也能撤销
- 滚轮缩放、适应窗口、全部擦除
- 另存为 PNG，透明通道完整保留
- 快捷键：Ctrl+O 打开、Ctrl+S 保存、Ctrl+K 一键抠图、Ctrl+Q 退出

## 运行

```bash
pip install -r requirements.txt
python src/main.py
```

## 测试

```bash
# Windows 有桌面时
python -m unittest discover -s tests -v
# 无界面环境 / CI
set QT_QPA_PLATFORM=offscreen && python -m unittest discover -s tests -v
```

测试覆盖：擦除处 alpha 归零、RGB 图转换后可擦、柔边半透明、连续拖动无断点、PNG 保存保留透明、窗口能打开图片；
一键抠图部分覆盖白底擦除、主体内部同色不被挖空、已有透明区域保留、整图同色不崩溃、力度夹紧、边框纯度判断、
界面动作与滑杆存在、窗口级抠图可撤销。

## 出包（Windows exe）

```bash
pip install -r requirements.txt
python build.py
:: 产物：dist/透明橡皮擦.exe（单文件，双击即用，无需装 Python）
```

GitHub Actions：改动本目录或 `.github/workflows/透明橡皮擦.yml` 时自动跑测试并产出
`透明橡皮擦-Windows-x64` artifact，也可在 Actions 页面手动触发。

## 边界

- **只有 PNG 保留透明**；保存成 JPG/BMP 时透明区域会被填成白色，所以保存对话框限定为 PNG。
- 一键抠图是零依赖的轻量方案，对**纯色 / 近纯色背景**（证件照、白底商品图、截图）效果最好；
  复杂背景、发丝级人像请配合手动橡皮擦补擦。状态栏会在边框颜色太杂时给出提示。
- 一键抠图在后台线程运行，大图也不会卡住界面；改力度重抠始终基于打开时的原图，结果可预期。
- 打包产物（exe / build / dist）按仓库规范不入库，只走 Artifact / Release 分发。
