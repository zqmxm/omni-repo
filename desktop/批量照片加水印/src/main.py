# -*- coding: utf-8 -*-
"""批量照片水印 · PyQt5 版（按原版 v1.0.0 行为对齐）

- 打卡相机风格多行水印；字段名 / 冒号 / 内容都可改，可增删行
- 字号倍率、底色不透明度、4 角位置，预览里可直接拖动水印块
- 保留原文件名、已存在自动跳过、JPG/质量、停止按钮、进度条、拖拽导入
- 内置微软雅黑（msyh.ttc / msyhbd.ttc）、EXIF 方向自动修正
- --selftest：验字体内置、中文渲染、批量输出，写 wm_selftest.txt
- 界面字号 A- / A+ 可调节并记忆（原版 QSS 12px 偏小，默认放大）
"""
from __future__ import annotations

import sys
import os
from pathlib import Path

# PyInstaller onefile 下自适应定位 Qt 平台插件，避免 "no Qt platform plugin" 报错。
if getattr(sys, "frozen", False):
    _base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    _cands = [_base / "PyQt5" / "Qt" / "plugins" / "platforms",
              _base / "PyQt5" / "Qt5" / "plugins" / "platforms",
              _base / "platforms"]
    for _p in _cands:
        if (_p / "qwindows.dll").exists():
            os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(_p)
            break

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photo_watermark_core as core

try:
    from PyQt5.QtCore import Qt, QThread, pyqtSignal, QPoint, QTimer
    from PyQt5.QtGui import QFont, QFontDatabase, QImage, QPixmap, QPainter, QColor, QCursor, QDesktopServices
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, QPushButton, QFileDialog,
        QListWidget, QListWidgetItem, QSlider, QSpinBox, QCheckBox, QComboBox,
        QProgressBar, QVBoxLayout, QHBoxLayout, QFrame, QMessageBox, QGroupBox,
        QToolButton, QLineEdit, QTextEdit, QSplitter, QScrollArea, QSizePolicy,
    )
    from PyQt5.QtCore import QUrl
except ImportError:
    print("缺少 PyQt5，请先安装：pip install -r requirements.txt")
    sys.exit(2)

from PIL import Image, ImageDraw, ImageFont, ImageOps

VERSION = "1.6.0"


# ---------------------------------------------------------------- 水印绘制（PIL）
def _font(size: int, bold: bool = False, font_file: str | None = None):
    # bold 与显式字体互斥：传了字体就用该字体，否则走粗体/默认
    p = core.resolve_font_path(font_file) if font_file else (core.font_bold_path() if bold else core.font_path())
    if p.exists():
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            pass
    return ImageFont.truetype(str(core.resolve_font_path("msyh.ttc")), size)


def draw_watermark(pil_img, rows, scale=core.SCALE_DEFAULT,
                   anchor=core.DEFAULT_POSITION, drag=None, badge=True, preview=False,
                   font_file: str | None = None,
                   badge_top_pct: int | None = None, badge_bottom_pct: int | None = None):
    """在图片上画打卡相机风格水印文字，返回 (新图, 块矩形)。EXIF 方向已在调用前修正。

    v1.6.0：不再绘制深色底块；白字带 1px 淡描边保证浅色照片上可读。
    """
    img = pil_img.convert("RGB")
    lines = core.build_lines(rows)
    bw, bh = core.watermark_block_size(img.width, img.height, lines, scale, font_file=font_file)
    x, y, bw, bh = core.anchor_rect(img.width, img.height, bw, bh, anchor, drag)
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    fs = max(11, int(min(img.width, img.height) * 0.042 * scale * 0.62))
    pad = int(fs * 0.6)
    cy = y + pad
    f = _font(fs, font_file=font_file)
    for line in lines:
        tx = x + pad
        # 淡描边代替原来的黑底，浅色/深色背景都能看清
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            d.text((tx + dx, cy + dy), line, font=f, fill=(30, 32, 38, 110))
        d.text((tx, cy), line, font=f, fill=(255, 255, 255, 245))
        cy += int(fs * 1.5)
    # 角标标识：勾选才叠加。右上=方块艺术字，右下=今日水印/真实可验/防伪码。
    # 两张素材按短边等比缩放、固定在整图右上角与右下角，不随水印块锚点/拖动跑。
    if badge:
        layer = _badge_layer(img.width, img.height, badge_top_pct, badge_bottom_pct)
        if layer is not None:
            # 标识层放在最上层，保证角标不被水印内容块盖住
            overlay = Image.alpha_composite(overlay, layer)
        else:
            _draw_badge(d, img.width, img.height)   # 素材缺失时退回文字角标
    out = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    return out, (x, y, bw, bh)


_BADGE_CACHE = {}


