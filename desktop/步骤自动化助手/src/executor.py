"""执行引擎：按步骤顺序执行屏幕自动化动作。

每一步都是「动作组合」，按固定顺序执行：
  打开网址 → 点击截图位置 → 输入文字 → 上传文件 → 按键 → 等待 → 下载
只执行该步骤里配置了内容的动作，没配的跳过。
"""
from __future__ import annotations

import os
import time
import webbrowser
from pathlib import Path

import pyautogui
import cv2
import numpy as np

from model import friendly_error

# 关闭 pyautogui 的“移动到角落紧急停止”保护
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.05


class StepResult:
    def __init__(self, ok: bool, message: str = "", need_choice: bool = False):
        self.ok = ok
        self.message = message
        self.need_choice = need_choice


class Executor:
    def __init__(self, task_dir: Path, log_cb=None, stop_cb=None, on_failure=None):
        self.task_dir = Path(task_dir)
        self.log_cb = log_cb or (lambda level, msg: None)
        self.stop_cb = stop_cb or (lambda: False)
        self.on_failure = on_failure or (lambda idx, step, err: "stop")

    def _log(self, level: str, msg: str) -> None:
        self.log_cb(level, msg)

    def resolve_template(self, rel: str) -> Path:
        """把模板相对路径解析为实际路径。"""
        p = Path(rel)
        if p.is_absolute():
            return p
        candidate = self.task_dir / p
        if candidate.exists():
            return candidate
        return candidate

    def run(self, task: dict, loops: int = 1) -> dict:
        """执行整个任务，返回统计。"""
        stats = {"loops": 0, "steps": 0, "ok": 0, "failed": 0, "skipped": 0}
        steps = task.get("steps", [])
        for loop_i in range(loops):
            if self.stop_cb():
                break
            stats["loops"] += 1
            self._log("INFO", f"第 {loop_i+1} 轮开始，共 {len(steps)} 步")
            for idx, step in enumerate(steps, start=1):
                if self.stop_cb():
                    self._log("WARN", "用户请求停止")
                    return stats
                stats["steps"] += 1
                time.sleep(0.5)
                result = self._execute_one(idx, step)
                if result.ok:
                    stats["ok"] += 1
                    self._log("OK", f"第 {idx} 步成功：{result.message}")
                else:
                    choice = self.on_failure(idx, step, result.message)
                    if choice == "skip":
                        stats["skipped"] += 1
                        self._log("WARN", f"第 {idx} 步跳过：{result.message}")
                        continue
                    else:
                        stats["failed"] += 1
                        self._log("ERROR", f"第 {idx} 步失败并停止：{result.message}")
                        return stats
        return stats

    def _execute_one(self, idx: int, step: dict) -> StepResult:
        """执行一个通用步骤：按固定顺序执行所有填了内容的动作。"""
        done = []

        try:
            # 1) 打开网址
            if str(step.get("url", "")).strip():
                r = self._open_url(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 2) 点击上传图片框选的位置
            if str(step.get("template", "")).strip():
                r = self._click_image(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 3) 输入文字
            if str(step.get("text", "")).strip():
                r = self._input_text(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 4) 上传文件
            if str(step.get("file_path", "")).strip():
                r = self._upload_file(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 5) 按键
            if str(step.get("key", "")).strip():
                r = self._press_key(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 6) 下载（点击下载按钮，下载按钮也是上传图片框选）
            if str(step.get("button_template", "")).strip():
                r = self._click_download(step)
                if not r.ok:
                    return r
                done.append(r.message)

            # 7) 等待（填了秒数才等）
            if step.get("seconds") and float(step.get("seconds", 0) or 0) > 0:
                r = self._wait(step)
                if not r.ok:
                    return r
                done.append(r.message)

            if not done:
                return StepResult(False, "这一步没有配置任何动作", need_choice=True)
            return StepResult(True, "；".join(done))

        except Exception as e:
            return StepResult(False, friendly_error(e), need_choice=True)

    # ---------- 各动作实现 ----------
    def _open_url(self, step: dict) -> StepResult:
        url = str(step.get("url", "")).strip()
        if not url.startswith(("http://", "https://", "file://")):
            url = "https://" + url
        try:
            webbrowser.open(url)
        except Exception:
            os.startfile(url)
        time.sleep(1.5)
        return StepResult(True, f"已打开网址 {url}")

    def _find_template(self, tpl_path: Path, confidence: float):
        """在屏幕上查找模板，返回 (cx, cy, scale) 或 None。

        支持跨分辨率：用户上传的截图（如 1920x1200）与实际屏幕
        （如 2880x1800）存在 DPI 缩放时，按多个比例缩放模板再匹配，
        命中后把坐标换算回屏幕实际像素坐标。
        """
        screen = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]  # RGB->BGR
        tpl = cv2.imread(str(tpl_path), cv2.IMREAD_COLOR)
        if tpl is None:
            return None
        th, tw = tpl.shape[:2]
        sh, sw = screen.shape[:2]

        # 候选缩放比例：1.0 + 屏幕/常见截图比例 + 一组常用比例
        ratios = [1.0]
        for base_w in (1920, 1366, 1280, 1600, 1440):
            r = sw / base_w
            if 0.5 <= r <= 4.0:
                ratios.append(r)
        ratios += [1.25, 1.5, 1.75, 2.0, 0.8, 0.75, 0.5]
        seen = set()
        best = None  # (score, cx, cy, scale)
        for r in ratios:
            key = round(r, 3)
            if key in seen:
                continue
            seen.add(key)
            nw, nh = int(tw * r), int(th * r)
            if nw < 8 or nh < 8 or nw > sw or nh > sh:
                continue
            scaled = cv2.resize(tpl, (nw, nh), interpolation=cv2.INTER_AREA if r < 1 else cv2.INTER_CUBIC)
            res = cv2.matchTemplate(screen, scaled, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            if max_val >= confidence and (best is None or max_val > best[0]):
                cx = max_loc[0] + nw / 2.0
                cy = max_loc[1] + nh / 2.0
                best = (max_val, cx, cy, r)
        if best:
            return best[1], best[2], best[3]
        return None

    def _click_image(self, step: dict) -> StepResult:
        rel = str(step.get("template", ""))
        tpl = self.resolve_template(rel)
        if not tpl.exists():
            return StepResult(False, f"图片模板不存在：{tpl}", need_choice=True)

        confidence = float(step.get("confidence", 0.8) or 0.8)
        retries = int(step.get("retries", 3) or 3)
        wait_after = float(step.get("wait_after", 1) or 0)

        last_err = ""
        for attempt in range(1, retries + 1):
            try:
                found = self._find_template(tpl, confidence)
                if found:
                    cx, cy, scale = found
                    # 用框选时记录的点击点比例，在命中的模板范围内定位点击点
                    tpl_img = cv2.imread(str(tpl))
                    tw = tpl_img.shape[1] if tpl_img is not None else 1
                    th = tpl_img.shape[0] if tpl_img is not None else 1
                    rx = min(1.0, max(0.0, float(step.get("click_rx", 0.5) or 0.5)))
                    ry = min(1.0, max(0.0, float(step.get("click_ry", 0.5) or 0.5)))
                    # 命中框左上角 = 中心 - 半宽/半高
                    left = cx - tw * scale / 2.0
                    top = cy - th * scale / 2.0
                    px = left + tw * scale * rx
                    py = top + th * scale * ry
                    pyautogui.click(px, py)
                    if wait_after > 0:
                        time.sleep(wait_after)
                    return StepResult(
                        True,
                        f"找到并点击框选位置（第 {attempt} 次，位置 {int(px)},{int(py)}，缩放 {scale:.2f}）",
                    )
                last_err = "屏幕上未找到该截图（已尝试多种缩放比例）"
            except Exception as e:
                last_err = friendly_error(e)
            self._log("WARN", f"第 {attempt}/{retries} 次未找到图片模板：{last_err}")
            time.sleep(1)
        return StepResult(False, f"未找到图片模板（重试 {retries} 次）：{last_err}", need_choice=True)

    def _input_text(self, step: dict) -> StepResult:
        text = str(step.get("text", ""))
        if bool(step.get("clear_first", True)):
            pyautogui.hotkey("ctrl", "a")
        pyautogui.write(text, interval=0.02)
        return StepResult(True, f"已输入「{text[:20]}」")

    def _upload_file(self, step: dict) -> StepResult:
        import pyperclip
        file_path = str(step.get("file_path", ""))
        if not Path(file_path).exists():
            return StepResult(False, f"文件不存在：{file_path}", need_choice=True)
        pyperclip.copy(str(Path(file_path).resolve()))
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")
        return StepResult(True, f"已上传文件 {Path(file_path).name}")

    def _press_key(self, step: dict) -> StepResult:
        key = str(step.get("key", "enter")).lower()
        pyautogui.press(key)
        return StepResult(True, f"已按键 {key}")

    def _wait(self, step: dict) -> StepResult:
        seconds = float(step.get("seconds", 2) or 0)
        time.sleep(max(0, seconds))
        return StepResult(True, f"等待 {seconds} 秒完成")

    def _click_download(self, step: dict) -> StepResult:
        wait_after = float(step.get("wait_after", 2) or 0)
        # 复用点击逻辑，但不带自身等待
        r = self._click_image({
            "template": step.get("button_template", ""),
            "click_rx": step.get("click_rx", 0.5),
            "click_ry": step.get("click_ry", 0.5),
            "confidence": step.get("confidence", 0.8),
            "retries": step.get("retries", 3),
            "wait_after": 0,
        })
        if not r.ok:
            return r
        if wait_after > 0:
            time.sleep(min(wait_after, 300))
        return StepResult(True, f"已点击下载按钮并等待 {wait_after} 秒")
