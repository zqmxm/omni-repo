import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import copy_sibling_core as m

class T(unittest.TestCase):
    def test_plan(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.txt", Path(d)/"b.txt"
            a.write_text("A"); b.write_text("B")
            pairs, skipped = m.plan([str(a), str(b), str(Path(d)/"不存在.txt")])
            self.assertEqual(len(pairs), 2)
            self.assertEqual(len(skipped), 1)
            self.assertEqual(Path(pairs[0][1]), Path(d)/"a"/"a.txt")

    def test_execute_undo(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"a.txt"; a.write_text("内容")
            pairs, _ = m.plan([str(a)])
            self.assertEqual(m.execute(pairs), 1)
            self.assertEqual((Path(d)/"a"/"a.txt").read_text(), "内容")
            self.assertEqual(m.undo(pairs), 1)
            self.assertTrue(a.exists())
            self.assertFalse((Path(d)/"a").exists())

    def test_skip_existing(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"a.txt"; a.write_text("A")
            (Path(d)/"a").mkdir(); (Path(d)/"a"/"a.txt").write_text("A")
            pairs, skipped = m.plan([str(a)])
            self.assertEqual(pairs, [])
            self.assertEqual(skipped, [str(a)])

