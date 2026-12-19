import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.runner import FlowRunner
from automation.steps import Flow, Step
from healing.engine import HealingEngine
from healing.rules import Rule


class FakeCDP:
    def __init__(self):
        self.actions = []
        self.fail_click = False
        self.download_dir = ""

    def click(self, locator):
        if self.fail_click or locator == "#old":
            raise RuntimeError("未找到元素: " + locator)
        if locator == "#dl" and self.download_dir:
            (Path(self.download_dir) / "report.pdf").write_bytes(b"pdf-bytes")
        self.actions.append(("click", locator))

    def input_text(self, locator, value):
        self.actions.append(("input", locator, value))

    def select_option(self, locator, value):
        self.actions.append(("select", locator, value))

    def set_file_input_files(self, locator, files):
        if isinstance(files, str):
            files = [files]
        self.actions.append(("upload", locator, list(files)))

    def find(self, locator):
        return locator == "#new"

    def scroll(self, locator):
        self.actions.append(("scroll", locator))

    def navigate(self, url):
        self.actions.append(("navigate", url))

    def press_key(self, key, locator=""):
        self.actions.append(("key", key, locator))

    def set_download_behavior(self, directory):
        self.download_dir = str(directory)
        self.actions.append(("download_behavior", str(directory)))

    def call(self, method, params=None):
        self.actions.append(("call", method))


class RunnerTests(unittest.TestCase):
    def test_run_steps_and_loop(self):
        cdp = FakeCDP()
        flow = Flow(steps=[
            Step(action="click", name="按钮", locators=["#btn"], delay_ms=0, retries=0),
            Step(action="input", name="搜索框", locators=["#kw"], value="abc", delay_ms=0, retries=0),
        ])
        stats = FlowRunner(cdp).run(flow, loop_count=2)
        self.assertEqual(stats["success"], 4)
        self.assertEqual(stats["failed"], 0)
        self.assertEqual(len(cdp.actions), 4)

    def test_run_heals_fallback(self):
        cdp = FakeCDP()
        step = Step(action="click", name="按钮", locators=["#old", "#new"], delay_ms=0, retries=0)
        flow = Flow(steps=[step])
        engine = HealingEngine([Rule("r", ["未找到元素"], ["fallback_locator"])],
                               unattended=True)
        stats = FlowRunner(cdp, healing=engine).run(flow, loop_count=1)
        self.assertEqual(stats["failed"], 0)
        self.assertEqual(step.primary, "#new")

    def test_upload_and_select_actions(self):
        cdp = FakeCDP()
        flow = Flow(steps=[
            Step(action="select", name="省份", locators=["#province"], value="广东", retries=0),
            Step(action="upload", name="附件", locators=["#file"],
                 value=r"C:\tmp\report.pdf", retries=0),
        ])
        stats = FlowRunner(cdp).run(flow)
        self.assertEqual(stats["failed"], 0)
        self.assertIn(("select", "#province", "广东"), cdp.actions)
        self.assertIn(("upload", "#file", [r"C:\tmp\report.pdf"]), cdp.actions)

    def test_download_click_waits_for_complete_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdp = FakeCDP()
            step = Step(action="download_click", name="下载", locators=["#dl"],
                        timeout_ms=5000, retries=0)
            runner = FlowRunner(cdp, download_dir=tmp)
            stats = runner.run(Flow(steps=[step]))
            self.assertEqual(stats["failed"], 0)
            self.assertEqual(Path(runner.last_download).name, "report.pdf")
            self.assertTrue(any(a[0] == "download_behavior" for a in cdp.actions))
            self.assertIn(("click", "#dl"), cdp.actions)

    def test_failure_reports_step_and_error(self):
        cdp = FakeCDP()
        step = Step(action="click", name="下载按钮", locators=["#old"], retries=0)
        stats = FlowRunner(cdp).run(Flow(steps=[step]))
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["last_failed_index"], 1)
        self.assertEqual(stats["last_failed_step"], "下载按钮")
        self.assertEqual(stats["last_failed_action"], "click")
        self.assertIn("未找到元素", stats["last_error"])

    def test_key_focuses_locator(self):
        cdp = FakeCDP()
        flow = Flow(steps=[Step(action="key", name="回车", locators=["#kw"],
                                value="Enter", retries=0)])
        stats = FlowRunner(cdp).run(flow)
        self.assertEqual(stats["failed"], 0)
        self.assertIn(("key", "Enter", "#kw"), cdp.actions)


if __name__ == "__main__":
    unittest.main()
