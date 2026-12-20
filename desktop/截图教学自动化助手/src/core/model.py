"""步骤与流程的数据模型。

一个流程（Flow）由多个步骤（Step）组成，顺序执行。
每个步骤通过 type 区分动作，locator 保存教学时识别到的定位信息。
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


# 支持的步骤类型及中文说明
STEP_TYPES = {
    "open_browser": "打开浏览器",
    "navigate": "输入网址进入",
    "click": "点击网页位置",
    "input": "输入文字",
    "upload": "上传文件",
    "download_click": "点击下载",
    "wait_download": "等待下载完成",
    "wait": "等待",
    "scroll": "滚动页面",
    "key": "按键",
    "screenshot": "截图保存",
}

# 需要定位器的步骤
LOCATOR_STEPS = {"click", "input", "upload", "download_click", "scroll", "key"}


@dataclass
class Locator:
    """教学时从截图框选位置解析出的定位信息。

    执行优先级：css > xpath > text > 坐标。
    """
    css: str = ""
    xpath: str = ""
    text: str = ""           # OCR 识别的文字 / 元素文本
    tag: str = ""
    placeholder: str = ""
    ocr_text: str = ""       # 单独保存 OCR 识别结果，便于核对
    x: float = -1.0          # 相对坐标 0~1（截图中的比例位置）
    y: float = -1.0
    offset_x: int = 0        # 框选中心相对元素的偏移
    offset_y: int = 0

    def describe(self) -> str:
        parts = []
        if self.text:
            parts.append(f"文字「{self.text}」")
        if self.placeholder:
            parts.append(f"占位符「{self.placeholder}」")
        if self.css:
            parts.append(f"CSS {self.css[:30]}")
        if self.xpath:
            parts.append(f"XPath {self.xpath[:30]}")
        if self.x >= 0 and self.y >= 0:
            parts.append(f"坐标({self.x:.2f},{self.y:.2f})")
        return " / ".join(parts) or "未定位"

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict | None) -> "Locator":
        if not d:
            return Locator()
        return Locator(**{k: v for k, v in d.items() if k in Locator.__dataclass_fields__})


@dataclass
class Step:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    type: str = "click"
    name: str = ""
    enabled: bool = True
    # 各动作参数
    url: str = ""                    # navigate / open_browser
    value: str = ""                  # input 的文字 / key 的按键
    files: list[str] = field(default_factory=list)   # upload 的文件路径
    locator: Locator = field(default_factory=Locator)
    delay: float = 0.5               # 步骤后延时（秒）
    timeout: float = 15.0            # 等待类步骤超时
    screenshot_path: str = ""        # 教学时截取的页面图（相对流程目录）
    note: str = ""                   # 备注
    retry: int = 2                   # 失败重试次数
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))

    def display_name(self) -> str:
        base = self.name or STEP_TYPES.get(self.type, self.type)
        detail = ""
        if self.type in ("navigate", "open_browser") and self.url:
            detail = self.url[:40]
        elif self.type == "input" and self.value:
            detail = f"输入「{self.value[:20]}」"
        elif self.type == "upload" and self.files:
            detail = f"{len(self.files)} 个文件"
        elif self.type in LOCATOR_STEPS:
            detail = self.locator.describe()
        elif self.type in ("wait", "wait_download"):
            detail = f"{self.timeout}秒"
        return f"{base}" + (f" — {detail}" if detail else "")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["locator"] = self.locator.to_dict()
        return d

    @staticmethod
    def from_dict(d: dict) -> "Step":
        loc = Locator.from_dict(d.get("locator"))
        known = set(Step.__dataclass_fields__)
        kwargs = {k: v for k, v in d.items() if k in known and k != "locator"}
        kwargs["locator"] = loc
        return Step(**kwargs)


@dataclass
class Flow:
    name: str = "未命名流程"
    version: str = "1.0"
    steps: list[Step] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))
    updated_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))
    download_dir: str = ""           # 下载保存目录
    start_url: str = ""              # 起始网址

    def add_step(self, step: Step) -> None:
        self.steps.append(step)
        self.touch()

    def remove_step(self, step_id: str) -> None:
        self.steps = [s for s in self.steps if s.id != step_id]
        self.touch()

    def move_step(self, step_id: str, direction: int) -> bool:
        for i, s in enumerate(self.steps):
            if s.id == step_id:
                j = i + direction
                if 0 <= j < len(self.steps):
                    self.steps[i], self.steps[j] = self.steps[j], self.steps[i]
                    self.touch()
                    return True
                return False
        return False

    def touch(self) -> None:
        self.updated_at = time.strftime("%Y-%m-%d %H:%M:%S")

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "download_dir": self.download_dir,
            "start_url": self.start_url,
            "steps": [s.to_dict() for s in self.steps],
        }

    @staticmethod
    def from_dict(d: dict) -> "Flow":
        return Flow(
            name=d.get("name", "未命名流程"),
            version=d.get("version", "1.0"),
            created_at=d.get("created_at", ""),
            updated_at=d.get("updated_at", ""),
            download_dir=d.get("download_dir", ""),
            start_url=d.get("start_url", ""),
            steps=[Step.from_dict(s) for s in d.get("steps", [])],
        )

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def load(path: str | Path) -> "Flow":
        return Flow.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def default_flow() -> Flow:
    """给出一个演示流程，方便用户一看就懂。"""
    flow = Flow(name="我的第一个流程")
    flow.steps = [
        Step(type="open_browser", name="打开浏览器", url=""),
        Step(type="navigate", name="输入网址进入", url="https://www.example.com"),
        Step(type="click", name="点击页面上的按钮", note="用截图框选教学"),
    ]
    return flow