def _badge_layer(w, h, top_pct=None, bottom_pct=None):
    """把两张标识素材按整图宽度的百分比缩放，分别贴到右上角与右下角；按 (w,h,pct,pct) 缓存。
    返回一张与 (w,h) 同尺寸的透明层，其余区域完全透明。
    top_pct / bottom_pct 为占整图宽度的百分比（10-60），None 时用记忆值。"""
    top_pct = core.read_badge_scale("top") if top_pct is None else int(top_pct)
    bottom_pct = core.read_badge_scale("bottom") if bottom_pct is None else int(bottom_pct)
    top_pct = max(core.BADGE_PCT_MIN, min(core.BADGE_PCT_MAX, top_pct))
    bottom_pct = max(core.BADGE_PCT_MIN, min(core.BADGE_PCT_MAX, bottom_pct))
    key = (w, h, top_pct, bottom_pct)
    if key in _BADGE_CACHE:
        return _BADGE_CACHE[key]
    top_p, bottom_p = core.badge_corner_paths()
    if not (top_p.exists() and bottom_p.exists()):
        return None
    try:
        short = min(w, h)
        layer = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
        margin = max(4, int(short * 0.02))          # 距边缘留白
        # 角标宽度按"整图宽度 × 百分比"计算，右上/右下各自独立可调。
        # 高度按素材宽高比等比缩放，封顶为图高的一定比例防超宽图角标过大盖画面。
        # 右上角方块艺术字
        tw = max(40, int(w * top_pct / 100.0))
        with Image.open(top_p) as src:
            timg = src.convert("RGBA")
            th = max(1, int(timg.height * tw / timg.width))
            max_th = max(1, int(h * 0.28))
            if th > max_th:
                th = max_th
                tw = max(40, int(timg.width * th / timg.height))
            timg = timg.resize((tw, th), Image.LANCZOS)
            layer.alpha_composite(timg, (w - margin - tw, margin))
        # 右下角今日水印/真实可验/防伪码
        bw = max(48, int(w * bottom_pct / 100.0))
        with Image.open(bottom_p) as src:
            bimg = src.convert("RGBA")
            bh = max(1, int(bimg.height * bw / bimg.width))
            max_bh = max(1, int(h * 0.30))
            if bh > max_bh:
                bh = max_bh
                bw = max(48, int(bimg.width * bh / bimg.height))
            bimg = bimg.resize((bw, bh), Image.LANCZOS)
            layer.alpha_composite(bimg, (w - margin - bw, h - margin - bh))
        if len(_BADGE_CACHE) > 16:
            _BADGE_CACHE.clear()
        _BADGE_CACHE[key] = layer
        return layer
    except Exception:
        return None


def _draw_badge(d, w, h):
    """原版右下角角标：小号淡黄「今日水印」+「相机 真实可验」深色小标签。
    尺寸按短边取 2.4%，永远固定在整图右下角，绝不盖到画面中间。"""
    base = max(10, min(64, int(min(w, h) * 0.024)))
    f1 = _font(base, bold=True)
    f2 = _font(max(9, int(base * 0.72)))
    m = max(8, int(min(w, h) * 0.02))
    try:
        tw1 = d.textbbox((0, 0), "今日水印", font=f1)[2]
        tw_cam = d.textbbox((0, 0), "相机 ", font=f2)[2]
        tw_tag = d.textbbox((0, 0), "真实可验", font=f2)[2]
    except Exception:
        tw1, tw_cam, tw_tag = base * 4, base * 2, base * 3
    tag_pad = max(3, int(base * 0.22))
    tag_w = tw_tag + tag_pad * 2
    total_w = max(tw1, tw_cam + tag_w)
    line1_h = int(base * 1.35)
    line2_h = int(base * 1.25)
    x = w - m - total_w
    y1 = h - m - line2_h - line1_h
    y2 = y1 + line1_h
    # 淡描边保证白底/暗底都能看清
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        d.text((x + dx, y1 + dy), "今日水印", font=f1, fill=(120, 110, 80, 110))
    d.text((x, y1), "今日水印", font=f1, fill=(255, 246, 214, 235))
    d.text((x, y2), "相机 ", font=f2, fill=(245, 240, 220, 220))
    tx = x + tw_cam
    d.rounded_rectangle([tx, y2 + int(base * 0.12), tx + tag_w, y2 + line2_h],
                        radius=max(2, int(base * 0.12)), fill=(58, 62, 70, 215))
    d.text((tx + tag_pad, y2 + int(base * 0.16)), "真实可验", font=f2,
           fill=(255, 255, 255, 240))


def pil_to_qimage(pil_img):
    """PIL 图像转 QImage：显式指定 bytesPerLine 并保活底层 bytes，避免原生越界读崩溃。"""
    img = pil_img.convert("RGB")
    data = img.tobytes("raw", "RGB")  # 必须保留引用；QImage(bytes, ...) 只借用指针不复制
    q = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888)
    return q.copy()  # 在 data 仍有效时完成深拷贝


