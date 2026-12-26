"""透明橡皮擦 —— 像抠图一样擦掉图片中不要的像素，擦掉处为透明而非白色。

运行：python desktop/透明橡皮擦/src/main.py
打包：python desktop/透明橡皮擦/build.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal, QThread
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QImage,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSlider,
    QStatusBar,
    QToolBar,
    QWidget,
)

from autocut_core import DEFAULT_TOLERANCE, auto_cut, border_purity
from eraser_core import erase_circle, erase_line, save_png, to_argb32

APP_TITLE = "透明橡皮擦"
IMAGE_FILTER = "图片文件 (*.png *.jpg *.jpeg *.bmp *.webp);;所有文件 (*.*)"
MIN_BRUSH = 1
MAX_BRUSH = 300
MIN_ZOOM = 0.05
MAX_ZOOM = 12.0
SLIDER_STEPS = 1000
# 抠图力度滑杆范围与安卓端保持一致（25~125），默认 70
MIN_TOLERANCE = 25
MAX_TOLERANCE = 125


class AutoCutWorker(QThread):
    """在后台线程跑抠图，避免大图卡住界面。"""

    finished_ok = Signal(object)   # QImage
    failed = Signal(str)

    def __init__(self, image: QImage, tolerance: int, parent=None) -> None:
        super().__init__(parent)
        self._image = image
        self._tolerance = tolerance

    def run(self) -> None:
        try:
            result = auto_cut(self._image, self._tolerance)
            self.finished_ok.emit(result)
        except Exception as exc:  # noqa: BLE001 - 线程内必须兜住所有异常
            self.failed.emit(str(exc))


class Canvas(QWidget):
    """显示图片、棋盘格透明背景，并处理橡皮擦笔迹。"""

    stroke_started = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.image = QImage()
        self.zoom = 1.0
        # 视图平移偏移（屏幕坐标）：手掌模式 / 鼠标中键拖动时改变，不影响像素
        self.offset = QPointF(0, 0)
        self.hand_mode = False
        self.brush_size = 48
        self.feather = 0.15
        self._drawing = False
        self._last: QPointF | None = None
        self._cursor: QPointF | None = None
        self._panning = False
        self._pan_last: QPointF | None = None
        self._checker = self._make_checker_brush()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setMinimumSize(320, 240)
        self.setStyleSheet("background: #f4f5f7;")

    @staticmethod
    def _make_checker_brush() -> QBrush:
        tile = QPixmap(24, 24)
        painter = QPainter(tile)
        painter.fillRect(tile.rect(), QColor("#ffffff"))
        painter.fillRect(0, 0, 12, 12, QColor("#dcdfe5"))
        painter.fillRect(12, 12, 12, 12, QColor("#dcdfe5"))
        painter.end()
        return QBrush(tile)

    def image_rect(self) -> QRectF:
        w = self.image.width() * self.zoom
        h = self.image.height() * self.zoom
        return QRectF(
            (self.width() - w) / 2 + self.offset.x(),
            (self.height() - h) / 2 + self.offset.y(),
            w,
            h,
        )

    def _to_image_pos(self, pos) -> QPointF:
        rect = self.image_rect()
        return QPointF((pos.x() - rect.x()) / self.zoom, (pos.y() - rect.y()) / self.zoom)

    def set_image(self, image: QImage) -> None:
        self.image = image
        self.zoom = 1.0
        self.offset = QPointF(0, 0)
        self.update()

    def set_hand_mode(self, enabled: bool) -> None:
        """切换手掌模式：左键拖动变成移动画面，不再擦除像素。"""
        self.hand_mode = enabled
        self._update_cursor()
        self.update()

    def _update_cursor(self) -> None:
        if self._panning:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self.hand_mode:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.BlankCursor)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self.image.isNull():
            painter.setPen(QColor("#6b7280"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "打开一张图片开始擦除\n（也可以把图片直接拖进来）\n\n擦掉的地方是透明的，不是白色",
            )
            painter.end()
            return

        rect = self.image_rect()
        painter.fillRect(rect, self._checker)
        painter.drawImage(rect, self.image)
        painter.setPen(QPen(QColor("#aeb4bf"), 1))
        painter.drawRect(rect)

        if self._cursor is not None and not self.hand_mode and not self._panning:
            radius = self.brush_size * self.zoom / 2
            pen = QPen(QColor("#e5484d"), 1.5)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(self._cursor, radius, radius)
        painter.end()

    def mousePressEvent(self, event) -> None:
        # 手掌模式左键 / 任意模式鼠标中键：拖动只移动视图，不改像素
        if not self.image.isNull() and (
            event.button() == Qt.MouseButton.MiddleButton
            or (event.button() == Qt.MouseButton.LeftButton and self.hand_mode)
        ):
            self._panning = True
            self._pan_last = QPointF(event.position())
            self._update_cursor()
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            return
        pos = self._to_image_pos(event.position())
        self.stroke_started.emit()
        erase_circle(self.image, pos.x(), pos.y(), self.brush_size, self.feather)
        self._drawing = True
        self._last = pos
        self.update()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        self._cursor = QPointF(pos.x(), pos.y())
        if self._panning and self._pan_last is not None:
            delta = QPointF(pos) - self._pan_last
            self.offset += delta
            self._pan_last = QPointF(pos)
            self.update()
            return
        if self._drawing and self._last is not None and not self.image.isNull():
            current = self._to_image_pos(pos)
            erase_line(
                self.image,
                self._last.x(),
                self._last.y(),
                current.x(),
                current.y(),
                self.brush_size,
                self.feather,
            )
            self._last = current
        self.update()

    def mouseLeaveEvent(self, _event) -> None:
        self._cursor = None
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._panning and event.button() in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.MiddleButton,
        ):
            self._panning = False
            self._pan_last = None
            self._update_cursor()
            self.update()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drawing = False
            self._last = None

    def wheelEvent(self, event) -> None:
        if self.image.isNull():
            return
        pos = event.position()
        # 记下缩放前鼠标下面的图片坐标，缩放后让它仍留在鼠标位置
        anchor = self._to_image_pos(pos)
        old_zoom = self.zoom
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        new_zoom = max(MIN_ZOOM, min(MAX_ZOOM, old_zoom * factor))
        if new_zoom != old_zoom:
            center_x = (self.width() - self.image.width() * new_zoom) / 2
            center_y = (self.height() - self.image.height() * new_zoom) / 2
            self.offset = QPointF(
                pos.x() - anchor.x() * new_zoom - center_x,
                pos.y() - anchor.y() * new_zoom - center_y,
            )
            self.zoom = new_zoom
        self.update()
        self.window().update_zoom_ui()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1040, 720)
        self._undo: list[QImage] = []
        self._redo: list[QImage] = []
        self._current_path: Path | None = None
        self._auto_cutting = False
        self._worker: AutoCutWorker | None = None
        # 一键抠图的基准图：调力度重抠时从它重新计算，不叠加上一次的结果
        self._autocut_base: QImage | None = None

        self.canvas = Canvas(self)
        self.setCentralWidget(self.canvas)
        self.canvas.stroke_started.connect(self._begin_stroke)

        self._build_actions()
        self._build_toolbar()
        self._build_statusbar()
        self.setAcceptDrops(True)
        self._update_actions()

    # ---------- 界面 ----------
    def _build_actions(self) -> None:
        def action(text: str, shortcut: str, callback) -> QAction:
            item = QAction(text, self)
            item.setShortcut(QKeySequence(shortcut))
            item.triggered.connect(callback)
            return item

        self.act_open = action("打开图片", "Ctrl+O", self.open_image_dialog)
        self.act_save = action("保存为 PNG", "Ctrl+S", self.save_image)
        self.act_undo = action("撤销", "Ctrl+Z", self.undo)
        self.act_redo = action("重做", "Ctrl+Shift+Z", self.redo)
        self.act_fit = action("适应窗口", "0", self.fit_to_window)
        self.act_zoom_in = action("放大", "Ctrl+=", self.zoom_in)
        self.act_zoom_out = action("缩小", "Ctrl+-", self.zoom_out)
        self.act_exit = action("退出", "Ctrl+Q", self.close)
        self.act_erase_all = action("全部擦除", "", self.erase_all)
        self.act_auto_cut = action("一键抠图", "Ctrl+K", self.auto_cut_image)
        # 工具二选一：橡皮擦 / 手掌移动。互斥分组保证随时能切回橡皮擦。
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.act_eraser = QAction("橡皮擦", self)
        self.act_eraser.setCheckable(True)
        self.act_eraser.setChecked(True)
        self.act_eraser.setShortcut(QKeySequence("E"))
        self.act_eraser.setToolTip("橡皮擦：按住左键擦除像素（快捷键 E）")
        self.act_hand = QAction("手掌移动", self)
        self.act_hand.setCheckable(True)
        self.act_hand.setShortcut(QKeySequence("H"))
        self.act_hand.setToolTip("手掌移动：拖动图片（快捷键 H；鼠标中键随时可拖）")
        self.tool_group.addAction(self.act_eraser)
        self.tool_group.addAction(self.act_hand)
        self.act_eraser.toggled.connect(self._on_tool_changed)
        self.act_hand.toggled.connect(self._on_tool_changed)

        menu = self.menuBar().addMenu("文件")
        menu.addAction(self.act_open)
        menu.addAction(self.act_save)
        menu.addSeparator()
        menu.addAction(self.act_exit)
        menu = self.menuBar().addMenu("编辑")
        menu.addAction(self.act_undo)
        menu.addAction(self.act_redo)
        menu.addAction(self.act_erase_all)
        menu.addSeparator()
        menu.addAction(self.act_auto_cut)
        menu = self.menuBar().addMenu("视图")
        menu.addAction(self.act_fit)
        menu.addAction(self.act_zoom_in)
        menu.addAction(self.act_zoom_out)
        menu.addSeparator()
        menu.addAction(self.act_eraser)
        menu.addAction(self.act_hand)

    def _build_toolbar(self) -> None:
        # 第一行：文件/编辑 + 一键抠图 + 笔刷。分成两条工具栏，避免挤出 » 隐藏栏。
        edit_bar = QToolBar("编辑工具", self)
        edit_bar.setMovable(False)
        self.addToolBar(edit_bar)
        for act in (self.act_open, self.act_save, self.act_undo, self.act_redo):
            edit_bar.addAction(act)
        edit_bar.addSeparator()

        # 一键抠图：按钮 + 力度滑杆。力度越大擦得越多，改完再点一次即可重抠。
        edit_bar.addAction(self.act_auto_cut)
        edit_bar.addWidget(QLabel(" 力度 "))
        self.tolerance_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.tolerance_slider.setRange(MIN_TOLERANCE, MAX_TOLERANCE)
        self.tolerance_slider.setValue(DEFAULT_TOLERANCE)
        self.tolerance_slider.setFixedWidth(90)
        self.tolerance_slider.setToolTip("一键抠图力度：往右拉擦得更多（25~125）")
        self.tolerance_label = QLabel(str(DEFAULT_TOLERANCE))
        self.tolerance_slider.valueChanged.connect(self._on_tolerance_changed)
        edit_bar.addWidget(self.tolerance_slider)
        edit_bar.addWidget(self.tolerance_label)
        edit_bar.addSeparator()

        edit_bar.addWidget(QLabel("笔刷大小 "))
        # 滑杆位置 0~1000 按指数映射到 1~300 px，小尺寸段也能精确选中
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(0, SLIDER_STEPS)
        self.slider.setValue(self._slider_for_size(self.canvas.brush_size))
        self.slider.setFixedWidth(170)
        self.slider.valueChanged.connect(self._on_brush_changed)
        edit_bar.addWidget(self.slider)
        self.brush_label = QLabel(f"{self.canvas.brush_size} px")
        edit_bar.addWidget(self.brush_label)

        self.act_brush_smaller = QAction("−", self)
        self.act_brush_smaller.setToolTip("笔刷减小 1 px（快捷键 [）")
        self.act_brush_smaller.setShortcut(QKeySequence("["))
        self.act_brush_smaller.triggered.connect(self.brush_smaller)
        self.act_brush_bigger = QAction("+", self)
        self.act_brush_bigger.setToolTip("笔刷增大 1 px（快捷键 ]）")
        self.act_brush_bigger.setShortcut(QKeySequence("]"))
        self.act_brush_bigger.triggered.connect(self.brush_bigger)
        edit_bar.addAction(self.act_brush_smaller)
        edit_bar.addAction(self.act_brush_bigger)

        # 第二行：工具切换 + 缩放，全部直接可见，不进隐藏栏。
        view_bar = QToolBar("视图工具", self)
        view_bar.setMovable(False)
        self.addToolBar(view_bar)
        view_bar.addWidget(QLabel("工具 "))
        view_bar.addAction(self.act_eraser)
        view_bar.addAction(self.act_hand)
        view_bar.addSeparator()
        view_bar.addWidget(QLabel(" 缩放 "))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.zoom_slider.setRange(0, SLIDER_STEPS)
        self.zoom_slider.setValue(self._slider_for_zoom(self.canvas.zoom))
        self.zoom_slider.setFixedWidth(110)
        self.zoom_slider.setToolTip("图片缩放：5% ~ 1200%，也可在画面上滚轮缩放")
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider_changed)
        view_bar.addWidget(self.zoom_slider)
        self.zoom_label = QLabel(f"{self.canvas.zoom * 100:.0f}%")
        view_bar.addWidget(self.zoom_label)
        for act in (self.act_zoom_out, self.act_fit, self.act_zoom_in):
            view_bar.addAction(act)

    def _build_statusbar(self) -> None:
        self.status = QStatusBar(self)
        self.setStatusBar(self.status)
        self.hint = QLabel("橡皮擦模式：按住左键擦除；擦掉的区域保存为透明（仅 PNG）")
        self.info = QLabel()
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 0)  # 忙碌动画
        self.progress.setFixedWidth(120)
        self.progress.hide()
        self.status.addWidget(self.hint, 1)
        self.status.addPermanentWidget(self.info)
        self.status.addPermanentWidget(self.progress)
        self.update_status()

    def update_status(self) -> None:
        if self.canvas.image.isNull():
            self.info.setText("尚未打开图片")
        else:
            img = self.canvas.image
            self.info.setText(
                f"{img.width()} × {img.height()}  |  缩放 {self.canvas.zoom * 100:.0f}%"
                f"  |  笔刷 {self.canvas.brush_size} px"
            )
        self._update_actions()

    def _update_actions(self) -> None:
        has_image = not self.canvas.image.isNull()
        self.act_save.setEnabled(has_image)
        self.act_fit.setEnabled(has_image)
        self.act_zoom_in.setEnabled(has_image)
        self.act_zoom_out.setEnabled(has_image)
        self.act_erase_all.setEnabled(has_image)
        busy = getattr(self, "_auto_cutting", False)
        self.act_auto_cut.setEnabled(has_image and not busy)
        self.tolerance_slider.setEnabled(has_image and not busy)
        self.act_undo.setEnabled(bool(self._undo) and not busy)
        self.act_redo.setEnabled(bool(self._redo) and not busy)

    @staticmethod
    def _size_for_slider(value: int) -> int:
        """滑杆位置 → 笔刷像素；指数映射让 1~10 px 区间占据更多滑杆行程。"""
        ratio = max(0, min(SLIDER_STEPS, value)) / SLIDER_STEPS
        return max(MIN_BRUSH, min(MAX_BRUSH, round(MIN_BRUSH * (MAX_BRUSH / MIN_BRUSH) ** ratio)))

    @staticmethod
    def _slider_for_size(size: int) -> int:
        """笔刷像素 → 滑杆位置。"""
        size = max(MIN_BRUSH, min(MAX_BRUSH, size))
        return round(SLIDER_STEPS * math.log(size / MIN_BRUSH) / math.log(MAX_BRUSH / MIN_BRUSH))

    def _set_brush_size(self, size: int) -> None:
        size = max(MIN_BRUSH, min(MAX_BRUSH, size))
        self.canvas.brush_size = size
        self.slider.blockSignals(True)
        self.slider.setValue(self._slider_for_size(size))
        self.slider.blockSignals(False)
        self.brush_label.setText(f"{size} px")
        self.canvas.update()
        self.update_status()

    def _on_brush_changed(self, value: int) -> None:
        self._set_brush_size(self._size_for_slider(value))

    def brush_smaller(self) -> None:
        self._set_brush_size(self.canvas.brush_size - 1)

    def brush_bigger(self) -> None:
        self._set_brush_size(self.canvas.brush_size + 1)

    # ---------- 缩放 ----------
    @staticmethod
    def _zoom_for_slider(value: int) -> float:
        """滑杆位置 → 缩放比例（指数映射，小比例也能精确调）。"""
        ratio = max(0, min(SLIDER_STEPS, value)) / SLIDER_STEPS
        return MIN_ZOOM * (MAX_ZOOM / MIN_ZOOM) ** ratio

    @staticmethod
    def _slider_for_zoom(zoom: float) -> int:
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        return round(SLIDER_STEPS * math.log(zoom / MIN_ZOOM) / math.log(MAX_ZOOM / MIN_ZOOM))

    def _on_zoom_slider_changed(self, value: int) -> None:
        self.set_zoom(self._zoom_for_slider(value))

    def set_zoom(self, zoom: float) -> None:
        """统一设置缩放，保证滑杆、百分比、画面同步。"""
        self.canvas.zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(self._slider_for_zoom(self.canvas.zoom))
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{self.canvas.zoom * 100:.0f}%")
        self.canvas.update()
        self.update_status()

    def update_zoom_ui(self) -> None:
        """画布滚轮缩放后回写滑杆与百分比（不再重复设置画布 zoom）。"""
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(self._slider_for_zoom(self.canvas.zoom))
        self.zoom_slider.blockSignals(False)
        self.zoom_label.setText(f"{self.canvas.zoom * 100:.0f}%")
        self.update_status()

    # ---------- 工具切换：橡皮擦 / 手掌 ----------
    def _on_tool_changed(self, _checked: bool = False) -> None:
        hand = self.act_hand.isChecked()
        self.canvas.set_hand_mode(hand)
        if hand:
            self.hint.setText("手掌模式：拖动鼠标左键移动图片；点「橡皮擦」或按 E 切回擦除")
        else:
            self.hint.setText("橡皮擦模式：按住左键擦除；擦掉的区域保存为透明（仅 PNG）")

    # ---------- 一键抠图 ----------
    def _on_tolerance_changed(self, value: int) -> None:
        self.tolerance_label.setText(str(value))

    def auto_cut_image(self) -> None:
        """一键把背景擦成透明；力度不够/过头就调滑杆再点一次。"""
        if self._auto_cutting or self.canvas.image.isNull():
            return

        tolerance = self.tolerance_slider.value()
        # 记住当前图作为基准：连续调力度重抠时都从它计算，结果可预期
        if self._autocut_base is None:
            self._autocut_base = self.canvas.image.copy()

        # 复杂度 O(宽×高)，大图放后台线程跑，避免界面假死
        self._auto_cutting = True
        self.progress.show()
        self.hint.setText("正在一键抠图，请稍候…")
        self._update_actions()

        self._worker = AutoCutWorker(self._autocut_base.copy(), tolerance, self)
        self._worker.finished_ok.connect(self._on_auto_cut_done)
        self._worker.failed.connect(self._on_auto_cut_failed)
        self._worker.start()

    def _on_auto_cut_done(self, result: QImage) -> None:
        # 抠图前先存一份，方便 Ctrl+Z 撤销
        self._undo.append(self.canvas.image.copy())
        if len(self._undo) > 50:
            self._undo.pop(0)
        self._redo.clear()

        self.canvas.image = result
        self.canvas.update()
        self.update_status()

        purity = border_purity(result)
        if purity < 35:
            self.hint.setText(
                f"一键抠图完成（力度 {self.tolerance_slider.value()}）。"
                "边缘颜色较杂，建议用橡皮擦补擦细节。"
            )
        else:
            self.hint.setText(
                f"一键抠图完成（力度 {self.tolerance_slider.value()}）—— "
                "不满意可调力度重抠，或按 Ctrl+Z 撤销"
            )
        self._finish_auto_cut()

    def _on_auto_cut_failed(self, message: str) -> None:
        QMessageBox.warning(self, APP_TITLE, f"一键抠图失败：\n{message}")
        self.hint.setText("一键抠图失败，请换一张图片重试")
        self._finish_auto_cut()

    def _finish_auto_cut(self) -> None:
        self._auto_cutting = False
        self.progress.hide()
        self._update_actions()
        self._worker = None

    # ---------- 图像操作 ----------
    def open_image(self, path: str) -> None:
        try:
            image = to_argb32(QImage(path))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, APP_TITLE, f"打不开这张图片：\n{exc}")
            return
        self.canvas.set_image(image)
        self._current_path = Path(path)
        self._undo.clear()
        self._redo.clear()
        self._autocut_base = None
        self.fit_to_window()
        self.hint.setText(f"已打开：{Path(path).name} —— 按住鼠标左键擦除")
        self.update_status()

    def open_image_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开图片", "", IMAGE_FILTER)
        if path:
            self.open_image(path)

    def save_image(self) -> None:
        if self.canvas.image.isNull():
            return
        default = "透明橡皮擦.png"
        if self._current_path is not None:
            default = f"{self._current_path.stem}_已擦除.png"
        path, _ = QFileDialog.getSaveFileName(
            self, "保存为 PNG（保留透明）", default, "PNG 图片 (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if save_png(self.canvas.image, path):
            self.hint.setText(f"已保存：{path}（擦掉的地方是透明的）")
        else:
            QMessageBox.warning(self, APP_TITLE, f"保存失败：{path}")

    def _begin_stroke(self) -> None:
        self._undo.append(self.canvas.image.copy())
        if len(self._undo) > 50:
            self._undo.pop(0)
        self._redo.clear()
        self._autocut_base = None
        self._update_actions()

    def undo(self) -> None:
        if not self._undo:
            return
        self._redo.append(self.canvas.image.copy())
        self.canvas.image = self._undo.pop()
        self.canvas.update()
        self._autocut_base = None
        self.update_status()

    def redo(self) -> None:
        if not self._redo:
            return
        self._undo.append(self.canvas.image.copy())
        self.canvas.image = self._redo.pop()
        self.canvas.update()
        self._autocut_base = None
        self.update_status()

    def erase_all(self) -> None:
        if self.canvas.image.isNull():
            return
        answer = QMessageBox.question(
            self, APP_TITLE, "要把整张图片全部擦成透明吗？", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._begin_stroke()
        self.canvas.image.fill(0)
        self.canvas.update()

    def fit_to_window(self) -> None:
        if self.canvas.image.isNull():
            return
        margin = 48
        w = max(1, self.canvas.width() - margin)
        h = max(1, self.canvas.height() - margin)
        zoom = max(
            MIN_ZOOM,
            min(MAX_ZOOM, min(w / self.canvas.image.width(), h / self.canvas.image.height())),
        )
        self.canvas.offset = QPointF(0, 0)  # 适应窗口时回到居中
        self.set_zoom(zoom)

    def zoom_in(self) -> None:
        self.set_zoom(self.canvas.zoom * 1.25)

    def zoom_out(self) -> None:
        self.set_zoom(self.canvas.zoom / 1.25)

    # ---------- 拖拽打开 ----------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path:
                self.open_image(path)
                break


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
