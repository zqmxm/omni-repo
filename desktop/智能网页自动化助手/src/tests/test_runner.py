import sys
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

    def click(self, locator):
        if self.fail_click or locator == "#old":
            raise RuntimeError("未找到元素: " + locator)
        self.actions.append(("click", locator))

    def input_text(self, locator, value):
        self.actions.append(("input", locator, value))

    def find(self, locator):
        return locator == "#new"

    def scroll(self, locator):
        self.actions.append(("scroll", locator))

    def navigate(self, url):
        self.actions.append(("navigate", url))

    def call(self, method, params=None):
        self.actions.append(("call", method))


class RetrielessHealing(HealingEngine):
    pass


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


if __name__ == "__main__":
    unittest.main()
