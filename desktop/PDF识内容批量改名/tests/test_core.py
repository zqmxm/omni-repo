import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rename_pdf_core as m

class T(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(m.clean("  合同/编号:A  ", 10), "合同 编号 A")
        self.assertEqual(m.clean("abcdefgh", 3), "abc")

    def test_page_extract(self):
        self.assertEqual(m.page_text_extract(["首页内容", "第二页"], 1), "第二页")
        self.assertEqual(m.page_text_extract(["首页"], 9), "")

    def test_make_plan(self):
        files, pages = ["a.pdf", "b.pdf", "c.pdf"], {"a.pdf": ["年度报告"], "b.pdf": ["年度报告"], "c.pdf": []}
        plan, skipped = m.make_plan(files, pages)
        self.assertEqual(skipped, ["c.pdf"])
        self.assertEqual(Path(plan[0][1]).name, "年度报告.pdf")
        self.assertEqual(Path(plan[1][1]).name, "年度报告（1）.pdf")

    def test_undo(self):
        self.assertEqual(m.undo_log([("a", "b")]), [("b", "a")])

