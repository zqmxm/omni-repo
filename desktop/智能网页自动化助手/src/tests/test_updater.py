import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from updater.updater import Updater, version_tuple


class UpdaterTests(unittest.TestCase):
    def test_version_tuple(self):
        self.assertEqual(version_tuple("v1.2.3"), (1, 2, 3))
        self.assertGreater(version_tuple("1.0.1"), version_tuple("1.0.0"))

    def test_safe_files_whitelist(self):
        files = [
            {"path": "src/config.py", "sha256": "a"},
            {"path": "rules/errors.json", "sha256": "b"},
            {"path": "../evil.py", "sha256": "c"},
            {"path": "outside.py", "sha256": "d"},
            {"path": "src/../../evil.py", "sha256": "e"},
        ]
        names = [x["path"] for x in files]
        safe = Updater._safe_files(files, names)
        self.assertEqual(safe, ["src/config.py", "rules/errors.json"])


if __name__ == "__main__":
    unittest.main()
