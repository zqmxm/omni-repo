from __future__ import annotations

import json
import sys
from pathlib import Path

APP_NAME = "智能网页自动化助手"
APP_VERSION = "1.0.1"


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def writable_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return project_root()


def resource_root() -> Path:
    frozen = getattr(sys, "frozen", False)
    if frozen and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return project_root()


def ensure_dirs() -> None:
    root = writable_root()
    for name in ("config", "logs", "flows", "backups", "patches", "rules"):
        (root / name).mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    ensure_dirs()
    default = json.loads((resource_root() / "config/default.json").read_text(encoding="utf-8"))
    user_file = writable_root() / "config/user.json"
    if user_file.is_file():
        try:
            default.update(json.loads(user_file.read_text(encoding="utf-8")))
        except Exception:
            pass
    if not default.get("download_dir"):
        default["download_dir"] = str(Path.home() / "Downloads" / APP_NAME)
    Path(default["download_dir"]).mkdir(parents=True, exist_ok=True)
    return default


def save_config(config: dict) -> None:
    ensure_dirs()
    target = writable_root() / "config/user.json"
    target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def rules_path() -> Path:
    user = writable_root() / "rules/errors.json"
    return user if user.is_file() else resource_root() / "rules/errors.json"


def flows_dir() -> Path:
    return writable_root() / "flows"
