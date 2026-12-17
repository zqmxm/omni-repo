import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.steps import Step
from healing.engine import HealingEngine
from healing.rules import Rule, find_rule


class FakeCDP:
    def __init__(self, found=()):
        self.found = set(found)

    def find(self, locator):
        return locator in self.found

    def scroll(self, locator):
        return None


class HealingTests(unittest.TestCase):
    def test_find_rule(self):
        rules = [Rule("not_found", ["未找到元素"], ["fallback_locator"])]
        self.assertEqual(find_rule(rules, "执行失败：未找到元素 #btn").id, "not_found")
        self.assertIsNone(find_rule(rules, "网络超时"))

    def test_fallback_promotes_locator(self):
        step = Step(action="click", locators=["#old", "#new"], retries=0)
        engine = HealingEngine([Rule("r", ["未找到元素"], ["fallback_locator"])],
                               unattended=True)
        result = engine.heal(step, "未找到元素", FakeCDP({"#new"}))
        self.assertTrue(result.healed)
        self.assertEqual(result.step.primary, "#new")

    def test_non_unattended_does_not_modify_original(self):
        step = Step(action="click", locators=["#old", "#new"], retries=0)
        engine = HealingEngine([], unattended=False)
        result = engine.heal(step, "未找到元素", FakeCDP({"#new"}))
        self.assertFalse(result.healed)
        self.assertEqual(step.primary, "#old")
        self.assertEqual(result.step.primary, "#old")
        self.assertIn("未自动应用", result.message)


if __name__ == "__main__":
    unittest.main()
