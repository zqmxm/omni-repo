from __future__ import annotations

import json
import platform
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from config import APP_NAME, APP_VERSION, resource_root, writable_root

SENSITIVE_KEYS = {
    "webhook_url", "custom_patch_url", "token", "password",
    "secret", "api_key", "apikey", "authorization",
}
_USERINFO_RE = re.compile(r"(https?://)[^/@\s]+@")
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:token|key|secret|password|sig|signature)=)[^&#\s]+", re.I)


def redact_url(text: str) -> str:
    text = _USERINFO_RE.sub(r"\1***@", text)
    return _QUERY_SECRET_RE.sub(r"\1***", text)


def redact(value):
    """递归脱敏，导出的诊断包里不能出现口令/密钥。"""
    if isinstance(value, dict):
        return {
            key: ("***" if str(key).lower() in SENSITIVE_KEYS else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_url(value)
    return value


def _read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _format_record(record: dict) -> str:
    data = json.dumps(record.get("data", {}), ensure_ascii=False)
    return f"[{record.get('time', '')}] {str(record.get('level', '')).upper():5} {record.get('event', '')}: {data}"


def _readable_logs(log_files: list[Path]) -> tuple[str, str]:
    """生成两份人类可读日志：运行日志（全部）与错误日志（仅错误/警告）。"""
    run_lines: list[str] = []
    error_lines: list[str] = []
    for path in log_files:
        for line in _read_lines(path):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                run_lines.append(line)
                continue
            formatted = _format_record(record)
            run_lines.append(formatted)
            if str(record.get("level") or "").upper() in {"ERROR", "WARN"}:
                error_lines.append(formatted)
    header = (
        f"{APP_NAME} 运行日志\n"
        f"导出时间: {datetime.now().isoformat(timespec='seconds')}\n"
        f"版本: {APP_VERSION}\n"
        + "=" * 60 + "\n"
    )
    run_text = header + "\n".join(run_lines) + "\n"
    error_text = (
        f"{APP_NAME} 错误日志（仅 ERROR / WARN）\n"
        f"导出时间: {datetime.now().isoformat(timespec='seconds')}\n"
        f"版本: {APP_VERSION}\n"
        + "=" * 60 + "\n"
        + ("\n".join(error_lines) + "\n" if error_lines else "（无错误和警告）\n")
    )
    return run_text, error_text


def _log_summary(log_files: list[Path]) -> tuple[str, int, int, int]:
    errors: list[str] = []
    warns: list[str] = []
    total = 0
    for path in log_files:
        for line in _read_lines(path):
            if not line.strip():
                continue
            total += 1
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            level = str(record.get("level") or "").upper()
            if level not in {"ERROR", "WARN"}:
                continue
            text = (f"[{record.get('time', '')}] {level} {record.get('event', '')}: "
                    f"{json.dumps(record.get('data', {}), ensure_ascii=False)}")
            (errors if level == "ERROR" else warns).append(text)
    lines = [
        f"{APP_NAME} 诊断摘要",
        f"导出时间: {datetime.now().isoformat(timespec='seconds')}",
        f"软件版本: {APP_VERSION}",
        f"日志记录数: {total}",
        f"错误数: {len(errors)}，警告数: {len(warns)}",
        "",
        "最近错误（最多 30 条）:",
    ]
    lines += errors[-30:] or ["（无）"]
    lines += ["", "最近警告（最多 20 条）:"]
    lines += warns[-20:] or ["（无）"]
    lines += [
        "",
        "把整个 zip 发给开发者即可；日志里的 Webhook / 密钥已脱敏。",
    ]
    return "\n".join(lines), len(errors), len(warns), total


def export_diagnostics(config: dict | None = None, flow=None,
                       root: str | Path | None = None,
                       dest: str | Path | None = None) -> Path:
    """导出可一键发送给开发者的详细诊断包（zip）。"""
    config = config or {}
    root = Path(root) if root else writable_root()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if dest is None:
        target = root / f"{APP_NAME}_诊断日志_{stamp}.zip"
    else:
        target = Path(dest)
        if target.is_dir() or not str(target).lower().endswith(".zip"):
            target = target / f"{APP_NAME}_诊断日志_{stamp}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)

    log_dir = root / "logs"
    log_files = sorted(log_dir.glob("run_*.jsonl")) if log_dir.exists() else []
    summary, error_count, warn_count, log_total = _log_summary(log_files)
    run_log_text, error_log_text = _readable_logs(log_files)

    manifest = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "executable": sys.executable,
        "frozen": bool(getattr(sys, "frozen", False)),
        "browser_path": str(config.get("browser_path") or ""),
        "debug_port": config.get("debug_port", 9222),
        "headless": bool(config.get("headless", False)),
        "download_dir": str(config.get("download_dir") or ""),
        "loop_count": config.get("loop_count", 1),
        "loop_start": config.get("loop_start", 0),
        "auto_heal": bool(config.get("auto_heal", True)),
        "unattended": bool(config.get("unattended", True)),
        "auto_update": bool(config.get("auto_update", True)),
        "log_total": log_total,
        "error_count": error_count,
        "warn_count": warn_count,
        "flow_steps": len(getattr(flow, "steps", []) or []),
        "note": "Webhook、自定义补丁地址、token/password 等敏感字段已脱敏。",
    }

    user_config = root / "config" / "user.json"
    if user_config.is_file():
        try:
            config_data = redact(json.loads(user_config.read_text(encoding="utf-8")))
        except Exception:
            config_data = redact(config)
    else:
        config_data = redact(config)

    rules_file = root / "rules" / "errors.json"
    if not rules_file.is_file():
        rules_file = resource_root() / "rules" / "errors.json"
    rules_data = ""
    if rules_file.is_file():
        rules_data = rules_file.read_text(encoding="utf-8")

    if flow is not None:
        flow_data = json.dumps(flow.to_dict(), ensure_ascii=False, indent=2)
    else:
        flow_file = root / "flows" / "最近教学.json"
        flow_data = (flow_file.read_text(encoding="utf-8")
                     if flow_file.is_file() else "{}")

    entries: dict[str, bytes] = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        "运行日志.txt": run_log_text.encode("utf-8"),
        "错误日志.txt": error_log_text.encode("utf-8"),
        "诊断摘要.txt": summary.encode("utf-8"),
        "config/user.json": json.dumps(config_data, ensure_ascii=False, indent=2).encode("utf-8"),
        "rules/errors.json": rules_data.encode("utf-8") if rules_data else b"{}",
        "flows/current_flow.json": flow_data.encode("utf-8"),
        "发送说明.txt": (
            "把这个 zip 原样发给开发者，就能直接定位问题。\n"
            "里面包含：\n"
            "  - 运行日志.txt：全部操作记录（人类可读）\n"
            "  - 错误日志.txt：只含失败和警告，方便快速定位\n"
            "  - 诊断摘要.txt：错误/警告统计汇总\n"
            "  - logs/*.jsonl：原始日志，供工具解析\n"
            "  - 当前流程、当前规则、脱敏后的配置、版本和系统信息\n"
            "如果要保护隐私，可以删掉 flows/current_flow.json 后发送。\n"
        ).encode("utf-8"),
    }
    for path in log_files:
        entries[f"logs/{path.name}"] = path.read_bytes()

    shots = sorted((log_dir / "screenshots").glob("*.png")) if (log_dir / "screenshots").is_dir() else []
    for path in shots[-5:]:
        entries[f"logs/screenshots/{path.name}"] = path.read_bytes()

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return target
