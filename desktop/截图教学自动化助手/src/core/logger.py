"""日志：运行日志与错误日志分离，支持导出诊断包。"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from .config import writable_root


class EventLogger:
    def __init__(self, webhook: str = ""):
        self.log_dir = writable_root() / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.webhook = (webhook or "").strip()
        self.lock = threading.Lock()
        self.run_file = self.log_dir / "运行日志.txt"
        self.error_file = self.log_dir / "错误日志.txt"

    def log(self, level: str, event: str, **data) -> None:
        level = level.upper()
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        detail = " ".join(f"{k}={v}" for k, v in data.items()) if data else ""
        line = f"[{ts}] [{level}] {event}" + (f" | {detail}" if detail else "")
        with self.lock:
            with self.run_file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            if level in ("ERROR", "WARN"):
                with self.error_file.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")

    def clear(self) -> None:
        with self.lock:
            for f in (self.run_file, self.error_file):
                if f.exists():
                    f.write_text("", encoding="utf-8")

    def read(self, which: str = "run", limit: int = 500) -> str:
        f = self.run_file if which == "run" else self.error_file
        if not f.exists():
            return ""
        lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(lines[-limit:])

    def export_zip(self, target: str | Path, flow: dict | None = None,
                   rules: dict | None = None) -> Path:
        """导出诊断包 zip（含运行日志、错误日志、摘要、当前流程与规则）。"""
        import zipfile
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("运行日志.txt", self.read("run"))
            zf.writestr("错误日志.txt", self.read("error"))
            summary = (
                f"导出时间：{datetime.now():%Y-%m-%d %H:%M:%S}\n"
                f"软件：截图教学自动化助手\n"
                f"运行日志行数：{len(self.read('run').splitlines())}\n"
                f"错误日志行数：{len(self.read('error').splitlines())}\n"
            )
            zf.writestr("诊断摘要.txt", summary)
            if flow is not None:
                zf.writestr("当前流程.json", json.dumps(flow, ensure_ascii=False, indent=2))
            if rules is not None:
                zf.writestr("自愈规则.json", json.dumps(rules, ensure_ascii=False, indent=2))
        return target
