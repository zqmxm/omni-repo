"""执行引擎：按步骤顺序执行屏幕自动化动作。

每一步都是「动作组合」，按固定顺序执行：
  打开网址 → 鼠标动作（左键单击/左键双击/右键单击/仅移动不点击）
  → 输入文字 → 上传文件夹 → 按键 → 等待
只执行该步骤里配置了内容的动作，没配的跳过。

全过程输出详细日志、结构化事件与屏幕截图证据，便于完整复盘「做了什么、
输入了什么、点了哪里、当时屏幕上是什么、为什么没点中」。
"""
from __future__ import annotations

import os
import time
import traceback
import webbrowser
from pathlib import Path

import pyautogui
import cv2
import numpy as np

from model import friendly_error, get_click_action, CLICK_ACTIONS, CLICK_ACTION_SHORT

# 关闭 pyautogui 的“移动到角落紧急停止”保护
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.05


def _foreground_window() -> tuple[int, str]:
    """返回当前前台窗口句柄与标题（非 Windows 或获取失败时返回 (0, '')）。"""
    try:
        import ctypes
        u32 = ctypes.windll.user32
        hwnd = int(u32.GetForegroundWindow())
        buf = ctypes.create_unicode_buffer(512)
        u32.GetWindowTextW(hwnd, buf, 512)
        return hwnd, buf.value
    except Exception:
        return 0, ""


class StepResult:
    def __init__(self, ok: bool, message: str = "", need_choice: bool = False):
        self.ok = ok
        self.message = message
        self.need_choice = need_choice


