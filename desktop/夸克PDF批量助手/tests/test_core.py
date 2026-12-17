import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import quark_pdf_core as m

class T(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(m.Task("合并", ["a.pdf", "b.pdf"]).validate(), [])
        self.assertTrue(m.Task("合并", ["a.pdf"]).validate())
        self.assertTrue(m.Task("加密", ["a.pdf"]).validate())
        self.assertTrue(m.Task("转图片", ["a.txt"]).validate())

    def test_parse_pages(self):
        self.assertEqual(m.parse_pages("1-3,5", 10), [0, 1, 2, 4])
        self.assertEqual(m.parse_pages("1-3,5", 3), [0, 1, 2])
        self.assertEqual(m.parse_pages("x,99", 3), [])

    def test_output_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            t = m.Task("合并", [str(Path(d)/"a.pdf"), str(Path(d)/"b.pdf")])
            p = m.output_path(t)
            self.assertEqual(p.name, "a_合并.pdf")
            p.write_text("x")
            self.assertEqual(m.output_path(t).name, "a_合并（1）.pdf")

    def test_queue(self):
        self.assertEqual(len(m.build_queue(["a.pdf", "b.pdf"], "合并")), 1)
        self.assertEqual(len(m.build_queue(["a.pdf", "b.pdf"], "压缩")), 2)

