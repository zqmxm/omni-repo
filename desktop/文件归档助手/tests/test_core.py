import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import file_archive_core as m

class T(unittest.TestCase):
    def test_category(self):
        self.assertEqual(m.category("a.JPG"), "图片")
        self.assertEqual(m.category("b.pdf"), "文档")
        self.assertEqual(m.category("c.xyz"), "其它")

    def test_target(self):
        self.assertEqual(m.target("a.jpg", "/out").parts[-2], "图片")

    def test_plan_execute_undo(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"a.jpg"; a.write_text("A")
            b = Path(d)/"b.pdf"; b.write_text("B")
            out = Path(d)/"归档"
            pairs = m.plan([str(a), str(b)], str(out))
            self.assertEqual(len(pairs), 2)
            self.assertEqual(m.execute(pairs), 2)
            self.assertTrue((out/"图片"/"a.jpg").exists())
            self.assertEqual(m.undo(pairs), 2)
            self.assertTrue(a.exists() and b.exists())

    def test_date_mode(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)/"a.jpg"; a.write_text("A")
            p = m.target(str(a), d, "日期")
            self.assertRegex(p.parts[-2], r"^\d{4}-\d{2}$")

