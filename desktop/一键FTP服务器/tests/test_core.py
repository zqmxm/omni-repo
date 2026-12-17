import unittest
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ftp_server_core as m

class T(unittest.TestCase):
    def test_validate(self):
        with tempfile.TemporaryDirectory() as d:
            c = m.Config(root=d, port=2121, user="u")
            self.assertEqual(c.validate(), [])
            c.port = 80
            self.assertTrue(any("管理员" in x for x in c.validate()))
        self.assertTrue(m.Config(root="/不存在的路径xyz", user="u").validate())

    def test_perm(self):
        self.assertEqual(m.Config(readonly=True).perm(), "elradfmw")
        self.assertIn("adw", m.Config(readonly=False).perm())

    def test_pick_port(self):
        p = m.pick_port(39000, 5)
        self.assertIsNotNone(p)
        self.assertTrue(39000 <= p < 39005)

    def test_lan_ip(self):
        ip = m.lan_ip()
        self.assertRegex(ip, r"^\d+\.\d+\.\d+\.\d+$")

    def test_hint(self):
        self.assertIn("ftp://", m.client_hint(m.Config(port=2121, user="guest")))

