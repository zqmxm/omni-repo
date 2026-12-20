"""截图教学对话框：在截图上框选目标，自动识别文字并提取 DOM 定位。"""
from __future__ import annotations

import io

from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QCheckBox, QMessageBox, QGroupBox,
)

from ..core.model import Locator
from ..core.ocr import recognize_region


class ScreenshotLabel(QLabel):
    """支持鼠标拖拽框选的截图标签。"""
    selection_done = Signal(int, int, int, int)  # x1,y1,x2,y2（图片像素坐标）

    def __init__(self, parent=None):
        super().__init__(parent)
        self._origin = None
        self._current = None
        self._selecting = False
        self._rect: QRect | None = None
        self.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.setMinimumSize(320, 200)
        self.setStyleSheet("background:#f0f0f0; border:1px solid #ccc;")
        self.setMouseTracking(True)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self._selecting = True
            self._rect = None

    def mouseMoveEvent(self, event):
        if self._selecting and self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._selecting and self._origin is not None:
            end = event.position().toPoint()
            rect = QRect(self._origin, end).normalized()
            # 限制在图片范围内
            if self.pixmap():
                rect = rect.intersected(self.pixmap().rect())
            if rect.width() >= 3 and rect.height() >= 3:
                self._rect = rect
                self.selection_done.emit(rect.x(), rect.y(), rect.right(), rect.bottom())
            self._selecting = False
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._rect or (self._selecting and self._origin and self._current):
            rect = self._rect if self._rect else QRect(self._origin, self._current).normalized()
            p = QPainter(self)
            p.setPen(QPen(QColor("#e74c3c"), 2))
            p.setBrush(QColor(231, 76, 60, 40))
            p.drawRect(rect)

    def clear_selection(self):
        self._rect = None
        self.update()


