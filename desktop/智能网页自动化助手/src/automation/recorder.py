from __future__ import annotations

from .steps import Step


def _name(detail: dict) -> str:
    for key in ("text", "placeholder", "aria", "id", "name", "tag"):
        value = str(detail.get(key) or "").strip()
        if value:
            return value[:40]
    return "元素"


def events_to_steps(events: list[dict]) -> list[Step]:
    """把浏览器录制事件转换成可编辑的流程步骤。"""
    steps: list[Step] = []
    previous_ms = None
    for event in events:
        detail = event.get("detail") or {}
        extra = event.get("extra") or {}
        locators = [str(x) for x in event.get("locators", []) if str(x).strip()]
        now = int(event.get("time") or 0)
        gap = max(0, min(3000, now - previous_ms)) if previous_ms else 0
        previous_ms = now or previous_ms
        kind = str(event.get("type") or "")

        if kind == "click":
            steps.append(Step(
                action="click", name=_name(detail), locators=locators,
                value="", delay_ms=gap, timeout_ms=10000, retries=2, enabled=True,
            ))
        elif kind == "input":
            value = str(extra.get("value") or detail.get("value") or "")
            step = Step(
                action="input", name=_name(detail), locators=locators,
                value=value, delay_ms=gap, timeout_ms=10000, retries=2, enabled=True,
            )
            if steps and steps[-1].action == "input" and steps[-1].locators == locators:
                steps[-1] = step
            else:
                steps.append(step)
        elif kind == "key" and str(extra.get("key") or "") == "Enter":
            steps.append(Step(
                action="key", name="回车", locators=locators,
                value="Enter", delay_ms=gap, timeout_ms=10000, retries=1, enabled=True,
            ))
    return steps
