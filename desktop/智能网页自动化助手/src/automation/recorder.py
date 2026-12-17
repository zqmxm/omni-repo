from __future__ import annotations

from .steps import Step

_DOWNLOAD_WORDS = ("下载", "download", "导出", "export")
_FILE_EXT = (
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".rar", ".7z", ".csv", ".txt", ".png", ".jpg", ".jpeg",
    ".mp4", ".mp3", ".exe", ".apk",
)


def _name(detail: dict) -> str:
    for key in ("text", "placeholder", "aria", "id", "name", "tag"):
        value = str(detail.get(key) or "").strip()
        if value:
            return value[:40]
    return "元素"


def _looks_like_download(detail: dict) -> bool:
    if str(detail.get("download") or "").strip():
        return True
    href = str(detail.get("href") or "").lower().split("?")[0]
    if href.endswith(_FILE_EXT):
        return True
    text = str(detail.get("text") or "").lower()
    return any(word in text for word in _DOWNLOAD_WORDS)


def events_to_steps(events: list[dict]) -> list[Step]:
    """把浏览器录制事件转换成可编辑、可循环的网页操作步骤。"""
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
        tag = str(detail.get("type") or detail.get("tag") or "").lower()

        if kind == "click":
            action = "download_click" if _looks_like_download(detail) else "click"
            steps.append(Step(
                action=action, name=_name(detail), locators=locators,
                value="", delay_ms=gap,
                timeout_ms=60000 if action == "download_click" else 10000,
                retries=2, enabled=True,
            ))
        elif kind == "input":
            files = [str(x) for x in (extra.get("files") or detail.get("files") or []) if str(x).strip()]
            if tag == "file" or files:
                step = Step(
                    action="upload", name=_name(detail) or "选择文件",
                    locators=locators, value=files[0] if files else "请填写文件路径",
                    delay_ms=gap, timeout_ms=10000, retries=1, enabled=True,
                )
            elif tag == "select" or detail.get("tag") == "select":
                step = Step(
                    action="select", name=_name(detail), locators=locators,
                    value=str(extra.get("value") or detail.get("value") or ""),
                    delay_ms=gap, timeout_ms=10000, retries=2, enabled=True,
                )
            else:
                value = str(extra.get("value") or detail.get("value") or "")
                step = Step(
                    action="input", name=_name(detail), locators=locators,
                    value=value, delay_ms=gap, timeout_ms=10000, retries=2, enabled=True,
                )
            if steps and steps[-1].action == step.action and steps[-1].locators == locators:
                steps[-1] = step
            else:
                steps.append(step)
        elif kind == "key" and str(extra.get("key") or "") == "Enter":
            steps.append(Step(
                action="key", name="回车", locators=locators,
                value="Enter", delay_ms=gap, timeout_ms=10000, retries=1, enabled=True,
            ))
    return steps
