"""运行日志、完整事件时间线与排查包导出。

每次启动软件在 exe 同级 logs/ 生成：
  - 运行日志_时间.txt   详细文字日志（环境、配置、动作明细、匹配得分、异常堆栈）
  - 事件时间线.txt      按时间顺序的所有发生事项（界面操作 + 每一步动作 + 截图引用）
  - events.jsonl        结构化事件流（便于程序复盘）
  - 截图/*.jpg          原始粘贴截图、框选标注、运行前屏幕、点击落点、失败现场等

导出「日志/排查包」zip 时把以上全部打进去，发给助手即可完整还原：
用户上传了什么截图、框选了哪里、输入了什么文字、点了哪里、当时屏幕上是什么、
为什么没点中。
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
from ctypes import wintypes
from pathlib import Path

APP_VERSION = "1.2.47"  # 与界面标题一致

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


def desktop_dir() -> Path:
    """获取真实桌面目录（兼容 OneDrive 重定向与中文用户名）。"""
    try:
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        # CSIDL_DESKTOP = 0，返回当前用户实际桌面（含 OneDrive 重定向）
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0, None, 0, buf) == 0 and buf.value:
            p = Path(buf.value)
            if p.is_dir():
                return p
    except Exception:
        pass
    for cand in (
        os.environ.get("USERPROFILE"),
        str(Path.home()),
    ):
        if cand:
            p = Path(cand) / "Desktop"
            if p.is_dir():
                return p
    return app_base_dir()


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


def _unique_stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"


class RunLogger:
    def __init__(self, base_dir: Path | None = None):
        self.dir = Path(base_dir) / "logs" if base_dir else logs_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.shots_dir = self.dir / "截图"
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        stamp = _unique_stamp()
        self.session_file = self.dir / f"运行日志_{stamp}.txt"
        self.timeline_file = self.dir / "事件时间线.txt"
        self.events_file = self.dir / "events.jsonl"
        self.last_diagnosis: dict | None = None
        self._fp = self.session_file.open("a", encoding="utf-8")
        self._write_header()
        self.event("session_start", f"软件已启动，日志文件：{self.session_file.name}")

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
        """写一条详细日志；detail 会缩进附在下方（可放堆栈、匹配明细）。"""
        tag = LEVEL_TAG.get(level, "[信息]")
        self._line(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {tag} {msg}")
        if detail:
            for line in str(detail).rstrip().splitlines():
                self._line(f"    {line}")

    def event(self, kind: str, detail: str, extra: dict | None = None,
              screenshot: str | None = None) -> None:
        """记录一条结构化事件，同时进入时间线、events.jsonl 和详细日志。"""
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        rec = {"time": ts, "kind": kind, "detail": detail}
        if extra:
            rec["extra"] = extra
        if screenshot:
            rec["screenshot"] = screenshot
        with self.events_file.open("a", encoding="utf-8") as ef:
            ef.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        shot_note = f"  [截图: {screenshot}]" if screenshot else ""
        with self.timeline_file.open("a", encoding="utf-8") as tf:
            tf.write(f"{ts} [{kind}] {detail}{shot_note}\n")
        self._line(f"{ts} [事件] [{kind}] {detail}{shot_note}")
        if extra:
            self._line(f"    详情：{json.dumps(extra, ensure_ascii=False, default=str)}")

    # ---------- 截图证据 ----------
    def save_screen(self, tag: str, mark_xy: tuple[float, float] | None = None,
                    max_width: int = 1440,
                    mark_extra_xy: tuple[float, float] | None = None) -> str | None:
        """截取当前屏幕（可标注点击坐标），保存为证据图，返回相对路径 截图/xxx.jpg。"""
        try:
            import pyautogui
            from PIL import Image, ImageDraw
            img = pyautogui.screenshot().convert("RGB")
            sw, sh = img.size
            scale = 1.0
            if img.width > max_width:
                scale = max_width / img.width
                img = img.resize((max_width, int(img.height * scale)), Image.Resampling.LANCZOS)
            d = ImageDraw.Draw(img) if (mark_xy is not None or mark_extra_xy is not None) else None
            if mark_xy is not None:
                x, y = mark_xy[0] * scale, mark_xy[1] * scale
                d.ellipse((x - 18, y - 18, x + 18, y + 18), outline=(255, 0, 0), width=5)
                d.line((x - 32, y, x + 32, y), fill=(255, 0, 0), width=3)
                d.line((x, y - 32, x, y + 32), fill=(255, 0, 0), width=3)
            if mark_extra_xy is not None:
                ex, ey = mark_extra_xy[0] * scale, mark_extra_xy[1] * scale
                if mark_xy is not None:
                    sx, sy = mark_xy[0] * scale, mark_xy[1] * scale
                    d.line((sx, sy, ex, ey), fill=(0, 180, 0), width=4)
                d.ellipse((ex - 16, ey - 16, ex + 16, ey + 16), outline=(0, 180, 0), width=5)
                d.ellipse((ex - 6, ey - 6, ex + 6, ey + 6), fill=(0, 220, 0))
            name = f"{time.strftime('%H%M%S')}_{tag}_{int(time.time() * 1000) % 1000:03d}.jpg"
            img.save(self.shots_dir / name, "JPEG", quality=75)
            return f"截图/{name}"
        except Exception as e:
            self.write("WARN", f"保存屏幕证据失败：{e}")
            return None

    def save_pasted_image(self, img, box: tuple[float, float, float, float],
                          click: tuple[float, float]) -> tuple[str | None, str | None]:
        """保存用户粘贴的原始截图与框选标注图，返回 (原图相对路径, 标注图相对路径)。"""
        try:
            from PIL import Image, ImageDraw
            src = img.convert("RGB")
            iw, ih = src.size
            scale = 1.0
            if iw > 1600:
                scale = 1600 / iw
                src = src.resize((1600, int(ih * scale)), Image.Resampling.LANCZOS)
            uid = _unique_stamp()
            orig_name = f"{uid}_原始粘贴截图.jpg"
            src.save(self.shots_dir / orig_name, "JPEG", quality=80)

            marked = src.copy()
            d = ImageDraw.Draw(marked)
            x0, y0, x1, y1 = [v * scale for v in box]
            cx, cy = click[0] * scale, click[1] * scale
            d.rectangle((x0, y0, x1, y1), outline=(255, 0, 0), width=4)
            d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), outline=(255, 200, 0), width=4, fill=(255, 200, 0))
            marked_name = f"{uid}_框选标注.jpg"
            marked.save(self.shots_dir / marked_name, "JPEG", quality=80)
            return f"截图/{orig_name}", f"截图/{marked_name}"
        except Exception as e:
            self.write("WARN", f"保存粘贴截图证据失败：{e}")
            return None, None

    def start_run(self, task: dict, loops: int) -> None:
        shot = self.save_screen("运行前屏幕")
        loop_desc = "无限循环（直到点停止）" if int(loops or 0) <= 0 else f"{loops} 次"
        self.event("run_start",
                   f"开始运行任务：{task.get('name', '未命名任务')}｜步骤数：{len(task.get('steps', []))}｜循环次数：{loop_desc}",
                   extra={"task": task, "loops": loops}, screenshot=shot)
        for i, s in enumerate(task.get("steps", []), start=1):
            self.write("DEBUG", f"  第 {i} 步配置：{json.dumps(s, ensure_ascii=False, default=str)}")

    def finish_run(self, stats: dict) -> None:
        shot = self.save_screen("运行结束屏幕")
        level = "OK" if stats.get("failed", 0) == 0 else "ERROR"
        msg = (f"运行结束：共 {stats.get('loops', 0)} 轮、{stats.get('steps', 0)} 步，"
               f"成功 {stats.get('ok', 0)} 步、失败 {stats.get('failed', 0)} 步、"
               f"跳过 {stats.get('skipped', 0)} 步")
        self.event("run_end", msg, extra=stats, screenshot=shot)
        self.write(level, msg)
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

    def shot_files(self, limit: int = 60) -> list[Path]:
        """按时间倒序返回截图证据（控制导出包体积）。"""
        files = [p for p in self.shots_dir.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".png")]
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]

    def export_txt(self, path: str | Path) -> Path:
        """导出当前会话日志为 txt。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        text = self.session_file.read_text(encoding="utf-8", errors="replace") if self.session_file.exists() else ""
        p.write_text(text, encoding="utf-8")
        return p

    def export_bundle(self, task: dict, task_dir: Path, zip_path: str | Path,
                      max_logs: int = 10, max_shots: int = 60) -> Path:
        """导出排查包 zip：一键诊断结论置顶 + 完整事件时间线 + 截图证据 + 任务 JSON + 模板。"""
        zip_path = Path(zip_path)
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        task_dir = Path(task_dir)
        shot_files = self.shot_files(max_shots)
        log_files = self.log_files(max_logs)
        if self.session_file not in log_files:
            log_files = [self.session_file] + log_files

        # 打包前自动生成诊断：把「为什么不行、最可能原因、怎么处理」放在包第一位
        diag_out = None
        self.last_diagnosis = None
        try:
            from diagnose import diagnose
            raw_events = []
            if self.events_file.exists():
                for line in self.events_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip():
                        try:
                            raw_events.append(json.loads(line))
                        except Exception:
                            continue
            logs_text = "\n".join(
                f.read_text(encoding="utf-8", errors="replace") for f in log_files if f.exists()
            )
            arc_names = ["诊断摘要_先看我.txt", "诊断摘要.json", "logs/事件时间线.txt", "logs/events.jsonl"]
            arc_names += [f"logs/截图/{f.name}" for f in shot_files]
            diag_out = diagnose(raw_events, arc_names, task, logs_text)
            self.last_diagnosis = diag_out["result"]
        except Exception:
            diag_out = None

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            if diag_out is not None:
                zf.writestr("诊断摘要_先看我.txt", diag_out["report"])
                zf.writestr("诊断摘要.json", json.dumps(diag_out["result"], ensure_ascii=False, indent=2, default=str))
            zf.writestr("README_排查说明.txt", (
                "步骤自动化助手 · 日志与问题排查包\n"
                "================================\n"
                "★ 先看包内第一个文件「诊断摘要_先看我.txt」：已自动定位失败轮次/步骤、\n"
                "  最可能原因、关键分数、建议处理方式和对应证据截图，不用翻几百条日志。\n"
                "  把整个 zip 发给助手，助手打开即可立即看到同一份结论。\n\n"
                "包含内容：\n"
                "  诊断摘要_先看我.txt   一键诊断结论（置顶，发助手时最先看）\n"
                "  诊断摘要.json         结构化诊断结果（含首次失败、关键事件、证据列表）\n"
                "  logs/事件时间线.txt   按时间顺序的所有事项（界面操作、点击、输入、\n"
                "                        上传、按键、等待、匹配得分、失败原因、截图文件名）\n"
                "  logs/events.jsonl     结构化事件流（同样内容，便于程序分析）\n"
                "  logs/run_log_*.txt    详细运行日志（环境、每步配置、异常堆栈、排查建议）\n"
                "  logs/截图/            原始粘贴截图、框选标注、运行前屏幕、点击落点红圈、失败现场\n"
                "  task.json             当前任务配置（含每步所有参数）\n"
                "  templates/            框选出的图片模板\n"
                "  environment.txt       电脑环境与分辨率信息\n\n"
                "隐私提示：任务配置与截图中可能包含输入的文字、文件路径或屏幕内容，请确认后再发送。\n"
            ))
            zf.writestr("environment.txt",
                        "\n".join(x.replace("{LOG_FILE}", str(self.session_file))
                                  for x in environment_lines()) + "\n")
            zf.writestr("task.json", json.dumps(task, ensure_ascii=False, indent=2, default=str))

            # 完整事件时间线 + 结构化事件流（每次会话追加，导的是累积全量）
            for src, arc in ((self.timeline_file, "logs/事件时间线.txt"),
                             (self.events_file, "logs/events.jsonl")):
                if src.exists():
                    zf.write(src, arc)

            # 日志（当前会话 + 最近历史）
            for i, f in enumerate(log_files):
                if f.exists():
                    zf.write(f, f"logs/run_log_{i + 1:02d}_{f.stem}.txt")

            # 截图证据
            for f in shot_files:
                zf.write(f, f"logs/截图/{f.name}")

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
