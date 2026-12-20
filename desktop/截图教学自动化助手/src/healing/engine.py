"""自愈规则引擎：根据错误信息匹配规则，尝试自动修复。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..core.model import Step


@dataclass
class Rule:
    name: str
    match: str          # 错误信息中包含的关键字
    action: str         # 修复动作
    params: dict


DEFAULT_RULES = [
    Rule("刷新重试", "找不到页面元素", "refresh", {"wait": 1.0}),
    Rule("滚动后再找", "找不到页面元素", "scroll", {"dy": 400}),
    Rule("等待后重试", "超时", "wait", {"seconds": 2.0}),
    Rule("关闭弹窗", "被遮挡|遮挡|拦截", "press_key", {"key": "Escape"}),
]


class HealingEngine:
    def __init__(self, rules_path: str | Path | None = None, enabled: bool = True):
        self.enabled = enabled
        self.rules = self._load(rules_path) if rules_path and Path(rules_path).exists() else DEFAULT_RULES
        self._used: set[str] = set()

    def _load(self, path: str | Path) -> list[Rule]:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        rules = []
        for item in data.get("rules", []):
            rules.append(Rule(
                name=item.get("name", ""),
                match=item.get("match", ""),
                action=item.get("action", ""),
                params=item.get("params", {}),
            ))
        return rules or DEFAULT_RULES

    def reset(self) -> None:
        self._used.clear()

    def try_heal(self, step: Step, error: str, cdp) -> bool:
        """尝试自愈。返回是否执行了修复动作。"""
        if not self.enabled:
            return False
        for rule in self.rules:
            if rule.name in self._used:
                continue
            if not rule.match or rule.match not in error:
                continue
            try:
                if self._apply(rule, cdp):
                    self._used.add(rule.name)
                    return True
            except Exception:
                pass
        return False

    def _apply(self, rule: Rule, cdp) -> bool:
        action = rule.action
        p = rule.params
        if action == "refresh":
            cdp.reload()
            cdp.wait_ready()
            return True
        if action == "scroll":
            cdp.evaluate(f"window.scrollBy(0,{int(p.get('dy', 400))}); true")
            return True
        if action == "wait":
            import time
            time.sleep(float(p.get("seconds", 2.0)))
            return True
        if action == "press_key":
            cdp.press_key(p.get("key", "Escape"))
            return True
        return False
