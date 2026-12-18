"""界面冒烟测试：验证窗口能建起来、能打开图片。需 offscreen 平台。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))


class GuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_window_can_open_image(self) -> None:
        from PySide6.QtGui import QColor, QImage

        from main import MainWindow

        window = MainWindow()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.png"
            image = QImage(30, 30, QImage.Format.Format_ARGB32)
            image.fill(QColor("#336699"))
            self.assertTrue(image.save(str(path), "PNG"))
            window.open_image(str(path))
            self.assertFalse(window.canvas.image.isNull())
            self.assertEqual(window.canvas.image.width(), 30)
        window.close()

    def test_brush_supports_one_pixel(self) -> None:
        from main import MainWindow

        window = MainWindow()
        self.assertEqual(window._size_for_slider(window.slider.minimum()), 1)
        for size in (1, 2, 3, 5, 10, 48, 300):
            self.assertEqual(window._size_for_slider(window._slider_for_size(size)), size)
        window._set_brush_size(1)
        window.brush_smaller()
        self.assertEqual(window.canvas.brush_size, 1)  # 下限不能再小
        window.brush_bigger()
        self.assertEqual(window.canvas.brush_size, 2)
        window.close()

    def test_zoom_controls_are_visible_and_synced(self) -> None:
        """缩放滑杆/百分比应存在，且滚轮与按钮、滑杆保持同步。"""
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QWheelEvent
        from PySide6.QtWidgets import QApplication

        from main import MainWindow

        window = MainWindow()
        image = QImage(40, 40, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        window.canvas.set_image(image)

        self.assertIsNotNone(window.zoom_slider)
        self.assertEqual(window.zoom_slider.minimum(), 0)
        self.assertEqual(window.zoom_slider.maximum(), 1000)
        self.assertEqual(window.zoom_label.text(), "100%")

        window.zoom_in()
        self.assertGreater(window.canvas.zoom, 1.0)
        self.assertEqual(window.zoom_label.text(), f"{window.canvas.zoom * 100:.0f}%")
        self.assertAlmostEqual(
            window._zoom_for_slider(window.zoom_slider.value()), window.canvas.zoom, places=2
        )

        window.set_zoom(0.5)
        self.assertEqual(window.zoom_label.text(), "50%")
        window.zoom_slider.setValue(window._slider_for_zoom(2.0))
        self.assertAlmostEqual(window.canvas.zoom, 2.0, places=2)

        # 画布滚轮缩放后，工具栏百分比应跟着变，且鼠标下的图片坐标不漂移
        before = window.canvas.zoom
        anchor_before = window.canvas._to_image_pos(QPointF(20, 20))
        wheel = QWheelEvent(
            QPointF(20, 20),
            QPointF(20, 20),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        window.canvas.wheelEvent(wheel)
        self.assertNotEqual(window.canvas.zoom, before)
        self.assertEqual(window.zoom_label.text(), f"{window.canvas.zoom * 100:.0f}%")
        anchor_after = window.canvas._to_image_pos(QPointF(20, 20))
        self.assertAlmostEqual(anchor_before.x(), anchor_after.x(), places=3)
        self.assertAlmostEqual(anchor_before.y(), anchor_after.y(), places=3)
        window.close()

    def test_auto_cut_action_and_slider_exist(self) -> None:
        """一键抠图按钮、力度滑杆、菜单动作都应建起来。"""
        from main import MainWindow

        window = MainWindow()
        self.assertIsNotNone(window.act_auto_cut)
        self.assertEqual(window.act_auto_cut.text(), "一键抠图")
        self.assertEqual(window.tolerance_slider.minimum(), 25)
        self.assertEqual(window.tolerance_slider.maximum(), 125)
        self.assertEqual(window.tolerance_slider.value(), 70)
        window.tolerance_slider.setValue(90)
        self.assertEqual(window.tolerance_label.text(), "90")
        window.close()

    def test_auto_cut_via_window(self) -> None:
        """窗口级一键抠图：白底图片抠完后四角变透明。"""
        from PySide6.QtGui import QColor, QImage
        from main import MainWindow

        window = MainWindow()
        image = QImage(40, 40, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        for y in range(10, 30):
            for x in range(10, 30):
                image.setPixelColor(x, y, QColor("#404040"))
        window.canvas.set_image(image)
        window._on_auto_cut_done(__import__("autocut_core").auto_cut(image, 70))
        alpha = (window.canvas.image.pixel(2, 2) >> 24) & 0xFF
        self.assertEqual(alpha, 0)
        self.assertTrue(window.act_undo.isEnabled(), "抠图后应可撤销")
        window.close()

    def _drag_canvas(self, window, button, start, end) -> None:
        """在画布上模拟一次鼠标拖动。"""
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent

        canvas = window.canvas
        pressed = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(*start),
            button,
            button,
            Qt.KeyboardModifier.NoModifier,
        )
        moved = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(*end),
            Qt.MouseButton.NoButton,
            button,
            Qt.KeyboardModifier.NoModifier,
        )
        released = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            QPointF(*end),
            button,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        canvas.mousePressEvent(pressed)
        canvas.mouseMoveEvent(moved)
        canvas.mouseReleaseEvent(released)

    def test_hand_mode_pans_without_erasing(self) -> None:
        """手掌模式左键拖动只移动视图，不擦掉任何像素。"""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage

        from main import MainWindow

        window = MainWindow()
        image = QImage(60, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        window.canvas.set_image(image)
        self.assertTrue(window.act_hand.isCheckable())
        self.assertTrue(window.act_eraser.isChecked(), "默认应是橡皮擦模式")
        window.act_hand.setChecked(True)
        self.assertTrue(window.canvas.hand_mode)
        self.assertFalse(window.act_eraser.isChecked(), "两个工具应互斥")

        old_x = window.canvas.image_rect().x()
        self._drag_canvas(window, Qt.MouseButton.LeftButton, (100, 100), (125, 110))
        self.assertEqual(window.canvas.offset.x(), 25)
        self.assertEqual(window.canvas.offset.y(), 10)
        self.assertAlmostEqual(window.canvas.image_rect().x() - old_x, 25)
        self.assertEqual((window.canvas.image.pixel(10, 10) >> 24) & 0xFF, 255)
        self.assertFalse(window.canvas._panning)
        # 点「橡皮擦」能切回去，之后左键恢复擦除
        window.act_eraser.setChecked(True)
        self.assertFalse(window.act_hand.isChecked())
        self.assertFalse(window.canvas.hand_mode)
        rect = window.canvas.image_rect()
        cx, cy = rect.center().x(), rect.center().y()
        self._drag_canvas(
            window,
            Qt.MouseButton.LeftButton,
            (cx - 5, cy - 5),
            (cx + 5, cy + 5),
        )
        self.assertEqual((window.canvas.image.pixel(30, 30) >> 24) & 0xFF, 0)
        window.close()

    def test_middle_button_pans_without_hand_mode(self) -> None:
        """不开启手掌模式时，鼠标中键也能移动画面。"""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage

        from main import MainWindow

        window = MainWindow()
        image = QImage(60, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor("#336699"))
        window.canvas.set_image(image)
        window.act_eraser.setChecked(True)
        self._drag_canvas(window, Qt.MouseButton.MiddleButton, (80, 80), (60, 95))
        self.assertEqual(window.canvas.offset.x(), -20)
        self.assertEqual(window.canvas.offset.y(), 15)
        self.assertEqual((window.canvas.image.pixel(5, 5) >> 24) & 0xFF, 255)
        # 适应窗口后视图归位
        window.fit_to_window()
        self.assertEqual(window.canvas.offset.x(), 0)
        self.assertEqual(window.canvas.offset.y(), 0)
        window.close()


if __name__ == "__main__":
    unittest.main()
