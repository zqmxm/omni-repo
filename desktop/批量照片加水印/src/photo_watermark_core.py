# -*- coding: utf-8 -*-
"""批量照片加水印 · 核心算法（纯标准库，可独立自检）

按原版 v1.0.0（PyQt5 + 内置微软雅黑）行为对齐：
打卡相机风格多行水印、4 角锚点、拖动归一化、保留原文件名、
已存在自动跳过、EXIF 方向、命令行自检。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "批量照片水印"
TITLE = "批量照片水印"
SUBTITLE = "打卡相机风格 · 时间地点经纬度备注可改 · 批量自动处理"

# 原版归档内支持扩展名
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff")

# 原版常量：4 角位置（left_top / right_top / left_bottom / right_bottom）
POSITIONS = (
    ("左上角", "left_top"),
    ("右上角", "right_top"),
    ("左下角", "left_bottom"),
    ("右下角", "right_bottom"),
)
DEFAULT_POSITION = "left_bottom"

# 原版默认 5 行：字段名 / 分隔符 / 内容
DEFAULT_ROWS = (
    ("时 间", "：", "2026.08.24 11:46:21"),
    ("地 点", "：", "温州市 · 温州理工学院(滨海校区)"),
    ("经纬度", "：", "27.803992°N,120.784684°E"),
    ("备 注", "：", "金海海城丁山工业区一搬迁"),
)
MAX_ROWS = 12
DEFAULT_SEP = "："

# 样式范围（字号倍率）
SCALE_MIN, SCALE_MAX, SCALE_DEFAULT = 0.5, 3.0, 1.0
QUALITY_MIN, QUALITY_MAX, QUALITY_DEFAULT = 50, 100, 95
MARGIN_RATIO = 0.025  # 水印块距图片边缘比例

# 界面字号（原版 QSS 12px 偏小；默认放大到 20px，可 A-/A+ 调节并记忆）
UI_FS_MIN, UI_FS_MAX, UI_FS_DEFAULT = 12, 36, 20

OUTPUT_FORMATS = ("JPG", "PNG")

# 水印字体选项：(显示名, 字体文件标识)。
# 今日水印相机原图=细体（等线常规，笔画细而清晰），设为默认；
# 另提供等线 Light / 微软雅黑 Light 更细选项，原粗体等选项保留。
# 内置 fonts 目录里有的用内置(保证跨机一致)，否则查 Windows 系统字体，再回退雅黑。
WATERMARK_FONTS = (
    ("今日水印同款·细体（等线）", "Deng.ttf"),
    ("今日水印同款·更细（等线 Light）", "Dengl.ttf"),
    ("今日水印同款·柔和（微软雅黑 Light）", "msyhl.ttc"),
    ("微软雅黑常规", "msyh.ttc"),
    ("微软雅黑粗体", "msyhbd.ttc"),
    ("等线粗体", "Dengb.ttf"),
    ("黑体", "simhei.ttf"),
    ("楷体", "simkai.ttf"),
    ("宋体", "simsun.ttc"),
    ("仿宋", "simfang.ttf"),
)
DEFAULT_WATERMARK_FILE = "Deng.ttf"
LEGACY_DEFAULT_WATERMARK_FILE = "msyhbd.ttc"

# 角标大小：占整图宽度的百分比（右上 logo / 右下「今日水印」角标各自独立）
BADGE_TOP_DEFAULT = 22
BADGE_BOTTOM_DEFAULT = 26
BADGE_PCT_MIN = 10
BADGE_PCT_MAX = 60


def settings_path() -> Path:
    """界面字号等偏好：放在用户主目录，不写死盘符。"""
    return Path.home() / f".{APP_NAME}" / "settings.json"


def normalize_rows(rows) -> list[tuple[str, str, str]]:
    """规范水印行：去控制字符、限制行数、分隔符缺省冒号。"""
    out = []
    for row in list(rows)[:MAX_ROWS]:
        if isinstance(row, dict):
            label = str(row.get("label", ""))
            sep = str(row.get("sep", DEFAULT_SEP))
            value = str(row.get("value", ""))
        else:
            label, sep, value = (list(row) + ["", "", ""])[:3]
            label, sep, value = str(label), str(sep), str(value)
        clean = lambda s: "".join(c for c in s if c == "\n" or ord(c) >= 32)
        out.append((clean(label), clean(sep) or DEFAULT_SEP, clean(value)))
    return out


def add_row(rows, label="", sep=DEFAULT_SEP, value=""):
    """在末尾追加一行水印；超过 MAX_ROWS 不再追加。新增行字段名为空，不显示「新字段」。"""
    cur = normalize_rows(rows)
    if len(cur) >= MAX_ROWS:
        return cur
    return normalize_rows(cur + [(label, sep, value)])


def remove_row(rows, index: int):
    cur = normalize_rows(rows)
    if 0 <= index < len(cur):
        del cur[index]
    return cur


def build_lines(rows) -> list[str]:
    """行 -> 绘制文本（字段名 + 分隔符 + 内容，多行内容拆行）。"""
    lines = []
    for label, sep, value in normalize_rows(rows):
        # 字段名与内容都为空的行（如刚点「添加一行」尚未填写）不绘制，避免多出孤立分隔符
        if not label.strip() and not value.strip():
            continue
        parts = value.split("\n")
        lines.append(f"{label}{sep}{parts[0]}")
        lines.extend(parts[1:])
    return lines


def watermark_block_size(img_w: int, img_h: int, lines: list[str], scale: float,
                         font_file: str | None = None) -> tuple[int, int]:
    """估算水印块尺寸：优先用真实字体测量行宽，无法测量时回退经验公式。

    关键：块宽必须接近实际渲染宽度。旧经验公式用未乘 0.62 的 base 且按
    max_chars*0.58 估宽，实测高估约 68%（642px 文字估成 1081px），在竖图/
    方图上块宽≈图宽甚至超过图宽，anchor_rect 把 x clamp 到 0，导致水平
    完全拖不动、只能上下移动。用真实字体 textlength 测量即可根治。
    """
    scale = max(SCALE_MIN, min(SCALE_MAX, float(scale)))
    # 与 main.draw_watermark 的实际绘制公式保持一致
    fs = max(11, int(min(img_w, img_h) * 0.042 * scale * 0.62))
    pad = int(fs * 0.6)
    line_h = int(fs * 1.5)

    max_text_w = 0.0
    try:
        from PIL import ImageFont, ImageDraw, Image as _Image
        fp = resolve_font_path(font_file)
        fnt = ImageFont.truetype(str(fp), fs)
        _d = ImageDraw.Draw(_Image.new("RGB", (1, 1)))
        max_text_w = max((_d.textlength(x, font=fnt) for x in lines), default=0.0)
    except Exception:
        max_text_w = 0.0

    if max_text_w > 0:
        # 真实宽度 + 左右内边距；留出一点余量容纳描边
        w = int(max_text_w + pad * 2 + 4)
    else:
        # 回退经验公式（无 PIL 环境下自检仍可运行）
        base = max(12, int(min(img_w, img_h) * 0.042 * scale))
        max_chars = max((len(x) for x in lines), default=4)
        w = int(base * (max_chars * 0.58 + 2.4))
    # 块宽不超过图宽（含边距），否则水平无移动空间
    w = min(w, max(40, img_w - 2))
    h = int(pad + line_h * len(lines))
    return max(40, w), max(30, h)


def anchor_rect(img_w: int, img_h: int, bw: int, bh: int,
                anchor: str = DEFAULT_POSITION,
                drag: tuple[float, float] | None = None) -> tuple[int, int, int, int]:
    """4 角锚点；drag 为拖动后的归一化左上角 (0~1)，优先于 anchor。"""
    margin = int(min(img_w, img_h) * MARGIN_RATIO)
    if drag is not None:
        x = float(drag[0]) * img_w - bw / 2
        y = float(drag[1]) * img_h - bh / 2
    else:
        x = margin if anchor.endswith("left") or anchor.startswith("left") else img_w - bw - margin
        y = margin if anchor.endswith("top") else img_h - bh - margin
    x = max(0, min(img_w - bw, int(x)))
    y = max(0, min(img_h - bh, int(y)))
    return x, y, bw, bh


def clamp_drag(x: float, y: float) -> tuple[float, float]:
    """拖动落点归一化并限幅，避免水印块跑出画面。"""
    return max(0.0, min(1.0, float(x))), max(0.0, min(1.0, float(y)))


def output_name(src: str | Path, fmt: str = "JPG") -> str:
    """保留原文件名，只换扩展名。"""
    stem = Path(src).stem
    fmt = (fmt or "JPG").upper()
    return f"{stem}.jpg" if fmt == "JPG" else f"{stem}.png"


def unique_output_name(src: str | Path, fmt: str, used: set[str]) -> str:
    """同名图片（不同目录）输出时加数字后缀去重，避免被「已存在跳过」误吞。
    used 为本次任务已占用的输出文件名集合（不含扩展名比较）。"""
    name = output_name(src, fmt)
    if name.lower() not in used:
        used.add(name.lower())
        return name
    stem = Path(name).stem
    ext = Path(name).suffix
    k = 2
    while f"{stem}_{k}{ext}".lower() in used:
        k += 1
    new = f"{stem}_{k}{ext}"
    used.add(new.lower())
    return new


def valid_output_dir(text: str) -> tuple[bool, str]:
    """校验输出目录输入：空 / 非法字符 / 不可创建 给出可读原因。"""
    s = (text or "").strip()
    if not s:
        return False, "输出目录不能为空"
    bad = set('<>:"|?*')
    # Windows 盘符冒号允许出现在 "C:" 里，去掉首段盘符的冒号后再查非法字符
    probe = s[2:] if len(s) > 1 and s[1] == ":" else s
    if any(c in bad for c in probe):
        return False, "输出目录含有非法字符（\\ / : * ? \" < > | 中除盘符外不允许）"
    try:
        p = Path(s)
        p.mkdir(parents=True, exist_ok=True)
        if not p.is_dir():
            return False, "该路径不是文件夹"
    except Exception as ex:
        return False, f"无法创建输出目录：{ex}"
    return True, ""


def should_skip(dst: str | Path) -> bool:
    """已存在自动跳过。"""
    return Path(dst).exists()


def is_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTS


def collect_images(folder: str | Path) -> list[str]:
    """添加文件夹：递归收集支持格式。"""
    out = []
    for root, _dirs, files in os.walk(str(folder)):
        for f in files:
            if is_image(f):
                out.append(os.path.join(root, f))
    return sorted(out)


def _bundled_fonts_dir() -> Path:
    """内置字体目录：PyInstaller 解包目录优先，其次源码 assets。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "fonts" if getattr(sys, "_MEIPASS", None) else base / "assets" / "fonts"


