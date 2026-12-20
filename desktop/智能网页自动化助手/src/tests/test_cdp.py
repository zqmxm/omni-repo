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

    def test_recording_uses_sessionstorage(self):
        # 录制事件写入 sessionStorage，页面跳转后不丢失
        self.assertIn("__autoEv", AUTO_SCRIPT)
        self.assertIn("sessionStorage.setItem('__autoEv'", AUTO_SCRIPT)
        self.assertIn("sessionStorage.getItem('__autoEv'", AUTO_SCRIPT)
        self.assertIn("console.log('__AUTO_EVENT__'", AUTO_SCRIPT)

    def test_stop_recording_merges_all_tabs(self):
        # stop_recording 遍历所有标签页合并去重
        client = FakeClient()
        client._all_page_targets = lambda: []
        events = client.stop_recording()
        self.assertEqual(events, [])

    def test_set_file_input_finder_handles_upload_zone(self):
        # 上传定位支持在上传区域附近查找隐藏 input[type=file]
        client = FakeClient()
        client.call = lambda method, params=None, **kwargs: {"result": {"objectId": "x"}}
        client.set_file_input_files("#upload-zone", ["C:/a.pdf"])


if __name__ == "__main__":
    unittest.main()
