"""核心逻辑单元测试（unittest，不依赖浏览器与 OCR）。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.model import Flow, Step, Locator, default_flow
from core.locator import (
    build_find_js, build_click_js, build_input_js, info_to_locator, build_element_info_js,
)


class TestModel(unittest.TestCase):
    def test_default_flow_has_steps(self):
        f = default_flow()
        self.assertGreaterEqual(len(f.steps), 3)
        self.assertTrue(f.name)

    def test_step_roundtrip(self):
        s = Step(type="click", name="下载", locator=Locator(css="#dl", text="下载", x=0.5, y=0.3))
        s2 = Step.from_dict(s.to_dict())
        self.assertEqual(s2.type, "click")
        self.assertEqual(s2.name, "下载")
        self.assertEqual(s2.locator.css, "#dl")
        self.assertEqual(s2.locator.text, "下载")
        self.assertEqual(s2.locator.x, 0.5)

    def test_flow_roundtrip(self):
        f = Flow(name="测试流程")
        f.add_step(Step(type="navigate", url="https://example.com"))
        f.add_step(Step(type="click", locator=Locator(text="下载")))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "flow.json"
            f.save(p)
            f2 = Flow.load(p)
        self.assertEqual(f2.name, "测试流程")
        self.assertEqual(len(f2.steps), 2)
        self.assertEqual(f2.steps[1].locator.text, "下载")

    def test_move_step(self):
        f = Flow()
        f.steps = [Step(name="A"), Step(name="B"), Step(name="C")]
        self.assertTrue(f.move_step(f.steps[0].id, 1))
        self.assertEqual([s.name for s in f.steps], ["B", "A", "C"])
        self.assertFalse(f.move_step(f.steps[0].id, -1))

    def test_remove_step(self):
        f = Flow()
        a, b = Step(name="A"), Step(name="B")
        f.steps = [a, b]
        f.remove_step(a.id)
        self.assertEqual([s.name for s in f.steps], ["B"])

    def test_display_name(self):
        s = Step(type="input", value="你好")
        self.assertIn("你好", s.display_name())


class TestLocator(unittest.TestCase):
    def test_info_to_locator(self):
        info = {"ok": True, "css": "#btn", "xpath": "//*[@id='btn']", "text": "下载", "tag": "button", "placeholder": ""}
        loc = info_to_locator(info, ocr_text="下载", rel_x=0.4, rel_y=0.6)
        self.assertEqual(loc.css, "#btn")
        self.assertEqual(loc.text, "下载")
        self.assertEqual(loc.ocr_text, "下载")
        self.assertEqual(loc.x, 0.4)

    def test_find_js_contains_css_and_text(self):
        js = build_find_js(Locator(css="#dl", text="下载"))
        self.assertIn("#dl", js)
        self.assertIn("下载", js)
        self.assertIn("querySelector", js)

    def test_click_js(self):
        js = build_click_js(Locator(css="#a"))
        self.assertIn(".click()", js)
        self.assertIn("scrollIntoView", js)

    def test_input_js(self):
        js = build_input_js(Locator(css="#i"), "测试文字")
        self.assertIn("测试文字", js)
        self.assertIn("dispatchEvent", js)

    def test_element_info_js(self):
        js = build_element_info_js(100, 200)
        self.assertIn("elementFromPoint", js)
        self.assertIn("cssPath", js)
        self.assertIn("xpath", js)

    def test_empty_locator_find_js(self):
        js = build_find_js(Locator())
        self.assertIn("return null", js)


if __name__ == "__main__":
    unittest.main()
