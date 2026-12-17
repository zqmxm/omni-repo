import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cam_offline_core as m

def canvas(w,h,c=(10,20,30)):
    return [[c for _ in range(w)] for _ in range(h)]

class T(unittest.TestCase):
    def test_clamp(self):
        self.assertEqual(m.clamp(-5), 0); self.assertEqual(m.clamp(300), 255)

    def test_neighbors(self):
        px, mask = canvas(5,5), [[False]*5 for _ in range(5)]
        mask[2][2] = True
        self.assertEqual(m.neighbors(px, mask, 2, 2), (10,20,30))

    def test_fill(self):
        px, mask = canvas(5,5), [[False]*5 for _ in range(5)]
        mask[2][2] = True
        self.assertEqual(m.fill(px, mask), 1)
        self.assertEqual(px[2][2], (10,20,30))

    def test_feather(self):
        px, mask = canvas(5,5), [[False]*5 for _ in range(5)]
        mask[2][2] = True
        self.assertEqual(m.feather(px, mask), 4)

    def test_inpaint(self):
        px, mask = canvas(5,5), [[False]*5 for _ in range(5)]
        mask[2][2] = True
        self.assertGreater(m.inpaint(px, mask), 1)

