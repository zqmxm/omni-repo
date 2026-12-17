import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import copy_rename_core as m

class T(unittest.TestCase):
    def test_render(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"报告.txt"; p.write_text("x")
            s = m.render("{name}_{index}_{ext}", p, 3)
            self.assertEqual(s, "报告_3_txt")

    def test_illegal(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"a.txt"; p.write_text("x")
            self.assertNotIn("/", m.render("a/b", p))

    def test_plan_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.txt", Path(d)/"b.txt"
            a.write_text("1"); b.write_text("2")
            pairs = m.plan([str(a), str(b)], "同名", d)
            self.assertEqual(Path(pairs[0][1]).name, "同名.txt")
            self.assertEqual(Path(pairs[1][1]).name, "同名（1）.txt")

    def test_execute(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"a.txt"; a.write_text("内容")
            out = Path(d)/"out"
            pairs = m.plan([str(a)], "{name}_副本", str(out))
            self.assertEqual(m.execute(pairs), 1)
            self.assertEqual((out/"a_副本.txt").read_text(), "内容")

