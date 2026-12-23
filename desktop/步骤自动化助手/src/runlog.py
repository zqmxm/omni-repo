"""运行日志与排查包导出。

- 每次启动软件生成一份日志文件，放在 exe 同级 logs/ 目录（不依赖临时解压目录）。
- 记录环境信息、任务配置、每一步的动作明细、图片匹配得分、异常堆栈、运行结果。
- 可导出纯文本日志，或导出「排查包 zip」（日志 + 任务 JSON + 截图模板），
  直接发给助手即可对照截图和日志定位「为什么不执行 / 为什么点不准」。
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import sys
import time
import traceback
import zipfile
from pathlib import Path

APP_VERSION = "1.0.1"  # 与界面标题一致

LEVEL_TAG = {
    "OK": "[成功]",
    "ERROR": "[错误]",
    "WARN": "[警告]",
    "INFO": "[信息]",
    "DEBUG": "[明细]",
}


def app_base_dir() -> Path:
    """exe 同级目录（源码运行时为项目根目录）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def logs_dir() -> Path:
    d = app_base_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _screen_info() -> tuple[int, int, int]:
    """返回 (屏幕宽, 屏幕高, 系统缩放百分比)。"""
    w = h = 0
    try:
        import pyautogui
        w, h = pyautogui.size()
    except Exception:
        pass
    scale = 0
    try:
        scale = int(ctypes.windll.shcore.GetScaleFactorForDevice(0))
    except Exception:
        try:
            scale = int(ctypes.windll.user32.GetDpiForSystem())
        except Exception:
            pass
    return int(w), int(h), scale


def environment_lines() -> list[str]:
    """生成环境信息行，用于日志头和排查包。"""
    w, h, scale = _screen_info()
    return [
        f"软件版本：步骤自动化助手 v{APP_VERSION}",
        f"记录时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"操作系统：{platform.platform()}",
        f"运行方式：{'打包 exe' if getattr(sys, 'frozen', False) else '源码运行'}",
        f"Python：{platform.python_version()}",
        f"屏幕分辨率：{w} x {h}",
        f"系统缩放：{scale}%（100% 表示无缩放，150% 表示 1.5 倍）",
        f"程序目录：{app_base_dir()}",
        f"日志文件：{{LOG_FILE}}",
    ]


def format_traceback(exc: BaseException | None = None) -> str:
    if exc is None:
        return traceback.format_exc().rstrip()
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).rstrip()


