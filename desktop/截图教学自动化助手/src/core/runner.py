"""流程执行引擎：按步骤顺序执行，支持重试、自愈、失败详情、循环。"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable

from .model import Flow, Step, LOCATOR_STEPS
from .locator import (
    build_find_js, build_click_js, build_input_js,
    build_scroll_js, js,
)


class StepFailure(Exception):
    """步骤执行失败，携带可展示的详情。"""
    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.detail = detail


class FlowRunner:
    def __init__(self, cdp, logger=None, healing=None, download_dir: str = "",
                 progress: Callable | None = None, stop_flag: Callable[[], bool] | None = None):
        self.cdp = cdp
        self.logger = logger
        self.healing = healing
        self.download_dir = download_dir
        self.progress = progress
        self.stop_flag = stop_flag
        self.stats: dict = {}

    def _log(self, level: str, event: str, **data) -> None:
        if self.logger:
            self.logger.log(level, event, **data)

    def _emit(self, step_index: int, total: int, step: Step, status: str, message: str = "") -> None:
        if self.progress:
            try:
                self.progress(step_index, total, step, status, message)
            except Exception:
                pass

    def run(self, flow: Flow, loop_count: int = 1, loop_start: int = 0,
            loop_end: int = 0) -> dict:
        """执行流程。

        loop_start/loop_end 用于指定循环的步骤范围（1-based，0 表示全部）。
        """
        self.stats = {
            "loops": 0, "steps": 0, "success": 0, "failed": 0,
            "healed": 0, "failure_details": [], "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        total_steps = len(flow.steps)
        s0 = max(0, (loop_start - 1) if loop_start else 0)
        s1 = min(total_steps, loop_end if loop_end else total_steps)
        if s1 <= s0:
            s0, s1 = 0, total_steps
        selected = flow.steps[s0:s1]

        for loop_i in range(loop_count):
            if self.stop_flag and self.stop_flag():
                break
            self.stats["loops"] += 1
            self._log("INFO", "loop_start", loop=loop_i + 1, steps=len(selected))
            for idx, step in enumerate(selected, start=1):
                if self.stop_flag and self.stop_flag():
                    self._log("WARN", "stopped_by_user", step=step.display_name())
                    break
                if not step.enabled:
                    self._emit(idx, len(selected), step, "skipped", "已禁用")
                    continue
                self.stats["steps"] += 1
                self._emit(idx, len(selected), step, "running")
                ok, error = self._execute_with_retry(step, flow)
                if ok:
                    self.stats["success"] += 1
                    self._emit(idx, len(selected), step, "success")
                else:
                    self.stats["failed"] += 1
                    self.stats["failure_details"].append({
                        "loop": loop_i + 1,
                        "step_index": s0 + idx,
                        "step": step.display_name(),
                        "name": step.name,
                        "action": step.type,
                        "error": error,
                    })
                    self._emit(idx, len(selected), step, "failed", error)
                    self._log("ERROR", "step_failed", step=step.display_name(), error=error)
                    # 失败后停止当前循环，不继续后续步骤
                    break
        self.stats["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        return self.stats

    def _execute_with_retry(self, step: Step, flow: Flow) -> tuple[bool, str]:
        attempts = max(0, step.retry) + 1
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                self._execute(step, flow)
                self._log("INFO", "step_success", step=step.display_name(), attempt=attempt)
                return True, ""
            except Exception as e:
                last_error = f"{type(e).__name__}: {e}"
                # 尝试自愈
                if self.healing:
                    healed = self.healing.try_heal(step, last_error, self.cdp)
                    if healed:
                        self.stats["healed"] += 1
                        self._log("INFO", "healed", step=step.display_name(), error=last_error)
                        try:
                            self._execute(step, flow)
                            return True, ""
                        except Exception as e2:
                            last_error = f"{type(e2).__name__}: {e2}"
                if attempt < attempts:
                    self._log("WARN", "step_retry", step=step.display_name(),
                              attempt=attempt, error=last_error)
                    time.sleep(0.6 * attempt)
        return False, last_error

    def _execute(self, step: Step, flow: Flow) -> None:
        t = step.type
        cdp = self.cdp

        if t == "open_browser":
            # 浏览器由 UI 层启动，这里只做占位等待
            time.sleep(0.3)
            return

        if t == "navigate":
            if not step.url:
                raise StepFailure("网址为空", "请在此步骤填写要打开的网址")
            cdp.navigate(step.url)
            cdp.wait_ready()
            return

        if t in LOCATOR_STEPS:
            loc = step.locator
            # 无论哪种定位步骤，先确认元素存在
            find_js = build_find_js(loc)
            found = cdp.evaluate(find_js)
            if not found:
                raise StepFailure(
                    "找不到页面元素",
                    f"定位信息：{loc.describe()}。可能页面已变化，建议重新截图教学此步骤。",
                )

            if t == "click" or t == "download_click":
                before = self._snapshot_downloads()
                clicked = cdp.evaluate(build_click_js(loc))
                if not clicked:
                    raise StepFailure("点击失败", f"元素未响应点击：{loc.describe()}")
                if t == "download_click":
                    # 下载触发后自动等待落盘
                    self._wait_for_download(timeout_ms=int(step.timeout * 1000), before=before)
                return

            if t == "input":
                ok = cdp.evaluate(build_input_js(loc, step.value))
                if not ok:
                    raise StepFailure("输入失败", f"无法向元素输入：{loc.describe()}")
                return

            if t == "upload":
                if not step.files:
                    raise StepFailure("未添加文件", "请在步骤设置里添加要上传的文件")
                missing = [f for f in step.files if not Path(f).exists()]
                if missing:
                    raise StepFailure("文件不存在", "缺少文件：" + ", ".join(missing))
                # 先点击触发文件选择器（若有），再直接设置 file input
                cdp.evaluate(build_click_js(loc))
                cdp.set_file_input_files(build_find_js(loc), step.files)
                return

            if t == "scroll":
                cdp.evaluate(build_scroll_js(loc))
                return

            if t == "key":
                cdp.focus(build_find_js(loc))
                cdp.press_key(step.value or "Enter", build_find_js(loc))
                return

        if t == "wait":
            time.sleep(max(0.0, step.delay))
            return

        if t == "wait_download":
            self._wait_for_download(timeout_ms=int(step.timeout * 1000))
            return

        if t == "screenshot":
            target = Path(self.download_dir or ".") / f"截图_{time.strftime('%Y%m%d_%H%M%S')}.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            cdp.screenshot(target)
            return

        raise StepFailure("未知步骤类型", f"不支持的步骤类型：{t}")

    def _snapshot_downloads(self) -> set[str]:
        d = Path(self.download_dir) if self.download_dir else Path.home() / "Downloads"
        if not d.exists():
            return set()
        return {f.name for f in d.iterdir() if f.is_file()}

    def _wait_for_download(self, timeout_ms: int = 15000, before: set[str] | None = None) -> str:
        d = Path(self.download_dir) if self.download_dir else Path.home() / "Downloads"
        d.mkdir(parents=True, exist_ok=True)
        before = before if before is not None else self._snapshot_downloads()
        deadline = time.time() + timeout_ms / 1000.0
        while time.time() < deadline:
            if self.stop_flag and self.stop_flag():
                break
            current = {f.name for f in d.iterdir() if f.is_file()}
            new = current - before
            # 排除 .crdownload 临时文件
            stable = [n for n in new if not n.endswith(".crdownload")]
            if stable:
                # 等待文件大小稳定
                latest = max((d / n for n in stable), key=lambda p: p.stat().st_mtime)
                size1 = latest.stat().st_size
                time.sleep(0.5)
                size2 = latest.stat().st_size
                if size1 == size2 and size2 > 0:
                    self._log("INFO", "download_done", file=latest.name, size=size2)
                    return str(latest)
            time.sleep(0.3)
        raise StepFailure("等待下载超时", f"在 {timeout_ms // 1000} 秒内没有检测到新文件落盘")