class TeachDialog(QDialog):
    """截图教学对话框。

    image_bytes: 当前页面截图 PNG 字节
    cdp: 已连接的 CDPClient（可为 None，此时只做 OCR）
    """

    def __init__(self, image_bytes: bytes, cdp=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("截图教学 — 框选要操作的位置")
        self.resize(900, 700)
        self.cdp = cdp
        self.locator = Locator()
        self._image = QImage.fromData(image_bytes, "PNG")
        self._pixmap = QPixmap.fromImage(self._image)
        self._ocr_enabled = True

        self._build_ui()
        self._load_image()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        tip = QLabel(
            "① 在下方截图里用鼠标框住要点击 / 输入 / 上传的位置　"
            "② 软件自动识别框内文字并提取定位信息　③ 确认后保存"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#2c3e50; font-size:12px; padding:6px; background:#eaf2f8;")
        layout.addWidget(tip)

        self.img_label = ScreenshotLabel()
        self.img_label.selection_done.connect(self.on_selected)
        layout.addWidget(self.img_label, stretch=3)

        btn_row = QHBoxLayout()
        self.btn_clear = QPushButton("清除框选")
        self.btn_clear.clicked.connect(self.img_label.clear_selection)
        self.chk_ocr = QCheckBox("识别框内文字（OCR）")
        self.chk_ocr.setChecked(True)
        self.chk_ocr.toggled.connect(self._toggle_ocr)
        btn_row.addWidget(self.btn_clear)
        btn_row.addWidget(self.chk_ocr)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        info_group = QGroupBox("识别到的定位信息（可修改）")
        info_layout = QVBoxLayout(info_group)
        info_layout.addWidget(QLabel("文字（执行时优先按此文字查找）："))
        self.txt_text = QTextEdit()
        self.txt_text.setMaximumHeight(50)
        info_layout.addWidget(self.txt_text)

        self.txt_detail = QTextEdit()
        self.txt_detail.setReadOnly(True)
        self.txt_detail.setMaximumHeight(140)
        info_layout.addWidget(self.txt_detail)
        layout.addWidget(info_group, stretch=1)

        bottom = QHBoxLayout()
        self.btn_ok = QPushButton("保存此步骤定位")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_ok.setEnabled(False)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.clicked.connect(self.reject)
        bottom.addStretch()
        bottom.addWidget(self.btn_cancel)
        bottom.addWidget(self.btn_ok)
        layout.addLayout(bottom)

    def _toggle_ocr(self, checked):
        self._ocr_enabled = checked

    def _load_image(self):
        if self._pixmap.isNull():
            QMessageBox.warning(self, "截图无效", "无法加载截图，请重新截取。")
            return
        # 按可用宽度缩放显示，但保存原始尺寸用于坐标换算
        max_w = 860
        if self._pixmap.width() > max_w:
            scaled = self._pixmap.scaledToWidth(max_w, Qt.SmoothTransformation)
            self.img_label.setPixmap(scaled)
        else:
            self.img_label.setPixmap(self._pixmap)

    def _display_to_image(self, x: int, y: int) -> tuple[int, int]:
        """把标签上的显示坐标换算成原始图片像素坐标。"""
        pix = self.img_label.pixmap()
        if pix is None or pix.isNull():
            return x, y
        # QLabel 在 AlignTop|AlignLeft 下，pixmap 从左顶部开始绘制
        ow, oh = self._pixmap.width(), self._pixmap.height()
        dw, dh = pix.width(), pix.height()
        if ow == 0 or oh == 0:
            return x, y
        return int(x * ow / dw), int(y * oh / dh)

    def on_selected(self, x1: int, y1: int, x2: int, y2: int):
        """用户在截图上完成框选。"""
        ix1, iy1 = self._display_to_image(x1, y1)
        ix2, iy2 = self._display_to_image(x2, y2)
        cx, cy = (ix1 + ix2) // 2, (iy1 + iy2) // 2

        # 相对坐标
        rel_x = cx / self._pixmap.width() if self._pixmap.width() else -1
        rel_y = cy / self._pixmap.height() if self._pixmap.height() else -1

        # 1) OCR 识别框内文字
        ocr_text = ""
        if self._ocr_enabled:
            try:
                from PIL import Image
                import numpy as np
                img_rgba = self._image.convertToFormat(QImage.Format_RGBA8888)
                ptr = img_rgba.constBits()
                arr = np.frombuffer(ptr, dtype=np.uint8).reshape(
                    img_rgba.height(), img_rgba.width(), 4)[:, :, :3]
                pil = Image.fromarray(arr)
                ocr_text = recognize_region(pil, ix1, iy1, ix2, iy2)
            except Exception as e:
                ocr_text = ""
                self.txt_detail.append(f"[OCR 失败] {e}\n")

        # 2) 通过 CDP 取框选中心的 DOM 元素信息
        info = {}
        if self.cdp is not None:
            try:
                # 截图可能是设备像素，需换算到 CSS 像素
                vw, vh = self.cdp.viewport_size()
                css_x = int(cx * vw / self._pixmap.width())
                css_y = int(cy * vh / self._pixmap.height())
                info = self.cdp.element_at(css_x, css_y)
            except Exception as e:
                self.txt_detail.append(f"[元素提取失败] {e}\n")

        if not info.get("ok", False):
            self.txt_detail.append(
                "提示：未取到 DOM 元素信息（可能是离线截图或该坐标无元素），"
                "将只使用 OCR 文字 + 坐标定位。\n"
            )
            text = ocr_text
        else:
            text = (info.get("text") or "").strip() or ocr_text

        self.txt_text.setPlainText(text)

        # 组装 Locator
        from ..core.locator import info_to_locator
        self.locator = info_to_locator(info, ocr_text=ocr_text, rel_x=rel_x, rel_y=rel_y)
        self.locator.text = text

        # 展示详情
        detail = []
        detail.append(f"框选中心：截图坐标 ({cx}, {cy})，相对位置 ({rel_x:.2f}, {rel_y:.2f})")
        detail.append(f"OCR 识别文字：{ocr_text or '（无）'}")
        if info.get("ok"):
            detail.append(f"元素标签：{info.get('tag','')}")
            detail.append(f"元素文字：{info.get('text','') or '（无）'}")
            detail.append(f"占位符：{info.get('placeholder','') or '（无）'}")
            detail.append(f"CSS：{info.get('css','')}")
            detail.append(f"XPath：{info.get('xpath','')}")
            detail.append(f"可点击：{'是' if info.get('clickable') else '否'}")
        self.txt_detail.setPlainText("\n".join(detail))
        self.btn_ok.setEnabled(True)

    def accept(self):
        # 允许用户在文本框里修改要匹配的文字
        self.locator.text = self.txt_text.toPlainText().strip()
        super().accept()

    def get_locator(self) -> Locator:
        return self.locator