def resolve_font_path(font_file: str | None = None) -> Path:
    """按字体文件标识找字体：内置目录 → Windows 系统字体 → 回退内置雅黑。
    保证用户选的字体在别的电脑上即使没内置，也能用系统同名字体。"""
    name = font_file or DEFAULT_WATERMARK_FILE
    bundled = _bundled_fonts_dir() / name
    if bundled.exists():
        return bundled
    sysdir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
    if sysdir.exists():
        return sysdir
    return _bundled_fonts_dir() / "msyh.ttc"


def font_path(font_file: str | None = None) -> Path:
    """兼容旧调用；可传字体文件标识返回对应字体路径。"""
    return resolve_font_path(font_file)


def badge_asset_path() -> Path:
    """「今日水印」标识原件透明层（打包后位于 _MEIPASS 根目录）。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "badge_original.png" if getattr(sys, "_MEIPASS", None) else base / "assets" / "badge_original.png"


def badge_corner_paths() -> tuple:
    """新标识素材：右上角方块艺术字 + 右下角今日水印/真实可验/防伪码。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    sub = "" if getattr(sys, "_MEIPASS", None) else "assets"
    return (base / sub / "badge_topright.png", base / sub / "badge_bottomright.png")


def font_bold_path() -> Path:
    return resolve_font_path("msyhbd.ttc")