class RunLogger:
    def __init__(self, base_dir: Path | None = None):
        self.dir = Path(base_dir) / "logs" if base_dir else logs_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.session_file = self.dir / f"运行日志_{stamp}.txt"
        self._fp = self.session_file.open("a", encoding="utf-8")
        self._write_header()

    def _line(self, text: str) -> None:
        self._fp.write(text + "\n")
        self._fp.flush()

    def _write_header(self) -> None:
        self._line("=" * 72)
        self._line("步骤自动化助手 · 运行日志")
        self._line("=" * 72)
        for line in environment_lines():
            self._line(line.replace("{LOG_FILE}", str(self.session_file)))
        self._line("=" * 72)

    def write(self, level: str, msg: str, detail: str | None = None) -> None:
        """写一条日志；detail 会缩进附在下方（可放堆栈、匹配明细）。"""
        tag = LEVEL_TAG.get(level, "[信息]")
        self._line(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {tag} {msg}")
        if detail:
            for line in str(detail).rstrip().splitlines():
                self._line(f"    {line}")

    def start_run(self, task: dict, loops: int) -> None:
        self._line("")
        self._line("-" * 72)
        self._line(f"开始运行任务：{task.get('name', '未命名任务')}｜步骤数：{len(task.get('steps', []))}｜循环次数：{loops}")
        for i, s in enumerate(task.get("steps", []), start=1):
            self._line(f"  第 {i} 步配置：")
            for key, label in (
                ("url", "打开网址"),
                ("template", "点击位置图片"),
                ("click_rx", "点击点横向比例"),
                ("click_ry", "点击点纵向比例"),
                ("text", "输入文字"),
                ("clear_first", "输入前清空"),
                ("file_path", "上传文件"),
                ("key", "按键"),
                ("seconds", "等待秒数"),
                ("confidence", "置信度"),
                ("retries", "重试次数"),
                ("wait_after", "点击后等待"),
            ):
                val = s.get(key, "")
                if val not in ("", None, 0, 0.0, False):
                    self._line(f"    {label}：{val}")
        self._line("-" * 72)

    def finish_run(self, stats: dict) -> None:
        self._line("-" * 72)
        self.write(
            "OK" if stats.get("failed", 0) == 0 else "ERROR",
            f"运行结束：共 {stats.get('loops', 0)} 轮、{stats.get('steps', 0)} 步，"
            f"成功 {stats.get('ok', 0)} 步、失败 {stats.get('failed', 0)} 步、"
            f"跳过 {stats.get('skipped', 0)} 步",
        )
        self._line("-" * 72)

    def close(self) -> None:
        try:
            self._fp.close()
        except Exception:
            pass

    def log_files(self, limit: int = 10) -> list[Path]:
        """按时间倒序返回日志文件。"""
        files = sorted(self.dir.glob("运行日志_*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        return files[:limit]

    def export_txt(self, path: str | Path) -> Path:
        """导出当前会话日志为 txt。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        text = self.session_file.read_text(encoding="utf-8", errors="replace") if self.session_file.exists() else ""
        p.write_text(text, encoding="utf-8")
        return p

    def export_bundle(self, task: dict, task_dir: Path, zip_path: str | Path,
                      max_logs: int = 10) -> Path:
        """导出排查包 zip：日志 + 当前任务 JSON + 相关截图模板 + 环境信息。"""
        zip_path = Path(zip_path)
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        task_dir = Path(task_dir)

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("README_排查说明.txt", (
                "步骤自动化助手 · 问题排查包\n"
                "============================\n"
                "把整个 zip 文件发给助手，即可根据日志、任务配置和截图模板排查\n"
                "「为什么没执行 / 为什么点不到 / 为什么输入不对」等问题。\n\n"
                "包含内容：\n"
                "  logs/        最近若干次运行日志（含环境信息、每步明细、匹配得分、异常堆栈）\n"
                "  task.json    当前任务配置（可能包含您输入的文字或文件路径，发送前请确认）\n"
                "  templates/   任务用到的截图模板\n"
                "  environment.txt  当前电脑环境与分辨率信息\n"
            ))
            zf.writestr("environment.txt",
                        "\n".join(x.replace("{LOG_FILE}", str(self.session_file))
                                  for x in environment_lines()) + "\n")
            zf.writestr("task.json", json.dumps(task, ensure_ascii=False, indent=2))

            # 日志（当前会话 + 最近历史）
            files = self.log_files(max_logs)
            if self.session_file not in files:
                files = [self.session_file] + files
            for i, f in enumerate(files):
                if f.exists():
                    zf.write(f, f"logs/run_log_{i + 1:02d}_{f.stem}.txt")

            # 截图模板：任务里引用的 + templates 目录里的
            added = set()
            tpl_dir = task_dir / "templates"
            if tpl_dir.exists():
                for f in sorted(tpl_dir.rglob("*")):
                    if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp"):
                        arc = f"templates/{f.name}"
                        if arc not in added:
                            zf.write(f, arc)
                            added.add(arc)
            for s in task.get("steps", []):
                rel = s.get("template", "")
                if not rel:
                    continue
                p = Path(rel)
                if not p.is_absolute():
                    p = task_dir / p
                if p.is_file():
                    arc = f"templates/{p.name}"
                    if arc not in added:
                        zf.write(p, arc)
                        added.add(arc)
        return zip_path


def open_logs_dir() -> None:
    """在系统资源管理器中打开日志目录。"""
    d = logs_dir()
    try:
        os.startfile(str(d))
    except Exception:
        try:
            import subprocess
            subprocess.Popen(["explorer", str(d)])
        except Exception:
            pass
