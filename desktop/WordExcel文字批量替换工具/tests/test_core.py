import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import office_replace_core as m

class T(unittest.TestCase):
    def test_basic(self):
        r = m.compile_rules([("甲", "乙")])
        self.assertEqual(m.replace_text("甲和甲", r), ("乙和乙", 2))

    def test_ignore_case(self):
        r = m.compile_rules([("abc", "X")], ignore_case=True)
        self.assertEqual(m.replace_text("ABC abc", r)[1], 2)

    def test_whole_word(self):
        r = m.compile_rules([("甲", "乙")], whole_word=True)
        self.assertEqual(m.replace_text("甲 甲方", r), ("乙 甲方", 1))

    def test_rows(self):
        r = m.compile_rules([("老", "新")])
        rows, n = m.replace_rows([["老名称", 3, None], ["其它"]], r)
        self.assertEqual(n, 1)
        self.assertEqual(rows[0][1], 3)
        self.assertIsNone(rows[0][2])

    def test_output_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.docx"; p.write_text("x")
            q = m.output_path(p)
            self.assertEqual(q.name, "a_已替换.docx")
            q.write_text("y")
            self.assertEqual(m.output_path(p).name, "a_已替换（1）.docx")

