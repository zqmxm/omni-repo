import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import folder_order_core as m

class T(unittest.TestCase):
    def test_width_prefix(self):
        self.assertEqual(m.width(9), 2); self.assertEqual(m.width(100), 3)
        self.assertEqual(m.prefix(3, 100), "003")

    def test_strip(self):
        self.assertEqual(m.strip_prefix("01 报告"), (1, "报告"))
        self.assertEqual(m.strip_prefix("报告"), (None, "报告"))
        self.assertEqual(m.strip_prefix("2-合同"), (2, "合同"))

    def test_order(self):
        self.assertEqual(m.order(["乙", "01 甲"]), ["乙", "01 甲"])  # Unicode 码点：乙 < 甲
        self.assertEqual(m.order(["乙", "01 甲"], by="given"), ["乙", "01 甲"])

    def test_plan(self):
        p = m.plan(["丙", "甲", "乙"], by="given")
        self.assertEqual([b for _a,b in p], ["01 丙", "02 甲", "03 乙"])

    def test_restore(self):
        self.assertEqual(m.restore(["01 甲", "无前缀"]), [("01 甲", "甲")])

