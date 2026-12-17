import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import file_archive_pro_core as m

RULES = [m.Rule(r"发票|invoice", "财务"), m.Rule(r"\.jpg$|\.png$", "图片")]

class T(unittest.TestCase):
    def test_match_order(self):
        self.assertEqual(m.match(RULES, "12月发票.jpg"), "财务")
        self.assertEqual(m.match(RULES, "a.png"), "图片")
        self.assertIsNone(m.match(RULES, "readme.txt"))

    def test_excluded(self):
        self.assertTrue(m.excluded("temp.tmp", [r"\.tmp$"]))
        self.assertFalse(m.excluded("a.jpg", [r"\.tmp$"]))

    def test_plan(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"发票12月.jpg"; a.write_text("A")
            b = Path(d)/"临时.tmp"; b.write_text("B")
            pairs, skipped = m.plan([str(a), str(b)], str(Path(d)/"归档"), RULES, [r"\.tmp$"])
            self.assertEqual(skipped, [str(b)])
            self.assertEqual(Path(pairs[0][1]).parts[-2], "财务")

    def test_execute_log_undo(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"发票.jpg"; a.write_text("A")
            pairs, _ = m.plan([str(a)], str(Path(d)/"归档"), RULES)
            self.assertEqual(m.execute(pairs), 1)
            log = Path(d)/"撤销日志.json"; m.save_log(pairs, str(log))
            self.assertEqual(m.undo(str(log)), 1)
            self.assertTrue(a.exists())

