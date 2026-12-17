from __future__ import annotations

import time

from .steps import Flow, Step


class FlowRunner:
    def __init__(self, cdp, logger=None, healing=None, download_dir: str = ""):
        self.cdp = cdp
        self.logger = logger
        self.healing = healing
        self.download_dir = download_dir
        self._download_ready = False

    def run(self, flow: Flow, loop_count: int = 1, loop_start: int = 0,
            stop_event=None, progress=None) -> dict:
        stats = {"loops": 0, "steps": 0, "success": 0, "failed": 0, "healed": 0}
        total_steps = len(flow.steps)
        for loop in range(max(1, int(loop_count))):
            if stop_event and stop_event.is_set():
                break
            index = max(0, int(loop_start))
            while index < total_steps:
                if stop_event and stop_event.is_set():
                    break
                step = flow.steps[index]
                if not step.enabled:
                    index += 1
                    continue
                if progress:
                    progress(loop + 1, max(1, int(loop_count)), index + 1,
                             total_steps, f"执行：{step.name or step.action}")
                ok, error = self._execute_with_retry(step)
                if not ok and self.healing:
                    result = self.healing.heal(step, error, self.cdp)
                    if result.healed:
                        flow.steps[index] = result.step
                        stats["healed"] += 1
                        ok, error = self._execute_with_retry(result.step)
                stats["steps"] += 1
                if ok:
                    stats["success"] += 1
                    self._log("INFO", "step_success", step=step.name, action=step.action)
                else:
                    stats["failed"] += 1
                    self._log("ERROR", "step_failed", step=step.name,
                              action=step.action, error=error)
                    break
                index += 1
            stats["loops"] = loop + 1
            if stats["failed"]:
                break
        self._log("INFO", "run_complete", **stats)
        return stats

    def _execute_with_retry(self, step: Step) -> tuple[bool, str]:
        last_error = ""
        for attempt in range(max(0, step.retries) + 1):
            try:
                self._execute(step)
                if step.delay_ms > 0:
                    time.sleep(min(10000, step.delay_ms) / 1000.0)
                return True, ""
            except Exception as exc:
                last_error = str(exc)
                if attempt < step.retries:
                    time.sleep(0.4)
        return False, last_error

    def _execute(self, step: Step) -> None:
        action = step.action
        if action == "navigate":
            self.cdp.navigate(step.value or step.primary)
        elif action == "click":
            self.cdp.click(step.primary)
        elif action == "input":
            self.cdp.input_text(step.primary, step.value)
        elif action == "wait":
            ms = int(step.value or step.primary or 500)
            time.sleep(min(60000, max(0, ms)) / 1000.0)
        elif action == "scroll":
            self.cdp.scroll(step.primary)
        elif action == "key":
            self.cdp.press_key(step.value or "Enter")
        elif action == "download_click":
            if not self._download_ready and self.download_dir:
                self.cdp.set_download_behavior(self.download_dir)
                self._download_ready = True
            self.cdp.click(step.primary)
            time.sleep(0.8)
        elif action == "refresh":
            self.cdp.call("Page.reload")
            time.sleep(0.5)
        elif action == "screenshot":
            self.cdp.screenshot(step.value or step.primary)
        else:
            raise RuntimeError(f"未知动作：{action}")

    def _log(self, level: str, event: str, **data) -> None:
        if self.logger:
            self.logger.log(level, event, **data)
