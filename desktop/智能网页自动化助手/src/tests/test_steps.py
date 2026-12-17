import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.steps import Flow, Step
from automation.recorder import events_to_steps


class StepTests(unittest.TestCase):
    def test_step_roundtrip(self):
        step = Step(action="input", name="搜索框", locators=["#kw", "text:搜索"],
                    value="测试", delay_ms=500, retries=3)
        restored = Step.from_dict(step.to_dict())
        self.assertEqual(restored.value, "测试")
        self.assertEqual(restored.locators, ["#kw", "text:搜索"])
        self.assertEqual(restored.retries, 3)

    def test_flow_save_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "flow.json"
            flow = Flow(name="测试流程", steps=[Step(action="click", name="按钮", locators=["#btn"])])
            flow.save(path)
            loaded = Flow.load(path)
            self.assertEqual(loaded.name, "测试流程")
            self.assertEqual(loaded.steps[0].primary, "#btn")


class RecorderTests(unittest.TestCase):
    def test_events_to_steps(self):
        events = [
            {"type": "click", "time": 1000, "detail": {"text": "下载"},
             "locators": ["#download", "text:下载"], "extra": {}},
            {"type": "input", "time": 1500, "detail": {"value": "abc", "placeholder": "关键词"},
             "locators": ["[placeholder=\"关键词\"]"], "extra": {"value": "abc"}},
            {"type": "key", "time": 1700, "detail": {}, "locators": [], "extra": {"key": "Enter"}},
        ]
        steps = events_to_steps(events)
        self.assertEqual([s.action for s in steps], ["download_click", "input", "key"])
        self.assertEqual(steps[0].name, "下载")
        self.assertEqual(steps[1].value, "abc")
        self.assertEqual(steps[2].value, "Enter")

    def test_events_to_steps_upload_select(self):
        events = [
            {"type": "input", "time": 1000,
             "detail": {"type": "file", "tag": "input", "placeholder": "附件"},
             "locators": ["#file"], "extra": {"files": ["a.pdf"]}},
            {"type": "input", "time": 1500,
             "detail": {"type": "select-one", "tag": "select", "text": "省份"},
             "locators": ["#province"], "extra": {"value": "广东"}},
        ]
        steps = events_to_steps(events)
        self.assertEqual([s.action for s in steps], ["upload", "select"])
        self.assertEqual(steps[0].value, "a.pdf")
        self.assertEqual(steps[1].value, "广东")


if __name__ == "__main__":
    unittest.main()
