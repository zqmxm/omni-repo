from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Rule:
    id: str
    match: list[str]
    actions: list[str]
    description: str = ""


def load_rules(path: str | Path) -> list[Rule]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Rule(
            id=str(item.get("id", f"rule_{i}")),
            match=[str(x) for x in item.get("match", [])],
            actions=[str(x) for x in item.get("actions", [])],
            description=str(item.get("description", "")),
        )
        for i, item in enumerate(data.get("rules", []), 1)
    ]


def find_rule(rules: list[Rule], error: str) -> Rule | None:
    text = str(error or "").lower()
    for rule in rules:
        for pattern in rule.match:
            if pattern.lower() in text:
                return rule
    return None
