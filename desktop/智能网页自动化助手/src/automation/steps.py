from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

ACTIONS = (
    "navigate", "click", "input", "select", "upload", "wait",
    "wait_download", "scroll", "key", "download_click",
    "refresh", "screenshot",
)


@dataclass
class Step:
    action: str = "click"
    name: str = ""
    locators: list[str] = field(default_factory=list)
    value: str = ""
    delay_ms: int = 0
    timeout_ms: int = 10000
    retries: int = 2
    enabled: bool = True

    @property
    def primary(self) -> str:
        return self.locators[0] if self.locators else ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Step":
        return cls(
            action=str(data.get("action", "click")),
            name=str(data.get("name", "")),
            locators=[str(x) for x in data.get("locators", []) if str(x).strip()],
            value=str(data.get("value", "")),
            delay_ms=int(data.get("delay_ms", 0) or 0),
            timeout_ms=int(data.get("timeout_ms", 10000) or 10000),
            retries=int(data.get("retries", 2) or 0),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class Flow:
    name: str = "未命名流程"
    version: int = 1
    steps: list[Step] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "version": self.version,
                "steps": [s.to_dict() for s in self.steps]}

    @classmethod
    def from_dict(cls, data: dict) -> "Flow":
        return cls(
            name=str(data.get("name", "未命名流程")),
            version=int(data.get("version", 1) or 1),
            steps=[Step.from_dict(x) for x in data.get("steps", [])],
        )

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
                          encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Flow":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
