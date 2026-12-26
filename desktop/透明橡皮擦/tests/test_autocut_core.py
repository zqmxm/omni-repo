"""一键抠图算法自检（零界面、零第三方依赖）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from PySide6.QtGui import QImage, QColor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from autocut_core import auto_cut, border_purity, DEFAULT_TOLERANCE  # noqa: E402


def alpha_at(image: QImage, x: int, y: int) -> int:
    return (image.pixel(x, y) >> 24) & 0xFF


class AutoCutCoreTest(unittest.TestCase):
    def test_white_background_beats_subject(self):
        """白底 + 中灰方块：四角的白底应被擦成透明，方块中心保持不透明。"""
        image = QImage(60, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        for y in range(20, 40):
            for x in range(20, 40):
                image.setPixelColor(x, y, QColor("#808080"))

        result = auto_cut(image, 70)
        self.assertEqual(alpha_at(result, 2, 2), 0, "四角白底应被擦除")
        self.assertEqual(alpha_at(result, 30, 30), 255, "主体中心应保持不透明")

    def test_inner_same_color_not_hollowed(self):
        """主体内部与背景同色、但不与边缘连通，不应被误挖洞。"""
        image = QImage(60, 60, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        # 一个环形深色主体，里面包着一小块白色
        for y in range(10, 50):
            for x in range(10, 50):
                image.setPixelColor(x, y, QColor("#202020"))
        for y in range(25, 35):
            for x in range(25, 35):
                image.setPixelColor(x, y, QColor("#ffffff"))

        result = auto_cut(image, 70)
        self.assertEqual(alpha_at(result, 30, 30), 255, "主体内部的白块不应被挖空")
        self.assertEqual(alpha_at(result, 2, 2), 0, "外部白底应被擦除")

    def test_existing_transparency_preserved(self):
        """用户之前手动擦掉的透明区域，自动抠图后仍保持透明。"""
        image = QImage(40, 40, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        for y in range(5, 15):
            for x in range(5, 15):
                image.setPixelColor(x, y, QColor(255, 255, 255, 0))

        result = auto_cut(image, 70)
        self.assertEqual(alpha_at(result, 10, 10), 0, "已擦除区域应保持透明")

    def test_solid_image_no_crash(self):
        """整图同色也不能崩溃，且结果尺寸不变。"""
        image = QImage(30, 20, QImage.Format.Format_ARGB32)
        image.fill(QColor("#123456"))
        result = auto_cut(image, 70)
        self.assertEqual((result.width(), result.height()), (30, 20))

    def test_tolerance_range_clamped(self):
        """力度超出建议范围时应被夹紧，不抛异常。"""
        image = QImage(30, 30, QImage.Format.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        for value in (-100, 0, 500):
            result = auto_cut(image, value)
            self.assertEqual(result.width(), 30)

    def test_border_purity(self):
        """纯色边框纯度高，杂色边框纯度低。"""
        pure = QImage(40, 40, QImage.Format.Format_ARGB32)
        pure.fill(QColor("#ffffff"))
        self.assertGreaterEqual(border_purity(pure), 95)

        noisy = QImage(40, 40, QImage.Format.Format_ARGB32)
        noisy.fill(QColor("#ffffff"))
        for x in range(40):
            noisy.setPixelColor(x, 0, QColor(x * 6 % 256, (x * 13) % 256, (x * 29) % 256))
        self.assertLess(border_purity(noisy), 95)

    def test_default_tolerance_matches_android(self):
        self.assertEqual(DEFAULT_TOLERANCE, 70)


if __name__ == "__main__":
    unittest.main()
