import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pdf_edit_core as m

class T(unittest.TestCase):
    def test_fit_text(self):
        self.assertEqual(m.fit_text("abcd", "xy"), "xy  ")
        with self.assertRaises(ValueError):
            m.fit_text("ab", "abcdef")

    def test_compile_order(self):
        rules = m.compile_rules([("甲", "乙"), ("甲公司", "丙公司")])
        self.assertEqual(rules[0][0], "甲公司")

    def test_apply_and_length(self):
        text = "合同编号：A100 签订地：北京"
        rules = m.compile_rules([("A100", "B200"), ("北京", "上海")])
        out, n = m.apply_text(text, rules)
        self.assertEqual(n, 2)
        self.assertTrue(m.check_length(text, out))
        self.assertIn("B200", out)

    def test_ignore_case(self):
        rules = m.compile_rules([("abc", "xyz")])
        out, n = m.apply_text("ABC abc", rules, ignore_case=True)
        self.assertEqual(n, 2)
        self.assertEqual(len(out), len("ABC abc"))

    def test_shorter_padded(self):
        rules = m.compile_rules([("abcdef", "AB")])
        out, n = m.apply_text("abcdef", rules)
        self.assertEqual(out, "AB    ")

