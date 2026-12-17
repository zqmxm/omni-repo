from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

import requests

from config import writable_root


class EventLogger:
    def __init__(self, config: dict):
        self.config = config
        self.log_dir = writable_root() / "logs"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.webhook = str(config.get("webhook_url") or "").strip()
        self.queue: list[dict] = []
        self.lock = threading.Lock()

    def log(self, level: str, event: str, **data) -> None:
        record = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "level": level.upper(),
            "event": event,
            "data": data,
        }
        line = json.dumps(record, ensure_ascii=False)
        target = self.log_dir / f"run_{datetime.now():%Y%m%d}.jsonl"
        with self.lock:
            with target.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            self.queue.append(record)
        if self.webhook and level.upper() in {"ERROR", "WARN", "INFO"}:
            self.flush()

    def flush(self) -> int:
        if not self.webhook:
            return 0
        with self.lock:
            batch, self.queue = self.queue, []
        if not batch:
            return 0
        try:
            resp = requests.post(self.webhook, json={"logs": batch}, timeout=3)
            return 1 if resp.ok else 0
        except Exception:
            with self.lock:
                self.queue = batch + self.queue
            return 0
