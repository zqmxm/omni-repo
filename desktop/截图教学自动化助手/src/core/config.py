"""配置与路径。打包后所有可写数据放在用户目录，避免 Program Files 权限问题。"""
from __future__ import annotations

import json
from pathlib import Path

APP_NAME = "截图教学自动化助手"
APP_VERSION = "1.0.0"

# GitHub 自更新源（发布后填入）
UPDATE_REPO = "zqmxm/omni-repo"
UPDATE_ASSET_PREFIX = "jiaotu-jiaoxue-"


def app_root() -> Path:
    """程序所在目录（源码或 exe 目录）。"""
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


def writable_root() -> Path:
    """可写数据目录。"""
    p = Path.home() / ".截图教学自动化助手"
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_config() -> dict:
    return {
        "port": 9333,
        "browser_path": "",
        "download_dir": str(Path.home() / "Downloads"),
        "webhook_url": "",
        "auto_heal": True,
        "auto_update_check": True,
        "loop_count": 1,
    }


def load_config() -> dict:
    p = writable_root() / "config.json"
    cfg = default_config()
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    p = writable_root() / "config.json"
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