def font_exists() -> bool:
    return resolve_font_path("msyh.ttc").exists() and resolve_font_path("msyhbd.ttc").exists()


def selftest_log_path() -> Path:
    return Path.cwd() / "wm_selftest.txt"


def _read_settings() -> dict:
    import json
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_setting(key: str, value):
    import json
    try:
        data = _read_settings()
        data[key] = value
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def read_ui_font_size() -> int:
    """读记忆的界面字号；文件坏/越界回退默认值。"""
    try:
        v = int(_read_settings().get("ui_font_size"))
        if UI_FS_MIN <= v <= UI_FS_MAX:
            return v
    except Exception:
        pass
    return UI_FS_DEFAULT


def write_ui_font_size(v: int) -> int:
    v = max(UI_FS_MIN, min(UI_FS_MAX, int(v)))
    _write_setting("ui_font_size", v)
    return v


def read_watermark_font() -> str:
    """读记忆的水印字体文件标识；首次升级自动切到同款细体，用户手动选过则尊重选择。"""
    data = _read_settings()
    v = data.get("watermark_font")
    valid = {f for _label, f in WATERMARK_FONTS}
    if v not in valid:
        return DEFAULT_WATERMARK_FILE
    # 旧版默认粗体（未手动改过）在升级后自动切换为同款细体
    if v == LEGACY_DEFAULT_WATERMARK_FILE and not data.get("watermark_font_manual"):
        return DEFAULT_WATERMARK_FILE
    return v


def write_watermark_font(v: str) -> str:
    valid = {f for _label, f in WATERMARK_FONTS}
    v = v if v in valid else DEFAULT_WATERMARK_FILE
    _write_setting("watermark_font", v)
    _write_setting("watermark_font_manual", True)
    return v


def read_badge_scale(which: str) -> int:
    """读角标大小百分比（占整图宽度）。which='top' 右上 / 'bottom' 右下。"""
    default = BADGE_TOP_DEFAULT if which == "top" else BADGE_BOTTOM_DEFAULT
    key = f"badge_{which}_pct"
    try:
        v = int(_read_settings().get(key))
        if BADGE_PCT_MIN <= v <= BADGE_PCT_MAX:
            return v
    except Exception:
        pass
    return default


def write_badge_scale(which: str, v: int) -> int:
    v = max(BADGE_PCT_MIN, min(BADGE_PCT_MAX, int(v)))
    _write_setting(f"badge_{which}_pct", v)
    return v
