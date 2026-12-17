import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import watermark_studio_core as m

class T(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(m.Options().validate(), [])
        self.assertTrue(m.Options(opacity=2).validate())
        self.assertTrue(m.Options(position="随便").validate())

    def test_anchor(self):
        self.assertEqual(m.anchor("左上", 100, 100, 20, 10, 0), (0, 0))
        self.assertEqual(m.anchor("右下", 100, 100, 20, 10, 0), (80, 90))
        self.assertEqual(m.anchor("中心", 100, 100, 20, 10, 0), (40, 45))

    def test_tile(self):
        pts = m.tile_positions(100, 100, 20, 10, 40)
        self.assertGreater(len(pts), 1)
        self.assertTrue(all(0 <= x <= 80 and 0 <= y <= 90 for x, y in pts))

    def test_render(self):
        self.assertEqual(m.render_text("{name}-{index}-{ext}", "a/b.jpg", 2), "b-2-jpg")

    def test_output(self):
        with __import__("tempfile").TemporaryDirectory() as d:
            p = m.output_path("x/a.jpg", d)
            self.assertEqual(p.name, "a_已加水印.jpg")
            p.write_bytes(b"x")
            self.assertEqual(m.output_path("x/a.jpg", d).name, "a_已加水印（1）.jpg")

