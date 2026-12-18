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
from pathlib import Path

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

VERSION = "1.5.0"


# ---------------------------------------------------------------- 水印绘制（PIL）
def _font(size: int, bold: bool = False):
    p = core.font_bold_path() if bold else core.font_path()
    if p.exists():
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            pass
    return ImageFont.load_default()


def draw_watermark(pil_img, rows, scale=core.SCALE_DEFAULT, alpha=core.ALPHA_DEFAULT,
                   anchor=core.DEFAULT_POSITION, drag=None, badge=True, preview=False):
    """在图片上画打卡相机风格水印块，返回 (新图, 块矩形)。EXIF 方向已在调用前修正。"""
    img = pil_img.convert("RGB")
    lines = core.build_lines(rows)
    bw, bh = core.watermark_block_size(img.width, img.height, lines, scale)
    x, y, bw, bh = core.anchor_rect(img.width, img.height, bw, bh, anchor, drag)
    a = max(core.ALPHA_MIN, min(core.ALPHA_MAX, int(alpha)))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([x, y, x + bw, y + bh], radius=max(6, int(bw * 0.02)),
                        fill=(18, 20, 26, int(255 * a / 100)))
    fs = max(11, int(min(img.width, img.height) * 0.042 * scale * 0.62))
    pad = int(fs * 0.6)
    cy = y + pad
    f = _font(fs)
    for line in lines:
        d.text((x + pad, cy), line, font=f, fill=(255, 255, 255, 245))
        cy += int(fs * 1.5)
    # 「今日水印」标识原件：勾选才叠加整张透明层（右上 logo / 左下橙条字段 / 右下角标），
    # 不勾选则完全不加任何标识；它固定在整图四角，不随水印块的锚点/拖动跑。
    if badge:
        layer = _badge_layer(img.width, img.height)
        if layer is not None:
            # 原件层放在最上层，保证右下角标不被水印内容块盖住
            overlay = Image.alpha_composite(overlay, layer)
        else:
            _draw_badge(d, img.width, img.height)   # 素材缺失时退回文字角标
    out = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    return out, (x, y, bw, bh)


_BADGE_CACHE = {}


