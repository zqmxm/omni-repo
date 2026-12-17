import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cam_online_core as m

class T(unittest.TestCase):
    def test_batches(self):
        self.assertEqual(m.batches(list("abcde"), 2), [["a","b"],["c","d"],["e"]])
        with self.assertRaises(ValueError): m.batches([], 0)

    def test_backoff(self):
        self.assertEqual([m.backoff(i) for i in range(1,6)], [500,1000,2000,4000,8000])
        self.assertEqual(m.backoff(99), 8000)

    def test_retry(self):
        self.assertTrue(m.should_retry(503, 1))
        self.assertFalse(m.should_retry(403, 1))
        self.assertFalse(m.should_retry(503, 4))

    def test_result_name(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = m.result_name("x/a.jpg", d)
            self.assertEqual(p.name, "a_去水印.jpg")
            p.write_bytes(b"x")
            self.assertEqual(m.result_name("x/a.jpg", d).name, "a_去水印（1）.jpg")

    def test_log(self):
        self.assertIn("完成", m.log_line("a.jpg", 200, 1, True))

