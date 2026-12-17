import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.cdp import AUTO_SCRIPT, CDPClient


class FakeClient(CDPClient):
    def __init__(self):
        self.calls = []
        self.evaluations = []

    def call(self, method, params=None, **kwargs):
        self.calls.append((method, params))
        return {}

    def evaluate(self, expression, timeout=None):
        self.evaluations.append(expression)
        if expression == "document.readyState":
            return "complete"
        return None


class CDPInjectionTests(unittest.TestCase):
    def test_navigate_reinjects_auto_script(self):
        client = FakeClient()
        client.navigate("https://example.com")
        self.assertIn(("Page.navigate", {"url": "https://example.com"}), client.calls)
        self.assertIn(AUTO_SCRIPT, client.evaluations)

    def test_auto_script_has_upload_and_select_helpers(self):
        self.assertIn("__autoFind", AUTO_SCRIPT)
        self.assertIn("__autoSelect", AUTO_SCRIPT)
        self.assertIn("__autoFocus", AUTO_SCRIPT)
        self.assertIn("type==='file'", AUTO_SCRIPT)


if __name__ == "__main__":
    unittest.main()
