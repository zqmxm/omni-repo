import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pdf_seal_core as m

W = (255, 255, 255)
R = (200, 30, 40)

def canvas(w, h, fill=W):
    return [[fill for _ in range(w)] for _ in range(h)]

class T(unittest.TestCase):
    def test_is_red(self):
        self.assertTrue(m.is_red(R))
        self.assertFalse(m.is_red(W))
        self.assertFalse(m.is_red((100, 90, 90)))

    def test_regions(self):
        px = canvas(10, 8)
        for y in range(2, 5):
            for x in range(3, 7):
                px[y][x] = R
        self.assertEqual(m.regions(m.red_mask(px), 1), [(3, 2, 7, 5)])

    def test_whiten_clean(self):
        px = canvas(10, 8)
        for y in range(2, 5):
            for x in range(3, 7):
                px[y][x] = R
        n = m.clean(px, pad=0, min_pixels=1)
        self.assertEqual(n, 12)
        self.assertTrue(all(p == W for row in px for p in row))

    def test_small_noise_ignored(self):
        px = canvas(6, 6)
        px[1][1] = R
        self.assertEqual(m.regions(m.red_mask(px), 12), [])

    def test_expand_bounds(self):
        self.assertEqual(m.expand((2, 2, 4, 4), 5, 10, 10), (0, 0, 9, 9))

