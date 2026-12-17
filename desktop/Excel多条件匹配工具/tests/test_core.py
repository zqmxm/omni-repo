import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import excel_match_core as m

class T(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(m.norm("  AbC "), "abc")
        self.assertEqual(m.norm("  AbC ", ignore_case=False), "AbC")

    def test_multi_match(self):
        left = [["姓名", "部门"], ["张三", "技术"], ["李四", "财务"], ["王五", "技术"]]
        right = [["姓名", "部门", "工号"], ["张三", "技术", "A01"], ["李四", "财务", "A02"]]
        rows, missed = m.multi_match(left, right, [0, 1], [2])
        self.assertEqual(missed, 1)  # 右表表头也可作键，仅王五未匹配（表头由调用方处理）
        self.assertEqual(rows[1][-1], "A01")
        self.assertEqual(rows[2][-1], "A02")
        self.assertEqual(rows[3][-1], "")

    def test_ignore_case(self):
        rows, missed = m.multi_match([["ABC"]], [["abc", "v"]], [0], [1])
        self.assertEqual(missed, 0)
        self.assertEqual(rows[0][-1], "v")
        rows, missed = m.multi_match([["ABC"]], [["abc", "v"]], [0], [1], ignore_case=False)
        self.assertEqual(missed, 1)

    def test_empty_keys(self):
        with self.assertRaises(ValueError):
            m.multi_match([], [], [], [0])

    def test_csv_roundtrip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.csv"
            m.write_csv([["x", "y"], ["1", "2"]], p)
            self.assertEqual(m.read_table(p), [["x", "y"], ["1", "2"]])