def _badge_layer(w, h):
    """加载标识原件透明层并按目标图片尺寸缩放；按 (w,h) 缓存避免每张重读。"""
    p = core.badge_asset_path()
    if not p.exists():
        return None
    key = (w, h)
    if key in _BADGE_CACHE:
        return _BADGE_CACHE[key]
    try:
        with Image.open(p) as src:
            layer = src.convert("RGBA").resize((max(1, w), max(1, h)), Image.LANCZOS)
        if len(_BADGE_CACHE) > 8:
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
    img = pil_img.convert("RGB")
    q = QImage(img.tobytes(), img.width, img.height, QImage.Format_RGB888)
    return q.copy()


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
            x, y, bw, bh = self._wm_rect
            self.wm_rect = (ox + x * sx, oy + y * sy, bw * sx, bh * sy)
            p = QPainter(pm)
            p.fillRect(int(self.wm_rect[0]), int(self.wm_rect[1]),
                       int(self.wm_rect[2]), int(self.wm_rect[3]), QColor(30, 32, 38, 150))
            f = QFont("Microsoft YaHei", max(8, int(self.wm_rect[3] / 6)))
            p.setFont(f); p.setPen(QColor(255, 255, 255))
            p.drawText(int(self.wm_rect[0]) + 6, int(self.wm_rect[1]) + int(self.wm_rect[3] / 3),
                       "拖动调整位置")
            p.end()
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
                self.setCursor(QCursor(Qt.ClosedHandCursor))

    def mouseMoveEvent(self, e):
        if self._dragging and self.img_pos:
            ox, oy, sx, sy = self.img_pos
            nx = (e.pos().x() - ox) / (self.image.width * sx) if sx else 0.5
            ny = (e.pos().y() - oy) / (self.image.height * sy) if sy else 0.5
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

    def __init__(self, files, outdir, rows, scale, alpha, anchor, drag, badge, fmt, quality):
        super().__init__()
        self.files, self.outdir = files, outdir
        self.rows, self.scale, self.alpha = rows, scale, alpha
        self.anchor, self.drag, self.badge = anchor, drag, badge
        self.fmt, self.quality = fmt, quality
        self._stop = False
        self.ok = self.skip = self.fail = 0

    def stop(self):
        self._stop = True

    def run(self):
        total = len(self.files)
        for i, src in enumerate(self.files):
            if self._stop:
                break
            name = core.output_name(src, self.fmt)
            dst = str(Path(self.outdir) / name)
            if core.should_skip(dst):
                self.skip += 1
                self.prog.emit(i + 1, total, f"已存在跳过：{name}")
                continue
            try:
                with Image.open(src) as im:
                    img = ImageOps.exif_transpose(im)  # EXIF 方向自动修正
                    out, _ = draw_watermark(img, self.rows, self.scale, self.alpha,
                                            self.anchor, self.drag, self.badge)
                    if self.fmt == "JPG":
                        out.save(dst, "JPEG", quality=self.quality, subsampling=0)
                    else:
                        out.save(dst, "PNG")
                self.ok += 1
                self.prog.emit(i + 1, total, f"完成：{name}")
            except Exception as ex:
                self.fail += 1
                self.prog.emit(i + 1, total, f"失败：{name} · {ex}")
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
        sv.addWidget(QLabel("水印底色（越深越遮光）"))
        self.sld_alpha = QSlider(Qt.Horizontal)
        self.sld_alpha.setRange(core.ALPHA_MIN, core.ALPHA_MAX)
        self.sld_alpha.setValue(core.ALPHA_DEFAULT)
        self.lbl_alpha = QLabel(f"底色不透明度 {core.ALPHA_DEFAULT}%")
        ah = QHBoxLayout(); ah.addWidget(self.sld_alpha, 1); ah.addWidget(self.lbl_alpha)
        sv.addLayout(ah)
        sv.addWidget(QLabel("水印位置（也可在预览里直接拖动水印块）"))
        self.cmb_pos = QComboBox()
        for label, key in core.POSITIONS: self.cmb_pos.addItem(label, key)
        self.cmb_pos.setCurrentIndex(3)
        sv.addWidget(self.cmb_pos)
        self.chk_badge = QCheckBox("显示「今日水印」标识原件")
        self.chk_badge.setToolTip("勾选＝叠加标识原件（右上 logo / 左下橙色竖条与字段 / 右下「今日水印 · 相机真实可验」角标）；不勾选＝完全不加任何标识")
        self.chk_badge.setChecked(True)
        sv.addWidget(self.chk_badge)
        self.sld_scale.valueChanged.connect(self._style_changed)
        self.sld_alpha.valueChanged.connect(self._style_changed)
        self.cmb_pos.currentIndexChanged.connect(self._style_changed)
        self.chk_badge.stateChanged.connect(self._style_changed)
        v.addWidget(gs)

        go = QGroupBox("批量与输出"); ov = QVBoxLayout(go)
        ov.addWidget(QLabel("输出目录（保留原文件名，已存在自动跳过）"))
        oh = QHBoxLayout()
        self.edt_out = QLineEdit(str(Path.home() / "加水印结果"))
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
    def _rebuild_rows(self):
        """按 self.rows 重建水印行输入区。"""
        while self.row_layout.count() > 1:
            it = self.row_layout.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self.row_edits = []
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
        return (self.sld_scale.value() / 100.0, self.sld_alpha.value(),
                self.cmb_pos.currentData(), self.drag, self.chk_badge.isChecked())

    def _style_changed(self, *_a):
        self.lbl_scale.setText(f"{self.sld_scale.value() / 100:.1f}x")
        self.lbl_alpha.setText(f"底色不透明度 {self.sld_alpha.value()}%")
        self.drag = None
        self._refresh_preview()

    def _on_drag(self, x, y):
        self.drag = core.clamp_drag(x, y)
        self._refresh_preview()

    def _refresh_preview(self):
        r = self.lst.currentRow()
        if r < 0 or r >= len(self.files):
            self.preview.set_image(None)
            return
        try:
            with Image.open(self.files[r]) as im:
                img = ImageOps.exif_transpose(im)
                scale, alpha, anchor, drag, badge = self._style()
                out, rect = draw_watermark(img, self.rows, scale, alpha, anchor, drag, badge)
                self.preview.set_image(out, rect)
        except Exception as ex:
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
        self._append_files([u.toLocalFile() for u in e.mimeData().urls()])

    # ---- 批量
    def _start(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "提示", "正在处理中，请稍候")
            return
        if not self.files:
            QMessageBox.information(self, "提示", "请先添加图片")
            return
        outdir = Path(self.edt_out.text().strip())
        outdir.mkdir(parents=True, exist_ok=True)
        scale, alpha, anchor, drag, badge = self._style()
        self.worker = Worker(self.files, str(outdir), self.rows, scale, alpha, anchor, drag,
                             badge, self.cmb_fmt.currentText(), self.spn_quality.value())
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


# ---------------------------------------------------------------- 命令行自检
def selftest() -> bool:
    """命令行自检：验证打包后字体内置、中文渲染、批量输出。"""
    lines = []
    ok_font = core.font_exists()
    lines.append(f"font_path={core.font_path()}")
    lines.append(f"font_exists={ok_font}")
    badge_p = core.badge_asset_path()
    ok_badge_asset = badge_p.exists()
    lines.append(f"badge_asset={badge_p}")
    lines.append(f"badge_asset_exists={ok_badge_asset}")
    ok_cn = ok_out = ok_badge = False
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
    except Exception as ex:
        lines.append(f"批量输出异常：{ex}")
    passed = ok_font and ok_cn and ok_out and ok_badge_asset and ok_badge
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