# ---------------------------------------------------------------- QSS（原版样式，字号可放大）
def make_qss(fs: int) -> str:
    """界面字号与控件尺寸联动放大，避免只改字不改行高导致挤在一起。"""
    fs = max(core.UI_FS_MIN, min(core.UI_FS_MAX, int(fs)))
    small = max(11, int(fs * 0.82))     # 提示文字
    title = int(fs * 1.35)              # 主标题
    pad_v = max(7, int(fs * 0.5))
    pad_h = max(10, int(fs * 0.75))
    min_h = int(fs * 2.1)               # 按钮 / 输入框最小高度
    groove = max(5, int(fs * 0.3))
    handle = max(15, int(fs * 0.95))
    group_pad = int(fs * 0.9)
    return f"""
    QMainWindow, QWidget {{ background:#f5f6f8; font-family:'Microsoft YaHei',sans-serif; font-size:{fs}px; }}
    QPushButton {{ background:#ffffff; color:#374151; border:1px solid #d8dce3;
                   border-radius:7px; padding:{pad_v}px {pad_h}px; min-height:{min_h}px; font-size:{fs}px; }}
    QPushButton:hover {{ background:#f0f3f9; border-color:#b9c2d0; }}
    QPushButton#primary {{ background:#2563eb; color:#fff; border:none; font-weight:600; }}
    QPushButton#primary:hover {{ background:#1d4ed8; }}
    QPushButton#mini {{ padding:3px 8px; font-size:{small}px; border-style:dashed;
                        min-width:{int(fs*1.4)}px; min-height:{int(fs*1.6)}px; }}
    QPushButton#mini:hover {{ background:#e8f0fe; border-color:#2563eb; }}
    QGroupBox {{ font-weight:600; font-size:{fs}px; color:#4a4e57; border:1px solid #e2e5ea;
                 border-radius:8px; margin-top:{int(fs*0.7)}px; padding-top:{group_pad}px; background:#fff; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:10px; padding:0 4px; }}
    QLineEdit, QTextEdit, QComboBox, QSpinBox {{ border:1px solid #d8dce3; border-radius:6px;
                 padding:{pad_v}px; min-height:{min_h}px; background:#fff; font-size:{fs}px; }}
    QComboBox::drop-down {{ width:{int(fs*1.4)}px; }}
    QLabel {{ font-size:{fs}px; color:#4a4e57; }}
    QLabel#title {{ font-size:{title}px; font-weight:700; color:#2f3238; }}
    QLabel#hint {{ font-size:{small}px; color:#9aa0aa; }}
    QLabel#count {{ font-size:{small}px; color:#6b7280; }}
    QListWidget {{ border:1px solid #d8dce3; border-radius:6px; background:#fff; font-size:{fs}px; }}
    QListWidget::item {{ padding:{max(4,int(fs*0.35))}px {max(6,int(fs*0.5))}px; min-height:{int(fs*1.5)}px; }}
    QProgressBar {{ border:1px solid #d8dce3; border-radius:6px; text-align:center;
                    background:#fff; font-size:{small}px; min-height:{int(fs*1.3)}px; }}
    QProgressBar::chunk {{ background:#2563eb; border-radius:5px; }}
    QSlider::groove:horizontal {{ height:{groove}px; background:#e2e5ea; border-radius:3px; }}
    QSlider::handle:horizontal {{ width:{handle}px; height:{handle}px; margin:-{int(handle*0.35)}px 0;
                    border-radius:{int(handle/2)}px; background:#2563eb; }}
    QScrollArea {{ background:transparent; border:none; }}
    QScrollBar:vertical {{ width:{max(8,int(fs*0.6))}px; background:#f5f6f8; }}
    QScrollBar::handle:vertical {{ background:#c9cfd9; border-radius:4px; }}
    QCheckBox {{ font-size:{fs}px; spacing:{int(fs*0.4)}px; }}
    QCheckBox::indicator {{ width:{int(fs*0.95)}px; height:{int(fs*0.95)}px; }}
    """


