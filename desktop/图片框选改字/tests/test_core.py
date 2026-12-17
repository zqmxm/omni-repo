import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import image_text_core as m

class T(unittest.TestCase):
    def test_clamp_reverse(self):
        self.assertEqual(m.clamp_box((80, 60, 20, 10), 100, 100), (20, 10, 80, 60))

    def test_clamp_bounds(self):
        self.assertEqual(m.clamp_box((-5, -5, 999, 999), 100, 50), (0, 0, 100, 50))

    def test_valid(self):
        self.assertTrue(m.valid_box((10, 10, 30, 30), 100, 100))
        self.assertFalse(m.valid_box((10, 10, 11, 30), 100, 100))

    def test_text_pos(self):
        self.assertEqual(m.text_pos((0, 0, 100, 50), 20, 10), (40, 20))
        self.assertEqual(m.text_pos((0, 0, 100, 50), 20, 10, "left"), (0, 20))
        self.assertEqual(m.text_pos((0, 0, 10, 10), 50, 50), (0, 0))

    def test_batch(self):
        b = m.batch_boxes([(10, 10, 30, 30), (30, 30, 10, 10), (1, 1, 2, 2)], 100, 100)
        self.assertEqual(b, [(10, 10, 30, 30)])
        self.assertEqual(m.cover_count(b[0]), 400)

