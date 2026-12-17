from __future__ import annotations

import time
from dataclasses import dataclass

from automation.steps import Step
from .rules import Rule, find_rule


@dataclass
class HealingResult:
    healed: bool
    step: Step
    actions: list[str]
    message: str


class HealingEngine:
    def __init__(self, rules: list[Rule], logger=None, unattended: bool = True):
        self.rules = rules
        self.logger = logger
        self.unattended = unattended

    def heal(self, step: Step, error: str, cdp=None) -> HealingResult:
        rule = find_rule(self.rules, error)
        actions = list(rule.actions) if rule else ["wait:500", "scroll:center", "fallback_locator"]
        applied: list[str] = []
        fallback = None

        for action in actions:
            if action.startswith("wait:"):
                try:
                    time.sleep(min(5000, max(0, int(action.split(":", 1)[1]))) / 1000.0)
                    applied.append(action)
                except ValueError:
                    continue
            elif action == "scroll:center" and cdp and step.primary:
                try:
                    cdp.scroll(step.primary)
                    applied.append(action)
                except Exception:
                    pass
            elif action == "fallback_locator" and cdp:
                fallback = self._try_fallback(step, cdp)
                if fallback:
                    applied.append(f"fallback_locator:{fallback}")
                    break
            elif action == "retry":
                applied.append(action)

        if fallback:
            new_step = Step.from_dict(step.to_dict())
            new_step.locators = [fallback] + [x for x in new_step.locators if x != fallback]
            if self.unattended:
                step.locators = new_step.locators
                message = f"自愈成功：备用定位器 {fallback} 已找到元素"
                self._log("INFO", "heal_success", step=step.name,
                          locator=fallback, rule=rule.id if rule else "")
                return HealingResult(True, new_step, applied, message)
            message = f"发现可用备用定位器 {fallback}，但未开启无人值守，未自动应用"
            self._log("WARN", "heal_suggestion", step=step.name,
                      locator=fallback, rule=rule.id if rule else "")
            return HealingResult(False, step, applied, message)

        message = f"未能自动修复：{error}"
        self._log("WARN", "heal_failed", step=step.name, error=error, rule=rule.id if rule else "")
        return HealingResult(False, step, applied, message)

    def _try_fallback(self, step: Step, cdp) -> str | None:
        for locator in step.locators[1:]:
            try:
                if cdp.find(locator):
                    return locator
            except Exception:
                continue
        return None

    def _log(self, level: str, event: str, **data) -> None:
        if self.logger:
            self.logger.log(level, event, **data)
