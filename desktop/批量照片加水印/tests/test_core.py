import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import photo_watermark_core as m

class T(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(m.Options().validate(), [])
        self.assertTrue(m.Options(corner="中间").validate())

    def test_font_size(self):
        self.assertEqual(m.font_size(1000, 500, 0.04), 20)
        self.assertGreaterEqual(m.font_size(10, 10), 12)

    def test_corner(self):
        self.assertEqual(m.corner_pos("左上", 100, 100, 20, 10, 0), (0, 0))
        self.assertEqual(m.corner_pos("右下", 100, 100, 20, 10, 0), (80, 90))

    def test_watermark_text(self):
        self.assertEqual(m.watermark_text(m.Options(text="{date} {name}"), "x/IMG.jpg", "2026-12-18"), "2026-12-18 IMG")

    def test_date(self):
        self.assertRegex(m.date_text("/不存在xyz.jpg"), r"^\d{4}-\d{2}-\d{2}$")