class Executor:
    def __init__(self, task_dir: Path, log_cb=None, stop_cb=None, on_failure=None, logger=None):
        self.task_dir = Path(task_dir)
        self.log_cb = log_cb or (lambda level, msg, detail=None: None)
        self.stop_cb = stop_cb or (lambda: False)
        self.on_failure = on_failure or (lambda idx, step, err: "stop")
        self.logger = logger
        self.loop_i = 0
        self.step_idx = 0

    def _log(self, level: str, msg: str, detail: str | None = None) -> None:
        try:
            self.log_cb(level, msg, detail)
        except TypeError:
            self.log_cb(level, msg)
        if self.logger is not None:
            self.logger.write(level, msg, detail)

    def _event(self, kind: str, detail: str, extra: dict | None = None,
               screenshot: str | None = None) -> None:
        if self.logger is not None and hasattr(self.logger, "event"):
            self.logger.event(kind, detail, extra=extra, screenshot=screenshot)
        else:
            self._log("DEBUG", detail)

    def _shot(self, tag, mark_xy=None):
        if self.logger is not None and hasattr(self.logger, "save_screen"):
            return self.logger.save_screen(tag, mark_xy=mark_xy)
        return None

    def resolve_template(self, rel: str) -> Path:
        """把模板相对路径解析为实际路径。"""
        p = Path(rel)
        if p.is_absolute():
            return p
        return self.task_dir / p

    def run(self, task: dict, loops: int = 1) -> dict:
        """执行整个任务，返回统计。loops<=0 表示无限循环，直到用户点「停止」。"""
        stats = {"loops": 0, "steps": 0, "ok": 0, "failed": 0, "skipped": 0}
        steps = task.get("steps", [])
        infinite = int(loops or 0) <= 0
        loop_desc = "无限循环（直到点「停止」）" if infinite else f"{loops} 次"
        if self.logger is not None:
            self.logger.start_run(task, loops)
        else:
            self._log("INFO", f"开始运行任务：{task.get('name', '未命名任务')}｜步骤数：{len(steps)}｜循环次数：{loop_desc}")
        try:
            loop_i = 0
            while infinite or loop_i < loops:
                if self.stop_cb():
                    break
                loop_i += 1
                self.loop_i = loop_i
                stats["loops"] += 1
                total = "无限" if infinite else str(loops)
                self._log("INFO", f"第 {loop_i}/{total} 轮开始，共 {len(steps)} 步")
                for idx, step in enumerate(steps, start=1):
                    if self.stop_cb():
                        self._log("WARN", "用户请求停止")
                        self._event("run_stop", "用户请求停止，等待当前步骤结束")
                        return stats
                    self.step_idx = idx
                    stats["steps"] += 1
                    self._event("step_start", f"第 {loop_i} 轮 · 第 {idx} 步开始",
                                extra={"loop": loop_i, "step": idx, "config": step})
                    t0 = time.perf_counter()
                    result = self._execute_one(idx, step)
                    cost = time.perf_counter() - t0
                    if result.ok:
                        stats["ok"] += 1
                        shot = self._shot(f"第{idx}步完成")
                        self._event("step_ok", f"第 {idx} 步成功（耗时 {cost:.1f} 秒）：{result.message}",
                                    extra={"loop": loop_i, "step": idx, "cost": round(cost, 2)},
                                    screenshot=shot)
                        self._log("OK", f"第 {idx} 步成功（耗时 {cost:.1f} 秒）：{result.message}")
                    else:
                        choice = self.on_failure(idx, step, result.message)
                        if choice == "skip":
                            stats["skipped"] += 1
                            self._event("step_skip", f"第 {idx} 步跳过（耗时 {cost:.1f} 秒）：{result.message}",
                                        extra={"loop": loop_i, "step": idx, "choice": "skip"})
                            self._log("WARN", f"第 {idx} 步跳过（耗时 {cost:.1f} 秒）：{result.message}")
                            continue
                        else:
                            stats["failed"] += 1
                            self._event("step_fail", f"第 {idx} 步失败并停止（耗时 {cost:.1f} 秒）：{result.message}",
                                        extra={"loop": loop_i, "step": idx, "choice": "stop"})
                            self._log("ERROR", f"第 {idx} 步失败并停止（耗时 {cost:.1f} 秒）：{result.message}")
                            return stats
            return stats
        except Exception as e:
            self._log("ERROR", f"任务执行出现未捕获异常：{friendly_error(e)}", detail=traceback.format_exc())
            self._event("run_exception", f"未捕获异常：{friendly_error(e)}",
                        extra={"traceback": traceback.format_exc()})
            raise
        finally:
            if self.logger is not None:
                self.logger.finish_run(stats)

    def _execute_one(self, idx: int, step: dict) -> StepResult:
        """执行一个通用步骤：按固定顺序执行所有填了内容的动作。"""
        done = []

        try:
            # 1) 打开网址
            if str(step.get("url", "")).strip():
                r = self._open_url(step)
                self._log("DEBUG", f"第 {idx} 步 · 打开网址：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 2) 鼠标移动到粘贴截图框选的位置并执行所选动作
            if str(step.get("template", "")).strip():
                r = self._click_image(step, idx=idx)
                self._log("DEBUG", f"第 {idx} 步 · 鼠标动作：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 3) 输入文字
            if str(step.get("text", "")).strip():
                r = self._input_text(step)
                self._log("DEBUG", f"第 {idx} 步 · 输入文字：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 4) 上传文件夹（或兼容旧任务里的单个文件）
            if str(step.get("file_path", "")).strip():
                r = self._upload_folder(step, idx=idx)
                self._log("DEBUG", f"第 {idx} 步 · 上传文件夹：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 5) 按键
            if str(step.get("key", "")).strip():
                r = self._press_key(step)
                self._log("DEBUG", f"第 {idx} 步 · 按键：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 6) 等待（填了秒数才等）
            if step.get("seconds") and float(step.get("seconds", 0) or 0) > 0:
                r = self._wait(step)
                self._log("DEBUG", f"第 {idx} 步 · 等待：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            if not done:
                return StepResult(False, "这一步没有配置任何动作", need_choice=True)
            return StepResult(True, "；".join(done))

        except Exception as e:
            tb = traceback.format_exc()
            self._log("ERROR", f"第 {idx} 步执行异常：{friendly_error(e)}", detail=tb)
            self._event("step_exception", f"第 {idx} 步执行异常：{friendly_error(e)}",
                        extra={"traceback": tb})
            return StepResult(False, friendly_error(e), need_choice=True)

    # ---------- 各动作实现 ----------
    def _open_url(self, step: dict) -> StepResult:
        url = str(step.get("url", "")).strip()
        if not url.startswith(("http://", "https://", "file://")):
            url = "https://" + url
        try:
            webbrowser.open(url)
        except Exception as e:
            self._log("WARN", f"默认浏览器打开失败，改用系统打开：{friendly_error(e)}")
            os.startfile(url)
        time.sleep(1.5)
        shot = self._shot("打开网址后")
        self._event("action_url", f"打开网址：{url}", extra={"url": url}, screenshot=shot)
        return StepResult(True, f"已打开网址 {url}")

    def _find_template(self, tpl_path: Path, confidence: float, diag: list | None = None):
        """在屏幕上查找模板，返回 (cx, cy, scale, score) 或 None。

        支持跨分辨率：用户粘贴的截图（如 1920x1200）与实际屏幕
        （如 2880x1800）存在 DPI 缩放时，按多个比例缩放模板再匹配，
        命中后把坐标换算回屏幕实际像素坐标。diag 用于记录每个比例的得分。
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
                if diag is not None:
                    diag.append((round(r, 3), -1.0, "尺寸超出屏幕"))
                continue
            scaled = cv2.resize(tpl, (nw, nh), interpolation=cv2.INTER_AREA if r < 1 else cv2.INTER_CUBIC)
            res = cv2.matchTemplate(screen, scaled, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            if diag is not None:
                diag.append((round(r, 3), round(float(max_val), 4), f"{nw}x{nh}"))
            if max_val >= confidence and (best is None or max_val > best[0]):
                cx = max_loc[0] + nw / 2.0
                cy = max_loc[1] + nh / 2.0
                best = (float(max_val), cx, cy, r)
        if best:
            return best[1], best[2], best[3], best[0]
        return None

    def _click_image(self, step: dict, idx: int = 0) -> StepResult:
        rel = str(step.get("template", ""))
        tpl = self.resolve_template(rel)
        if not tpl.exists():
            msg = f"图片模板不存在：{tpl}"
            self._log("ERROR", f"第 {idx} 步 · {msg}",
                      detail="排查建议：重新截图后 Ctrl+V 粘贴框选，或检查任务是否导出了 templates/ 图片")
            self._event("action_click_fail", msg, extra={"template": rel})
            return StepResult(False, msg, need_choice=True)

        tpl_img = cv2.imread(str(tpl))
        if tpl_img is None:
            msg = f"图片模板无法读取（可能已损坏或格式不支持）：{tpl}"
            self._log("ERROR", f"第 {idx} 步 · {msg}")
            self._event("action_click_fail", msg, extra={"template": rel})
            return StepResult(False, msg, need_choice=True)

        th, tw = tpl_img.shape[:2]
        screen = pyautogui.screenshot()
        sw, sh = screen.size
        confidence = float(step.get("confidence", 0.8) or 0.8)
        retries = max(0, int(step.get("retries", 3) or 3))
        wait_after = float(step.get("wait_after", 1) or 0)
        rx = min(1.0, max(0.0, float(step.get("click_rx", 0.5) or 0.5)))
        ry = min(1.0, max(0.0, float(step.get("click_ry", 0.5) or 0.5)))
        click_action = get_click_action(step)
        click_way = CLICK_ACTION_SHORT.get(click_action, "左键单击")
        click_desc = CLICK_ACTIONS.get(click_action, click_way)

        header = (
            f"第 {idx} 步 · 图片鼠标动作参数：模板={rel}，模板尺寸={tw}x{th}，"
            f"屏幕尺寸={sw}x{sh}，置信度={confidence}，重试={retries}，"
            f"鼠标动作={click_desc}，落点比例=({rx:.2f}, {ry:.2f})，动作后等待={wait_after}秒"
        )
        self._log("DEBUG", header)
        self._event("action_click_start", f"第 {idx} 步 · 准备按截图执行「{click_desc}」：{rel}",
                    extra={"template": rel, "template_size": [tw, th], "screen_size": [sw, sh],
                           "confidence": confidence, "retries": retries,
                           "click_action": click_action, "click_desc": click_desc,
                           "double_click": click_action == "double_click",
                           "click_ratio": [rx, ry], "wait_after": wait_after})
        if tw > sw or th > sh:
            self._log("WARN", "第 %d 步 · 模板比屏幕还大，请重新框选更小的按钮区域" % idx)

        before_hwnd, before_title = _foreground_window()
        last_err = ""
        for attempt in range(1, retries + 1):
            diag: list = []
            try:
                found = self._find_template(tpl, confidence, diag)
                if found:
                    cx, cy, scale, score = found
                    left = cx - tw * scale / 2.0
                    top = cy - th * scale / 2.0
                    px = left + tw * scale * rx
                    py = top + th * scale * ry
                    self._log("DEBUG",
                              f"第 {idx} 步 · 第 {attempt} 次匹配成功：相似度={score:.3f}，"
                              f"缩放={scale:.3f}，命中中心=({int(cx)},{int(cy)})，"
                              f"实际点击坐标=({int(px)},{int(py)})")
                    self._event("match_ok", f"第 {idx} 步 · 第 {attempt} 次匹配成功：相似度 {score:.3f}，缩放 {scale:.3f}，点击 ({int(px)},{int(py)})",
                                extra={"attempt": attempt, "score": round(score, 4),
                                       "scale": round(scale, 3), "center": [int(cx), int(cy)],
                                       "click_xy": [int(px), int(py)], "click_ratio": [rx, ry]})
                    t_wait = time.perf_counter()
                    if click_action == "double_click":
                        pyautogui.doubleClick(px, py, interval=0.12)
                        # 双击常用于打开文档/文件夹：等新窗口真正出现并就绪，再执行下一步输入
                        deadline = t_wait + max(2.5, wait_after)
                        new_title = ""
                        while time.perf_counter() < deadline:
                            hwnd, title = _foreground_window()
                            if hwnd and hwnd != before_hwnd and title:
                                new_title = title
                                break
                            time.sleep(0.15)
                        if new_title:
                            time.sleep(0.6)
                            self._log("DEBUG", f"第 {idx} 步 · 双击后检测到新窗口「{new_title}」，已等待窗口就绪")
                            self._event("action_window_open",
                                        f"第 {idx} 步 · 双击后打开新窗口：{new_title}",
                                        extra={"title": new_title, "template": rel})
                        else:
                            self._log("WARN",
                                      f"第 {idx} 步 · 双击后未检测到新窗口（原窗口：{before_title or '桌面'}）；"
                                      "若目标是打开文件，可把「动作后等待」调大到 2~3 秒")
                    elif click_action == "right_click":
                        pyautogui.rightClick(px, py)
                    elif click_action == "move_only":
                        pyautogui.moveTo(px, py, duration=0.2)
                    else:
                        pyautogui.click(px, py)
                    elapsed = time.perf_counter() - t_wait
                    if wait_after > elapsed:
                        time.sleep(wait_after - elapsed)
                    total_wait = max(wait_after, elapsed)
                    shot = self._shot(f"第{idx}步{click_way}落点", mark_xy=(px, py))
                    self._event("action_click_ok",
                                f"第 {idx} 步 · 已{click_desc}屏幕坐标 ({int(px)},{int(py)})（红圈标注位置，等待 {total_wait:.1f} 秒）",
                                extra={"click_xy": [int(px), int(py)], "score": round(score, 4),
                                       "scale": round(scale, 3), "click_action": click_action,
                                       "click_desc": click_desc, "double_click": click_action == "double_click",
                                       "wait_after": wait_after, "waited": round(total_wait, 2),
                                       "before_window": before_title},
                                screenshot=shot)
                    return StepResult(
                        True,
                        f"找到并{click_desc}框选位置（第 {attempt} 次，位置 {int(px)},{int(py)}，"
                        f"相似度 {score:.2f}，缩放 {scale:.2f}）",
                    )
                ranked = sorted([d for d in diag if d[1] >= 0], key=lambda x: x[1], reverse=True)[:5]
                top_text = "；".join(f"比例{r} 得分{s:.3f}({sz})" for r, s, sz in ranked) or "无有效比例"
                last_err = f"屏幕上未找到该截图（最高相似度低于 {confidence}）：{top_text}"
                self._event("match_attempt",
                            f"第 {idx} 步 · 第 {attempt}/{retries} 次匹配未命中：{top_text}",
                            extra={"attempt": attempt, "confidence": confidence, "top_scores": ranked})
            except Exception as e:
                last_err = friendly_error(e)
                self._log("ERROR", f"第 {idx} 步 · 匹配过程异常：{last_err}", detail=traceback.format_exc())
            self._log("WARN", f"第 {idx} 步 · 第 {attempt}/{retries} 次未找到图片模板：{last_err}")
            time.sleep(1)

        advice = (
            "排查建议：①目标是否被别的窗口遮挡（本软件运行时会自动最小化，也请确认其他窗口未挡住目标）；"
            "②目标还没加载出来，可加长上一步等待秒数；"
            "③页面/图标是否变化，请重新截图框选；"
            "④若最高相似度接近但低于置信度，可把「置信度」调低到 0.6~0.7。"
        )
        self._log("ERROR", f"第 {idx} 步 · 图片匹配失败（重试 {retries} 次）：{last_err}\n{advice}")
        shot = self._shot(f"第{idx}步匹配失败现场")
        self._event("action_click_fail",
                    f"第 {idx} 步 · 未执行鼠标动作！图片匹配失败（重试 {retries} 次）：{last_err}。{advice}",
                    extra={"template": rel, "confidence": confidence, "retries": retries,
                           "click_action": click_action},
                    screenshot=shot)
        return StepResult(False, f"未找到图片模板（重试 {retries} 次）：{last_err}", need_choice=True)

    def _input_text(self, step: dict) -> StepResult:
        """把配置内容直接粘贴到当前焦点输入框（剪贴板 Ctrl+V，不模拟键盘逐字输入）。

        直接粘贴可完整支持中文、表情、特殊符号和换行，也避免 pyautogui.write
        对非 ASCII 字符输入为空的问题；仅在「输入前先清空」勾选时先按 Ctrl+A。
        """
        import pyperclip

        text = str(step.get("text", ""))
        clear = bool(step.get("clear_first", True))
        self._log("DEBUG", f"输入文字（直接粘贴，非模拟键盘）：{text!r}（长度 {len(text)}，输入前清空={clear}）")
        try:
            pyperclip.copy(text)
            time.sleep(0.08)
            actual = pyperclip.paste()
        except Exception as e:
            msg = f"写入剪贴板失败：{friendly_error(e)}"
            self._log("ERROR", f"输入文字失败：{msg}")
            self._event("action_input_fail", msg, extra={"text": text})
            return StepResult(False, msg, need_choice=True)
        verified = (actual == text)
        if not verified:
            self._log("WARN", "剪贴板回读内容与配置不一致，仍按当前剪贴板执行粘贴")
        if clear:
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.35)
        shot = self._shot("输入文字后")
        self._event("action_input",
                    f"直接粘贴文字（剪贴板 Ctrl+V，非模拟键盘）：{text!r}（长度 {len(text)}，输入前清空={clear}）",
                    extra={"text": text, "text_length": len(text), "clear_first": clear,
                           "input_method": "clipboard_paste", "clipboard_verified": verified},
                    screenshot=shot)
        return StepResult(True, f"已直接粘贴「{text[:20]}」")

    @staticmethod
    def _folder_files(folder: Path) -> list[Path]:
        """列出文件夹顶层所有普通文件，按自然顺序排序（2 排在 10 前面）。"""
        import re

        def key(p: Path):
            return [(0, int(t)) if t.isdigit() else (1, t.lower())
                    for t in re.split(r"(\d+)", p.name)]

        return sorted((p for p in folder.iterdir() if p.is_file()), key=key)

    def _paste_one_file(self, f: Path, step: dict, idx: int,
                        seq: int, total: int, mode: str) -> StepResult:
        """把一个文件的完整路径粘贴到上传窗口并回车确认。"""
        import pyperclip
        path = str(f.resolve())
        self._log("DEBUG", f"第 {idx} 步 · 上传文件（{mode}，第 {seq}/{total} 个）：{path}（粘贴路径并回车）")
        pyperclip.copy(path)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")
        time.sleep(0.5)  # 给上传窗口关闭留出时间
        shot = self._shot(f"第{idx}步上传后_{seq}_{total}")
        self._event("action_upload",
                    f"第 {idx} 步 · 已上传（{mode}，第 {seq}/{total} 个，第 {self.loop_i} 轮）：{f.name}｜{path}",
                    extra={"file_path": path, "file_name": f.name, "seq": seq,
                           "total": total, "mode": mode, "loop": self.loop_i},
                    screenshot=shot)
        return StepResult(True, f"已上传 {f.name}（第 {seq}/{total} 个，{mode}）")

    def _upload_folder(self, step: dict, idx: int = 0) -> StepResult:
        """上传文件夹：

        · 不勾「一次上传全部」：每轮按顺序取 1 个文件；
          第 1 轮第 1 个、第 2 轮第 2 个……传完最后一个又回到第 1 个；
          文件夹只有 1 个文件时，每轮都传这 1 个。
        · 勾选「一次上传全部」：每轮把文件夹里所有文件按序全部传一遍。
        · 兼容旧任务：file_path 指向单个文件时，按旧行为每轮上传该文件。
        """
        raw = str(step.get("file_path", "")).strip()
        upload_all = bool(step.get("upload_all", False))
        p = Path(raw)
        if not p.exists():
            msg = f"上传路径不存在：{raw}"
            self._log("ERROR", f"第 {idx} 步 · 上传失败：{msg}")
            self._event("action_upload_fail", msg, extra={"file_path": raw})
            return StepResult(False, msg, need_choice=True)

        if p.is_file():
            files = [p]
            folder = p.parent
            mode = "单个文件"
        elif p.is_dir():
            files = self._folder_files(p)
            folder = p
            if not files:
                msg = f"文件夹里没有可上传的文件：{raw}"
                self._log("ERROR", f"第 {idx} 步 · 上传失败：{msg}")
                self._event("action_upload_fail", msg, extra={"folder": raw})
                return StepResult(False, msg, need_choice=True)
            mode = "一次上传全部文件" if upload_all else "每轮按顺序上传 1 个文件"
        else:
            msg = f"上传路径既不是文件也不是文件夹：{raw}"
            self._log("ERROR", f"第 {idx} 步 · 上传失败：{msg}")
            self._event("action_upload_fail", msg, extra={"file_path": raw})
            return StepResult(False, msg, need_choice=True)

        self._event("action_upload_start",
                    f"第 {idx} 步 · 开始上传（{mode}）：{folder}｜文件夹共 {len(files)} 个文件｜第 {self.loop_i} 轮",
                    extra={"folder": str(folder), "files": [f.name for f in files],
                           "count": len(files), "mode": mode, "upload_all": upload_all,
                           "loop": self.loop_i})

        if upload_all:
            names = []
            for seq, f in enumerate(files, start=1):
                if self.stop_cb():
                    self._log("WARN", f"第 {idx} 步 · 用户请求停止，本次已上传 {len(names)}/{len(files)} 个文件")
                    return StepResult(True, f"用户请求停止，已上传 {len(names)} 个文件")
                # 第 2 个起，如果本步配置了点击位置，重新点击上传按钮打开选择窗口
                if seq > 1 and str(step.get("template", "")).strip():
                    self._log("DEBUG", f"第 {idx} 步 · 重新点击上传按钮以打开第 {seq} 个文件的选择窗口")
                    cr = self._click_image(step, idx=idx)
                    if not cr.ok:
                        self._log("WARN", f"第 {idx} 步 · 重新点击上传按钮失败，继续尝试粘贴路径：{cr.message}")
                try:
                    r = self._paste_one_file(f, step, idx=idx, seq=seq, total=len(files), mode=mode)
                except Exception as e:
                    tb = traceback.format_exc()
                    self._log("ERROR", f"第 {idx} 步 · 上传第 {seq} 个文件异常：{friendly_error(e)}", detail=tb)
                    self._event("action_upload_fail", f"上传 {f.name} 异常：{friendly_error(e)}",
                                extra={"file_path": str(f)}, screenshot=self._shot(f"第{idx}步上传异常"))
                    return StepResult(False, f"上传 {f.name} 失败：{friendly_error(e)}", need_choice=True)
                if not r.ok:
                    return r
                names.append(f.name)
            return StepResult(True, f"已按序上传文件夹全部 {len(names)} 个文件：" + "、".join(names[:5])
                              + ("…" if len(names) > 5 else ""))

        # 逐个模式：按当前轮次取对应的一个文件，循环回到第 1 个
        pos = (max(1, self.loop_i) - 1) % len(files)
        f = files[pos]
        return self._paste_one_file(f, step, idx=idx, seq=pos + 1, total=len(files), mode=mode)

    def _press_key(self, step: dict) -> StepResult:
        key = str(step.get("key", "enter")).lower()
        self._log("DEBUG", f"按下按键：{key}")
        pyautogui.press(key)
        self._event("action_key", f"按下按键：{key}", extra={"key": key})
        return StepResult(True, f"已按键 {key}")

    def _wait(self, step: dict) -> StepResult:
        seconds = float(step.get("seconds", 2) or 0)
        self._log("DEBUG", f"等待 {seconds} 秒…")
        time.sleep(max(0, seconds))
        self._event("action_wait", f"等待 {seconds} 秒完成", extra={"seconds": seconds})
        return StepResult(True, f"等待 {seconds} 秒完成")