# ---------------------------------------------------------------- 预览画布
class Preview(QLabel):
    """预览画布：支持鼠标拖动水印块调整位置。"""

    moved = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(420, 340)
        self.setStyleSheet("background:#1e1f26; border-radius:8px;")
        self.setText("导入图片后显示预览")
        self.setMouseTracking(True)
        self.image = None            # PIL 原图
        self.wm_rect = None          # 块在画布控件中的显示矩形，用于命中判断
        self._wm_rect = None         # 水印块在原图上的矩形
        self.img_pos = None          # (x, y, w, h) 缩放后的图片显示区
        self._dragging = False
        self._drag_pos = QPoint()
        self._grab_offset = QPoint(0, 0)   # 按下点相对水印块中心的偏移，拖动时保持抓握点不飘
        self.setAcceptDrops(True)

    def set_image(self, pil_img, rect=None):
        self.image = pil_img.convert("RGB") if pil_img else None
        self._wm_rect = rect
        self._redraw()

    def _redraw(self):
        if self.image is None:
            self.setText("导入图片后显示预览")
            self.setPixmap(QPixmap())
            return
        q = QImage(pil_to_qimage(self.image))
        cw, ch = self.width(), self.height()
        self.img_pos = None
        pm = QPixmap.fromImage(q).scaled(cw, ch, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        sx, sy = pm.width() / self.image.width, pm.height() / self.image.height
        ox, oy = (cw - pm.width()) // 2, (ch - pm.height()) // 2
        self.img_pos = (ox, oy, sx, sy)
        if self._wm_rect:
            # 只记录拖动命中区域，不在预览上叠加任何文字/色块
            x, y, bw, bh = self._wm_rect
            self.wm_rect = (ox + x * sx, oy + y * sy, bw * sx, bh * sy)
        self.setPixmap(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._redraw()

    def mousePressEvent(self, e):
        if self.wm_rect and e.button() == Qt.LeftButton:
            x, y, w, h = self.wm_rect
            if x <= e.pos().x() <= x + w and y <= e.pos().y() <= y + h:
                self._dragging = True
                self._drag_pos = e.pos()
                # 记录按下点相对块中心的偏移：拖动时保持"抓住的是这一角"，不跳到光标中心
                cx, cy = x + w / 2.0, y + h / 2.0
                self._grab_offset = QPoint(int(e.pos().x() - cx), int(e.pos().y() - cy))
                self.setCursor(QCursor(Qt.ClosedHandCursor))

    def mouseMoveEvent(self, e):
        if self._dragging and self.img_pos:
            ox, oy, sx, sy = self.img_pos
            # 用光标位置减去抓握偏移，得到"块中心"的新位置，再换算成原图归一化坐标
            cx = e.pos().x() - self._grab_offset.x()
            cy = e.pos().y() - self._grab_offset.y()
            nx = (cx - ox) / (self.image.width * sx) if sx else 0.5
            ny = (cy - oy) / (self.image.height * sy) if sy else 0.5
            self.moved.emit(*core.clamp_drag(nx, ny))
        elif self.wm_rect:
            x, y, w, h = self.wm_rect
            self.setCursor(QCursor(Qt.OpenHandCursor)
                           if x <= e.pos().x() <= x + w and y <= e.pos().y() <= y + h
                           else QCursor(Qt.ArrowCursor))

    def mouseReleaseEvent(self, e):
        self._dragging = False
        self.setCursor(QCursor(Qt.ArrowCursor))


# ---------------------------------------------------------------- 批量线程
class Worker(QThread):
    prog = pyqtSignal(int, int, str)
    finished_one = pyqtSignal(str)

    def __init__(self, files, outdir, rows, scale, anchor, drag, badge, fmt, quality,
                 font_file=None, badge_top_pct=None, badge_bottom_pct=None):
        super().__init__()
        self.files, self.outdir = files, outdir
        self.rows, self.scale = rows, scale
        self.anchor, self.drag, self.badge = anchor, drag, badge
        self.fmt, self.quality = fmt, quality
        self.font_file = font_file
        self.badge_top_pct, self.badge_bottom_pct = badge_top_pct, badge_bottom_pct
        self._stop = False
        self.ok = self.skip = self.fail = 0

    def stop(self):
        self._stop = True

    def run(self):
        total = len(self.files)
        used_names: set[str] = set()
        try:
            for i, src in enumerate(self.files):
                if self._stop:
                    break
                # 同名图片加数字后缀，避免互相覆盖或被「已存在跳过」误吞
                name = core.unique_output_name(src, self.fmt, used_names)
                dst = str(Path(self.outdir) / name)
                if core.should_skip(dst):
                    self.skip += 1
                    self.prog.emit(i + 1, total, f"已存在跳过：{name}")
                    continue
                try:
                    with Image.open(src) as im:
                        img = ImageOps.exif_transpose(im)  # EXIF 方向自动修正
                        out, _ = draw_watermark(img, self.rows, self.scale,
                                                self.anchor, self.drag, self.badge,
                                                font_file=self.font_file,
                                                badge_top_pct=self.badge_top_pct,
                                                badge_bottom_pct=self.badge_bottom_pct)
                        if self.fmt == "JPG":
                            out.save(dst, "JPEG", quality=self.quality, subsampling=0)
                        else:
                            out.save(dst, "PNG")
                    self.ok += 1
                    self.prog.emit(i + 1, total, f"完成：{name}")
                except Exception as ex:
                    self.fail += 1
                    self.prog.emit(i + 1, total, f"失败：{name} · {ex}")
        finally:
            # 无论正常结束/停止/异常，都发出结束信号，保证界面按钮能恢复
            self.finished_one.emit(
                f"完成：成功 {self.ok}，已存在跳过 {self.skip}，失败 {self.fail}，结果已保存到输出目录")


# ---------------------------------------------------------------- 主窗口
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{core.TITLE}  v{VERSION}")
        self._init_geometry()
        self.rows = core.normalize_rows(core.DEFAULT_ROWS)
        self.files: list[str] = []
        self.drag = None
        self._preview_cache_path = None   # 预览源图缓存：拖动时避免反复读磁盘
        self._preview_cache_img = None
        self.ui_fs = core.read_ui_font_size()
        self.worker = None
        self._build_ui()
        self.setStyleSheet(make_qss(self.ui_fs))
        self.setAcceptDrops(True)
        self._rebuild_rows()
        self._refresh_preview()

    # ---- 布局
    def _build_ui(self):
        c = QWidget(); self.setCentralWidget(c)
        root = QVBoxLayout(c)
        head = QHBoxLayout()
        t = QLabel(core.TITLE); t.setObjectName("title")
        s = QLabel(core.SUBTITLE); s.setObjectName("hint")
        head.addWidget(t); head.addWidget(s); head.addStretch(1)
        self.btn_font_dn = QPushButton("A-"); self.btn_font_dn.setObjectName("mini")
        self.lbl_font = QLabel(f"{self.ui_fs}px")
        self.btn_font_up = QPushButton("A+"); self.btn_font_up.setObjectName("mini")
        self.btn_font_dn.clicked.connect(lambda: self._change_font(-2))
        self.btn_font_up.clicked.connect(lambda: self._change_font(2))
        head.addWidget(QLabel("界面字体")); head.addWidget(self.btn_font_dn)
        head.addWidget(self.lbl_font); head.addWidget(self.btn_font_up)
        self.btn_fit = QPushButton("⛶ 适应屏幕"); self.btn_fit.setObjectName("mini")
        self.btn_fit.setToolTip("按屏幕比例还原窗口（F11 全屏 / 退出全屏）")
        self.btn_fit.clicked.connect(self._fit_screen)
        head.addWidget(self.btn_fit)
        root.addLayout(head)

        # 三栏 QSplitter：窗口放大/缩小时按 2:5:4 等比分配，不再被压成竖长方形
        sp = QSplitter(Qt.Horizontal)
        sp.setChildrenCollapsible(False)
        left = self._left_panel(); left.setMinimumWidth(220)
        center = self._center_panel(); center.setMinimumWidth(380)
        right = QScrollArea(); right.setWidgetResizable(True)
        right.setFrameShape(QFrame.NoFrame)
        right.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        right.setWidget(self._right_panel())
        right.setMinimumWidth(470)
        sp.addWidget(left); sp.addWidget(center); sp.addWidget(right)
        sp.setStretchFactor(0, 2); sp.setStretchFactor(1, 5); sp.setStretchFactor(2, 4)
        self.splitter = sp
        root.addWidget(sp, 1)

        self.status = QLabel("就绪"); self.status.setObjectName("hint")
        root.addWidget(self.status)

    def _init_geometry(self):
        """初始窗口按屏幕可用区等比取 88%，并限制极端长宽比。"""
        geo = QApplication.primaryScreen().availableGeometry()
        w, h = int(geo.width() * 0.88), int(geo.height() * 0.88)
        if w / max(1, h) > 1.75: w = int(h * 1.75)
        if h / max(1, w) > 1.15: h = int(w / 1.15)
        self.setMinimumSize(1080, 720)
        self.resize(w, h)

    def _fit_screen(self):
        """适应屏幕：退出全屏则按屏幕比例还原；全屏则铺满。F11 同效。"""
        if self.isFullScreen():
            self.showNormal(); self._init_geometry()
            self._apply_splitter_ratio()
        else:
            self.showMaximized()
            self._apply_splitter_ratio()

    def _apply_splitter_ratio(self):
        """最大化/还原后按 2:5:4 重新分配，保持三栏等比。"""
        total = max(1, self.splitter.width())
        self.splitter.setSizes([int(total * 2 / 11), int(total * 5 / 11), int(total * 4 / 11)])

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F11:
            if self.isFullScreen():
                self.showNormal(); self._init_geometry(); self._apply_splitter_ratio()
            else:
                self.showFullScreen(); self._apply_splitter_ratio()
        else:
            super().keyPressEvent(e)

    def resizeEvent(self, e):
        # QSplitter 的 setStretchFactor 已保证窗口缩放时 2:5:4 等比分配；
        # 这里不强制 setSizes，避免覆盖用户手动拖拽的分栏宽度。
        super().resizeEvent(e)

    def _change_font(self, d):
        self.ui_fs = core.write_ui_font_size(self.ui_fs + d)
        self.lbl_font.setText(f"{self.ui_fs}px")
        self.setStyleSheet(make_qss(self.ui_fs))
        self._rebuild_rows()   # 行编辑框高度随字号联动

    def _left_panel(self):
        g = QGroupBox("图片列表（支持拖拽导入图片）")
        v = QVBoxLayout(g)
        self.lst = QListWidget(); self.lst.setSelectionMode(QListWidget.ExtendedSelection)
        self.lst.currentRowChanged.connect(lambda _r: self._refresh_preview())
        v.addWidget(self.lst, 1)
        self.lbl_count = QLabel("共 0 张"); self.lbl_count.setObjectName("count")
        v.addWidget(self.lbl_count)
        h = QHBoxLayout()
        b1 = QPushButton("添加图片"); b2 = QPushButton("添加文件夹")
        b3 = QPushButton("移除选中")
        b1.clicked.connect(self._add_images); b2.clicked.connect(self._add_folder)
        b3.clicked.connect(self._remove_selected)
        for b in (b1, b2, b3): h.addWidget(b)
        v.addLayout(h)
        tip = QLabel("只从导入列表里剔除选中的图片，不影响正在运行的软件。")
        tip.setObjectName("hint"); tip.setWordWrap(True); v.addWidget(tip)
        return g

    def _center_panel(self):
        g = QGroupBox("预览")
        v = QVBoxLayout(g)
        self.preview = Preview(); self.preview.moved.connect(self._on_drag)
        v.addWidget(self.preview, 1)
        h1 = QLabel("提示：修改内容/样式后预览实时更新"); h1.setObjectName("hint")
        h2 = QLabel("可直接用鼠标拖动预览中的水印块调整位置"); h2.setObjectName("hint")
        v.addWidget(h1); v.addWidget(h2)
        return g

    def _right_panel(self):
        w = QWidget(); v = QVBoxLayout(w)
        self.g_rows = QGroupBox("水印内容（可增删行，字段名 / 冒号 / 内容都可改）")
        self.g_rows.setMinimumWidth(430)
        self.g_rows.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.row_layout = QVBoxLayout(self.g_rows)
        self.row_layout.setSpacing(8)
        self.btn_add_row = QPushButton("添加一行"); self.btn_add_row.setObjectName("mini")
        self.btn_add_row.setToolTip("在末尾追加一行水印")
        self.btn_add_row.clicked.connect(self._add_row)
        self.row_layout.addWidget(self.btn_add_row)
        v.addWidget(self.g_rows, 3)

        gs = QGroupBox("样式"); sv = QVBoxLayout(gs)
        sv.addWidget(QLabel("字号（越大越醒目）"))
        self.sld_scale = QSlider(Qt.Horizontal)
        self.sld_scale.setRange(50, 300); self.sld_scale.setValue(100)
        self.lbl_scale = QLabel("1.0x")
        sh = QHBoxLayout(); sh.addWidget(self.sld_scale, 1); sh.addWidget(self.lbl_scale)
        sv.addLayout(sh)
        # 两个角标各自独立大小（占整图宽度百分比）
        self.sld_badge_top = QSlider(Qt.Horizontal)
        self.sld_badge_top.setRange(core.BADGE_PCT_MIN, core.BADGE_PCT_MAX)
        self.sld_badge_top.setValue(core.read_badge_scale("top"))
        self.lbl_badge_top = QLabel(f"{self.sld_badge_top.value()}%")
        hbt = QHBoxLayout(); hbt.addWidget(QLabel("右上标识大小"), 0); hbt.addWidget(self.sld_badge_top, 1); hbt.addWidget(self.lbl_badge_top, 0)
        sv.addLayout(hbt)
        self.sld_badge_bottom = QSlider(Qt.Horizontal)
        self.sld_badge_bottom.setRange(core.BADGE_PCT_MIN, core.BADGE_PCT_MAX)
        self.sld_badge_bottom.setValue(core.read_badge_scale("bottom"))
        self.lbl_badge_bottom = QLabel(f"{self.sld_badge_bottom.value()}%")
        hbb = QHBoxLayout(); hbb.addWidget(QLabel("右下角标大小"), 0); hbb.addWidget(self.sld_badge_bottom, 1); hbb.addWidget(self.lbl_badge_bottom, 0)
        sv.addLayout(hbb)
        sv.addWidget(QLabel("水印字体（原图细体＝今日水印同款·等线）"))
        self.cmb_font = QComboBox()
        for label, fkey in core.WATERMARK_FONTS:
            self.cmb_font.addItem(label, fkey)
        # 恢复上次选择；记忆文件里没有则用默认(图中同款)
        saved_font = core.read_watermark_font()
        font_idx = next((i for i, (_l, fk) in enumerate(core.WATERMARK_FONTS) if fk == saved_font), 0)
        self.cmb_font.setCurrentIndex(font_idx)
        sv.addWidget(self.cmb_font)
        sv.addWidget(QLabel("水印位置（也可在预览里直接拖动水印块）"))
        self.cmb_pos = QComboBox()
        for label, key in core.POSITIONS: self.cmb_pos.addItem(label, key)
        self.cmb_pos.setCurrentIndex(2)   # 默认左下角
        sv.addWidget(self.cmb_pos)
        self.chk_badge = QCheckBox("显示「今日水印」标识原件")
        self.chk_badge.setToolTip("勾选＝叠加标识原件（右上 logo / 左下橙色竖条与字段 / 右下「今日水印 · 相机真实可验」角标）；不勾选＝完全不加任何标识")
        self.chk_badge.setChecked(True)
        sv.addWidget(self.chk_badge)
        self.sld_scale.valueChanged.connect(self._style_changed)
        self.sld_badge_top.valueChanged.connect(lambda v: self._badge_scale_changed("top", v))
        self.sld_badge_bottom.valueChanged.connect(lambda v: self._badge_scale_changed("bottom", v))
        self.cmb_font.currentIndexChanged.connect(self._font_changed)
        self.cmb_pos.currentIndexChanged.connect(self._style_changed)
        self.chk_badge.stateChanged.connect(self._style_changed)
        v.addWidget(gs)

        go = QGroupBox("批量与输出"); ov = QVBoxLayout(go)
        ov.addWidget(QLabel("输出目录（保留原文件名，已存在自动跳过）"))
        oh = QHBoxLayout()
        _desktop = Path.home() / "Desktop"
        if not _desktop.exists():
            _alt = Path.home() / "桌面"
            if _alt.exists():
                _desktop = _alt
        self.edt_out = QLineEdit(str(_desktop / "加水印结果"))
        bb = QPushButton("选择输出目录"); bb.clicked.connect(self._pick_out)
        oh.addWidget(self.edt_out, 1); oh.addWidget(bb); ov.addLayout(oh)
        fh = QHBoxLayout()
        self.cmb_fmt = QComboBox(); self.cmb_fmt.addItems(core.OUTPUT_FORMATS)
        self.spn_quality = QSpinBox()
        self.spn_quality.setRange(core.QUALITY_MIN, core.QUALITY_MAX)
        self.spn_quality.setValue(core.QUALITY_DEFAULT)
        fh.addWidget(QLabel("格式")); fh.addWidget(self.cmb_fmt)
        fh.addWidget(QLabel("质量")); fh.addWidget(self.spn_quality)
        ov.addLayout(fh)
        bh = QHBoxLayout()
        self.btn_run = QPushButton("批量添加水印"); self.btn_run.setObjectName("primary")
        self.btn_stop = QPushButton("停止"); self.btn_stop.setEnabled(False)
        self.btn_run.clicked.connect(self._start); self.btn_stop.clicked.connect(self._stop)
        bh.addWidget(self.btn_run, 2); bh.addWidget(self.btn_stop, 1); ov.addLayout(bh)
        self.bar = QProgressBar(); self.bar.setValue(0)
        ov.addWidget(self.bar)
        v.addWidget(go)
        return w

    # ---- 水印行
    @staticmethod
    def _clear_layout(layout):
        """递归清空布局：同时删除 widget 与嵌套 layout，避免行残留堆叠。"""
        while layout.count():
            it = layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            sub = it.layout()
            if sub is not None:
                MainWindow._clear_layout(sub)

    def _rebuild_rows(self):
        """按 self.rows 重建水印行输入区（先彻底清空旧行，杜绝堆叠）。"""
        # 清空除末尾「添加一行」按钮外的所有行
        while self.row_layout.count() > 1:
            it = self.row_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            sub = it.layout()
            if sub is not None:
                self._clear_layout(sub)
        self.row_edits = []
        self.row_layout.update()
        gap = max(4, int(self.ui_fs * 0.45))
        for i, (label, sep, value) in enumerate(self.rows):
            h = QHBoxLayout()
            h.setSpacing(gap); h.setContentsMargins(0, 0, 0, 0)
            e1 = QLineEdit(label); e1.setToolTip("字段名可修改")
            e1.setMinimumWidth(int(self.ui_fs * 3.6))
            e2 = QLineEdit(sep); e2.setMaximumWidth(max(46, int(self.ui_fs * 2.6)))
            e2.setMinimumWidth(int(self.ui_fs * 1.8))
            e2.setToolTip("分隔符可修改，例如：")
            e3 = QTextEdit(value)
            e3.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            e3.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self._auto_height(e3)
            d = QPushButton("×"); d.setObjectName("mini"); d.setToolTip("删除这一行")
            for e in (e1, e2): e.textChanged.connect(self._rows_changed)
            e3.textChanged.connect(self._rows_changed)
            e3.textChanged.connect(lambda _=None, w=e3: self._auto_height(w))
            d.clicked.connect(lambda _c, idx=i: self._del_row(idx))
            h.addWidget(e1, 2); h.addWidget(e2, 1); h.addWidget(e3, 6); h.addWidget(d)
            self.row_layout.insertLayout(self.row_layout.count() - 1, h)
            self.row_edits.append((e1, e2, e3))

    def _auto_height(self, te):
        """按内容行数给输入框高度，避免固定高度把第二行文字裁掉。"""
        n = te.toPlainText().count("\n") + 1
        h = int(self.ui_fs * 1.9) * n + int(self.ui_fs * 1.2)
        te.setMinimumHeight(min(int(self.ui_fs * 9), max(int(self.ui_fs * 3.0), h)))
        te.setMaximumHeight(int(self.ui_fs * 9))

    def _collect_rows(self):
        return [(a.text(), b.text(), c.toPlainText()) for a, b, c in self.row_edits]

    def _rows_changed(self):
        self.rows = core.normalize_rows(self._collect_rows())
        self._refresh_preview()

    def _add_row(self):
        self.rows = core.add_row(self._collect_rows())
        self._rebuild_rows(); self._refresh_preview()

    def _del_row(self, i):
        self.rows = core.remove_row(self._collect_rows(), i)
        self._rebuild_rows(); self._refresh_preview()

    # ---- 样式与预览
    def _style(self):
        return (self.sld_scale.value() / 100.0,
                self.cmb_pos.currentData(), self.drag, self.chk_badge.isChecked(),
                self.cmb_font.currentData(),
                self.sld_badge_top.value(), self.sld_badge_bottom.value())

    def _badge_scale_changed(self, which, v):
        core.write_badge_scale(which, v)
        lbl = self.lbl_badge_top if which == "top" else self.lbl_badge_bottom
        lbl.setText(f"{v}%")
        self._refresh_preview()

    def _font_changed(self, *_a):
        core.write_watermark_font(self.cmb_font.currentData())
        self._style_changed()

    def _style_changed(self, *_a):
        self.lbl_scale.setText(f"{self.sld_scale.value() / 100:.1f}x")
        self.drag = None
        self._refresh_preview()

    def _on_drag(self, x, y):
        self.drag = core.clamp_drag(x, y)
        self._refresh_preview()

    def _refresh_preview(self):
        r = self.lst.currentRow()
        if r < 0 or r >= len(self.files):
            self.preview.set_image(None)
            self._preview_cache_path = self._preview_cache_img = None
            return
        path = self.files[r]
        try:
            # 源图缓存：同一张图拖动/调样式时不再反复读磁盘，显著减少拖动卡顿
            if self._preview_cache_path != path or self._preview_cache_img is None:
                with Image.open(path) as im:
                    img = ImageOps.exif_transpose(im).copy()
                self._preview_cache_path = path
                self._preview_cache_img = img
            img = self._preview_cache_img
            scale, anchor, drag, badge, font_file, btp, bbp = self._style()
            out, rect = draw_watermark(img, self.rows, scale, anchor, drag, badge,
                                       font_file=font_file, badge_top_pct=btp, badge_bottom_pct=bbp)
            self.preview.set_image(out, rect)
        except Exception as ex:
            self.preview.set_image(None)   # 预览失败时清空旧图，避免误导
            self._preview_cache_path = self._preview_cache_img = None
            self.status.setText(f"预览失败：{ex}")

    # ---- 导入 / 输出
    def _append_files(self, paths):
        added = 0
        for p in paths:
            if core.is_image(p) and p not in self.files:
                self.files.append(p)
                self.lst.addItem(QListWidgetItem(Path(p).name))
                added += 1
        self.lbl_count.setText(f"共 {len(self.files)} 张")
        if added:
            self.status.setText(f"已添加 {added} 张")
            self._refresh_preview()

    def _add_images(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "选择图片", "",
                                             "图片文件 (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)")
        self._append_files(fs)

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d: self._append_files(core.collect_images(d))

    def _remove_selected(self):
        sel = [i.row() for i in self.lst.selectedIndexes()]
        if not sel:
            QMessageBox.information(self, "提示", "请先在列表里选中要移除的图片")
            return
        # 若被移除的正好是缓存预览图，先清缓存，避免残留
        removed_paths = {self.files[i] for i in sel}
        if self._preview_cache_path in removed_paths:
            self._preview_cache_path = self._preview_cache_img = None
        for i in sorted(sel, reverse=True):
            self.lst.takeItem(i); del self.files[i]
        self.lbl_count.setText(f"共 {len(self.files)} 张")
        self.status.setText(f"已移除 {len(sel)} 张")
        self._refresh_preview()

    def _pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if d: self.edt_out.setText(d)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        # 拖入文件：直接收图片；拖入文件夹：递归收集其中图片
        paths = []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if not p:
                continue
            if Path(p).is_dir():
                paths.extend(core.collect_images(p))
            else:
                paths.append(p)
        self._append_files(paths)

    # ---- 批量
    def _start(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "提示", "正在处理中，请稍候")
            return
        if not self.files:
            QMessageBox.information(self, "提示", "请先添加图片")
            return
        ok, reason = core.valid_output_dir(self.edt_out.text())
        if not ok:
            QMessageBox.warning(self, "输出目录无效", reason)
            return
        outdir = Path(self.edt_out.text().strip())
        scale, anchor, drag, badge, font_file, btp, bbp = self._style()
        # 传副本：处理期间用户增删列表不影响正在运行的批量任务
        self.worker = Worker(list(self.files), str(outdir), list(self.rows), scale, anchor, drag,
                             badge, self.cmb_fmt.currentText(), self.spn_quality.value(),
                             font_file, btp, bbp)
        self.worker.prog.connect(self._on_prog)
        self.worker.finished_one.connect(self._on_done)
        self.btn_run.setEnabled(False); self.btn_stop.setEnabled(True)
        self.bar.setMaximum(len(self.files)); self.bar.setValue(0)
        self.status.setText("开始处理")
        self.worker.start()

    def _stop(self):
        if self.worker:
            self.worker.stop(); self.status.setText("正在停止")

    def _on_prog(self, i, total, msg):
        self.bar.setValue(i)
        self.status.setText(f"处理 {i}/{total} · {msg}")

    def _on_done(self, msg):
        self.btn_run.setEnabled(True); self.btn_stop.setEnabled(False)
        self.status.setText(msg)

    def closeEvent(self, e):
        """关闭窗口时先停批量线程并等待退出，避免 QThread 仍在运行时被销毁而崩溃。"""
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        super().closeEvent(e)


# ---------------------------------------------------------------- 命令行自检
def selftest() -> bool:
    """命令行自检：验证打包后字体内置、中文渲染、批量输出。"""
    lines = []
    ok_font = core.font_exists()
    lines.append(f"font_path={core.font_path()}")
    lines.append(f"font_exists={ok_font}")
    badge_tp, badge_bp = core.badge_corner_paths()
    ok_badge_asset = badge_tp.exists() and badge_bp.exists()
    lines.append(f"badge_topright={badge_tp}")
    lines.append(f"badge_bottomright={badge_bp}")
    lines.append(f"badge_asset_exists={ok_badge_asset}")
    ok_cn = ok_out = ok_badge = ok_fonts = ok_badge_scale = ok_qimage = False
    # 字体选择：每个选项都能解析到存在的字体文件
    try:
        resolved = [(label, core.resolve_font_path(fk)) for label, fk in core.WATERMARK_FONTS]
        for label, fp in resolved:
            lines.append(f"font[{label}]={fp} exists={fp.exists()}")
        ok_fonts = all(fp.exists() for _l, fp in resolved)
        lines.append(f"font_options={len(resolved)} all_resolve={ok_fonts}")
    except Exception as ex:
        lines.append(f"字体解析异常：{ex}")
    try:
        f = _font(28)
        img = Image.new("RGB", (640, 200), (245, 246, 248))
        d = ImageDraw.Draw(img)
        d.text((20, 60), "测试水印 · 中文渲染", font=f, fill=(30, 32, 38))
        img.save("测试水印.png")
        ok_cn = Path("测试水印.png").exists()
    except Exception as ex:
        lines.append(f"中文渲染异常：{ex}")
    try:
        base = Image.new("RGB", (640, 360), (200, 210, 220))
        rows = core.normalize_rows(core.DEFAULT_ROWS)
        out, _ = draw_watermark(base, rows, badge=True)
        out.save("wm_selftest_out.jpg", "JPEG", quality=core.QUALITY_DEFAULT)
        ok_out = Path("wm_selftest_out.jpg").exists()
        no_badge, _ = draw_watermark(base, rows, badge=False)
        # 勾选与不勾选必须在右上角/右下角产生差异，其余（水印内容块）保持一致
        a, b = out.convert("RGB"), no_badge.convert("RGB")
        diff = sum(1 for y in range(0, 360, 3) for x in range(0, 640, 3)
                   if a.getpixel((x, y)) != b.getpixel((x, y)))
        ok_badge = diff > 20
        lines.append(f"badge_on_off_diff_pixels={diff}")
        # 两角标独立缩放：右上调大 vs 右下调大，必须产生不同的图
        big_top, _ = draw_watermark(base, rows, badge=True, badge_top_pct=50, badge_bottom_pct=12)
        big_bot, _ = draw_watermark(base, rows, badge=True, badge_top_pct=12, badge_bottom_pct=50)
        at, bt = big_top.convert("RGB"), big_bot.convert("RGB")
        sd = sum(1 for y in range(0, 360, 3) for x in range(0, 640, 3)
                 if at.getpixel((x, y)) != bt.getpixel((x, y)))
        ok_badge_scale = sd > 20
        lines.append(f"badge_independent_scale_diff={sd}")
    except Exception as ex:
        lines.append(f"批量输出异常：{ex}")
    # 回归防护：宽度非 4 的倍数时，Qt 默认 4 字节对齐步长会越界读取导致原生崩溃
    try:
        for w, h in ((1707, 1280), (641, 3), (4, 4)):
            probe = Image.new("RGB", (w, h), (12, 34, 56))
            q = pil_to_qimage(probe)
            assert q.width() == w and q.height() == h and q.bytesPerLine() >= w * 3
            assert q.pixelColor(0, 0).red() == 12 and q.pixelColor(w - 1, h - 1).red() == 12
        ok_qimage = True
        lines.append("pil_to_qimage_unaligned_width=OK")
    except Exception as ex:
        lines.append(f"QImage 转换异常：{ex}")
    passed = (ok_font and ok_cn and ok_out and ok_badge_asset and ok_badge
              and ok_fonts and ok_badge_scale and ok_qimage)
    lines.append("SELFTEST_PASS" if passed else "SELFTEST_FAIL")
    txt = "\n".join(lines) + "\n"
    core.selftest_log_path().write_text(txt, encoding="utf-8")
    print(txt)
    return passed


def main():
    if "--selftest" in sys.argv:
        return 0 if selftest() else 1
    app = QApplication(sys.argv)
    # 内置微软雅黑（与原版一致）
    for p in (core.font_path(), core.font_bold_path()):
        if p.exists(): QFontDatabase.addApplicationFont(str(p))
    app.setFont(QFont("Microsoft YaHei"))
    w = MainWindow(); w.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
