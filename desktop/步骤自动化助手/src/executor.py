"""执行引擎：按步骤顺序执行屏幕自动化动作。

每一步都是「动作组合」，按固定顺序执行：
  鼠标动作（左键单击/左键双击/右键单击/仅移动不点击）
  → 输入文字 → 上传文件夹 → 按循环次数自动下移行（逐行复制/粘贴）→ 按键 → 等待
只执行该步骤里配置了内容的动作，没配的跳过。

全过程输出详细日志、结构化事件与屏幕截图证据，便于完整复盘「做了什么、
输入了什么、点了哪里、当时屏幕上是什么、为什么没点中」。
"""
from __future__ import annotations

import math
import os
import time
import traceback
from pathlib import Path

import pyautogui
import cv2
import numpy as np

from model import (friendly_error, get_click_action, CLICK_ACTIONS, CLICK_ACTION_SHORT,
                   DRAG_ACTIONS, WHEEL_ACTIONS, context_pad)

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


# Windows 标准「选择文件 / 打开」对话框标题关键词（仅匹配 #32770 类，避免误判普通窗口）
_FILE_DIALOG_TITLES = (
    "选择文件", "选择图片", "选择文档", "选择文件夹", "打开", "另存为",
    "Open", "Save As", "Select File", "Choose File",
)


def _find_file_dialog() -> tuple[int, str] | None:
    """查找当前屏幕上可见的系统「选择文件」对话框，返回 (hwnd, title)。"""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        found: list[tuple[int, str]] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, _lp):
            if not u32.IsWindowVisible(hwnd):
                return True
            buf = ctypes.create_unicode_buffer(512)
            u32.GetWindowTextW(hwnd, buf, 512)
            title = buf.value.strip()
            if not title:
                return True
            cls = ctypes.create_unicode_buffer(256)
            u32.GetClassNameW(hwnd, cls, 256)
            if cls.value == "#32770" and any(k.lower() in title.lower() for k in _FILE_DIALOG_TITLES):
                found.append((int(hwnd), title))
                return False  # 找到即停止枚举
            return True

        u32.EnumWindows(cb, 0)
        return found[0] if found else None
    except Exception:
        return None


def _wait_file_dialog(timeout: float = 6.0) -> tuple[int, str] | None:
    """等待「选择文件」窗口出现（点击上传按钮后可能有延迟）。"""
    deadline = time.perf_counter() + max(0.0, timeout)
    while True:
        dlg = _find_file_dialog()
        if dlg is not None:
            return dlg
        if time.perf_counter() >= deadline:
            return None
        time.sleep(0.15)


def _activate_dialog(hwnd: int) -> None:
    """把「选择文件」窗口切到前台，确保键盘操作落在它上面。"""
    try:
        import ctypes
        u32 = ctypes.windll.user32
        u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        u32.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(0.12)


def _dialog_filename_edit(hwnd: int) -> tuple[int, int] | None:
    """查找「选择文件」窗口里「文件名」输入框的中心屏幕坐标（不依赖界面语言）。"""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        edits: list[tuple[bool, int, int]] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(ch, _lp):
            cls = ctypes.create_unicode_buffer(128)
            u32.GetClassNameW(ch, cls, 128)
            if cls.value == "Edit":
                r = wintypes.RECT()
                u32.GetWindowRect(ch, ctypes.byref(r))
                w, h = r.right - r.left, r.bottom - r.top
                if w >= 80 and h >= 12:
                    parent = u32.GetParent(ch)
                    pcls = ctypes.create_unicode_buffer(128)
                    u32.GetClassNameW(parent, pcls, 128)
                    edits.append(("ComboBox" in pcls.value, r.left + w // 2, r.top + h // 2))
            return True

        u32.EnumChildWindows(hwnd, cb, 0)
        for in_combo, x, y in edits:
            if in_combo:
                return x, y
        return (edits[-1][1], edits[-1][2]) if edits else None
    except Exception:
        return None


def _dialog_file_list(hwnd: int) -> tuple[int, int, tuple[int, int, int, int]] | None:
    """返回「选择文件」窗口的文件列表 (句柄, 条目数, 屏幕矩形)，找不到返回 None。"""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        found: list[tuple[int, int, tuple[int, int, int, int]]] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(ch, _lp):
            cls = ctypes.create_unicode_buffer(128)
            u32.GetClassNameW(ch, cls, 128)
            if cls.value == "SysListView32":
                count = int(u32.SendMessageW(ch, 0x1004, 0, 0))  # LVM_GETITEMCOUNT
                if count > 0:
                    r = wintypes.RECT()
                    if u32.GetWindowRect(ch, ctypes.byref(r)):
                        found.append((int(ch), count, (r.left, r.top, r.right, r.bottom)))
            return True

        u32.EnumChildWindows(hwnd, cb, 0)
        return found[0] if found else None
    except Exception:
        return None


def _dialog_selected_count(list_hwnd: int) -> int:
    """读取文件列表中已选中条目数（LVM_GETSELECTEDCOUNT）。"""
    try:
        return int(ctypes.windll.user32.SendMessageW(list_hwnd, 0x100B, 0, 0))
    except Exception:
        return -1


def _safe_crop(bgr: np.ndarray, x: int, y: int, w: int, h: int) -> np.ndarray:
    """从图中取指定大小区域，越界部分用边缘复制补齐，保证返回 (h, w, 3)。"""
    sh, sw = bgr.shape[:2]
    if w <= 0 or h <= 0:
        return np.zeros((1, 1, 3), dtype=np.uint8)
    x0, y0 = int(x), int(y)
    x1, y1 = x0 + w, y0 + h
    if x0 >= 0 and y0 >= 0 and x1 <= sw and y1 <= sh:
        return bgr[y0:y1, x0:x1]
    sx0, sy0 = max(0, x0), max(0, y0)
    sx1, sy1 = min(sw, x1), min(sh, y1)
    sub = bgr[sy0:sy1, sx0:sx1] if sx1 > sx0 and sy1 > sy0 else bgr[0:1, 0:1]
    return cv2.copyMakeBorder(sub, sy0 - y0, y1 - sy1, sx0 - x0, x1 - sx1,
                              cv2.BORDER_REPLICATE)


def _corr(a: np.ndarray, b: np.ndarray) -> float | None:
    """同尺寸图像的归一化相关系数；纯色无信息时返回 None。"""
    if a is None or b is None or a.shape != b.shape or a.shape[0] < 4 or a.shape[1] < 4:
        return None
    if float(a.std()) < 1.0 or float(b.std()) < 1.0:
        return None
    return float(cv2.matchTemplate(b, a, cv2.TM_CCOEFF_NORMED)[0, 0])


def _ring_stats(ctx_a: np.ndarray, ctx_b: np.ndarray, pad_s: int,
                nw: int, nh: int, ring: int) -> tuple[float, float, list[float], list[float], float] | None:
    """只比对紧贴框选区域四周的一圈像素（排除模板自身）。

    返回 (相关系数, 明显差异像素占比, 四边原始差异占比, 四边色偏补偿后差异占比, 总补偿后差异占比)。
    相邻图标/文字的颜色差异往往只占外圈一小块；而录制/回放时同一按钮的悬停或窗口激活态
    配色可能整体变亮/变暗（如暗红→亮红），四边均匀色差会让原始差异占比虚高，
    逐边扣除中位色偏后的结构差异可把这两种情况区分开。
    """
    ch, cw = ctx_a.shape[:2]
    if pad_s < 2 or ring < 2 or cw < nw + 2 * ring or ch < nh + 2 * ring:
        return None
    sides = (
        (slice(pad_s - ring, pad_s), slice(pad_s, pad_s + nw)),
        (slice(pad_s + nh, pad_s + nh + ring), slice(pad_s, pad_s + nw)),
        (slice(pad_s, pad_s + nh), slice(pad_s - ring, pad_s)),
        (slice(pad_s, pad_s + nh), slice(pad_s + nw, pad_s + nw + ring)),
    )
    side_bad: list[float] = []
    side_comp: list[float] = []
    comp_bad_cnt = 0
    comp_total = 0
    for sl in sides:
        a = ctx_a[sl].astype(np.float32)
        b = ctx_b[sl].astype(np.float32)
        d_raw = np.abs(a - b).max(axis=2)
        side_bad.append(float(np.mean(d_raw > 45)))
        delta = np.median((b - a).reshape(-1, 3), axis=0)
        b_comp = np.clip(b - delta, 0, 255)
        bad_cnt = int(np.sum(np.abs(a - b_comp).max(axis=2) > 45))
        side_comp.append(bad_cnt / max(1, a.shape[0] * a.shape[1]))
        comp_bad_cnt += bad_cnt
        comp_total += a.shape[0] * a.shape[1]
    a = np.concatenate([ctx_a[sl].ravel() for sl in sides]).astype(np.float32)
    b = np.concatenate([ctx_b[sl].ravel() for sl in sides]).astype(np.float32)
    if len(a) < 16 or a.std() < 1.0 or b.std() < 1.0:
        return None
    corr = float(np.corrcoef(a, b)[0, 1])
    bad_ratio = float(np.mean(np.abs(a - b).reshape(-1, 3).max(axis=1) > 45))
    return corr, bad_ratio, side_bad, side_comp, (comp_bad_cnt / max(1, comp_total))


def _orb_similarity(a: np.ndarray, b: np.ndarray) -> float | None:
    """ORB 局部特征点匹配比例，作为「是不是同一个物体」的独立图像证据。"""
    try:
        orb = cv2.ORB_create(nfeatures=250)
        ka, da = orb.detectAndCompute(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), None)
        kb, db = orb.detectAndCompute(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), None)
        if da is None or db is None or len(ka) < 4 or len(kb) < 4:
            return None
        matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
        good = [m for m, n in matches if m.distance < 0.75 * n.distance]
        return min(1.0, len(good) / max(1, min(len(ka), len(kb))))
    except Exception:
        return None


def _imread_unicode(path: Path) -> np.ndarray | None:
    """支持中文路径的图片读取（cv2.imread 在 Windows 下无法读 Unicode 路径）。"""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _flat_template_info(tpl: np.ndarray) -> tuple[bool, float, float]:
    """判断模板是否为低信息量纯色/平滑背景（如点击空白处收起下拉框）。

    这类模板没有图标/文字等可辨识特征，用模板匹配找位置会漂移到别的深色块，
    周围动态内容（搜索建议、新闻轮播）变化还会让上下文相关性骤降而误拦点击。
    应改用「录制落点比例定位 + 落点背景色 + 同场景结构校验」。
    """
    try:
        gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY)
        gstd, cstd = float(gray.std()), float(tpl.std())
        eratio = float(np.mean(cv2.Canny(gray, 50, 150) > 0))
        return (gstd < 6.0 and cstd < 12.0 and eratio < 0.002), gstd, eratio
    except Exception:
        return False, 0.0, 1.0


def _uniform_tint_ok(ring_bad, ring_bad_max, ring_score, ring_min, ctx_ok, anchor_ok,
                     tpl_score, score_min, comp_bad, side_bad, side_comp) -> bool:
    """判定「紧邻外圈差异」是否只是同一按钮的悬停/激活态配色变化。

    同一按钮在录制/回放时配色整体变亮/变暗，会让原始坏点占比虚高；
    但只要外圈相关系数高、扣除逐边中位色偏后结构一致，且模板/上下文/落点均通过，
    就应视为同一目标放行。按钮上/外侧常紧邻不变色的白色页面背景，
    因此不能要求四边全部变色：至少 2 边明显色差、至少 3 边补偿后结构一致即可。
    """
    return bool(
        ring_bad is not None and ring_bad > ring_bad_max
        and ring_score is not None and ring_score >= max(ring_min, 0.85)
        and ctx_ok and anchor_ok and tpl_score >= score_min
        and comp_bad is not None and comp_bad <= 0.18
        and side_bad and sum(1 for b in side_bad if b >= 0.45) >= 2
        and side_comp and sum(1 for b in side_comp if b <= 0.08) >= 3
    )


class StepResult:
    def __init__(self, ok: bool, message: str = "", need_choice: bool = False):
        self.ok = ok
        self.message = message
        self.need_choice = need_choice


class Executor:
    def __init__(self, task_dir: Path, log_cb=None, stop_cb=None, on_failure=None,
                 logger=None, input_overrides: dict | None = None,
                 auto_skip_on_fail: bool = False):
        self.task_dir = Path(task_dir)
        self.log_cb = log_cb or (lambda level, msg, detail=None: None)
        self.stop_cb = stop_cb or (lambda: False)
        self.on_failure = on_failure or (lambda idx, step, err: "stop")
        self.auto_skip_on_fail = bool(auto_skip_on_fail)
        self.logger = logger
        self.input_overrides: dict[int, dict[int, str]] = {}
        for loop_no, mapping in (input_overrides or {}).items():
            try:
                ln = int(loop_no)
                self.input_overrides[ln] = {
                    int(step_no): str(v) for step_no, v in mapping.items()
                    if str(v if v is not None else "").strip()
                }
            except (TypeError, ValueError):
                continue
        self.loop_i = 0
        self.step_idx = 0

    LOOP_POSITION_KEYS = (
        "template", "capture_full", "capture_marked", "capture_orig",
        "capture_box", "capture_image_size", "recorded_anchor",
        "click_rx", "click_ry",
    )

    def _step_for_loop(self, loop_i: int, idx: int, step: dict) -> dict:
        """按导入的输入表覆盖当前轮输入文字；按「多轮点击位置」覆盖当前轮鼠标目标。"""
        effective = step
        ov = self.input_overrides
        if ov:
            keys = sorted(ov)
            row_key = loop_i if loop_i in ov else keys[(loop_i - 1) % len(keys)]
            text = ov.get(row_key, {}).get(idx)
            if text is not None and str(text).strip():
                effective = dict(effective)
                effective["text"] = str(text)
                self._log("INFO", f"第 {loop_i} 轮 · 第 {idx} 步 · 输入内容来自导入表格（第 {row_key} 轮行）：{text!r}")
                self._event("input_override",
                            f"第 {loop_i} 轮 · 第 {idx} 步 · 按导入表格输入：{text!r}",
                            extra={"loop": loop_i, "sheet_row": row_key, "step": idx, "text": text})

        positions = step.get("loop_positions") or {}
        if isinstance(positions, dict):
            nums = sorted(int(k) for k in positions
                          if str(k).isdigit() and int(k) > 0
                          and isinstance(positions[k], dict) and positions[k].get("template"))
            pos = positions.get(str(loop_i)) or positions.get(loop_i)
            used_no = loop_i
            # 与输入表格一致：设置了 N 个位置，第 N+1 轮回到第 1 个位置循环使用
            if not isinstance(pos, dict) and nums and loop_i > max(nums):
                used_no = nums[(loop_i - 1) % len(nums)]
                pos = positions.get(str(used_no))
            if isinstance(pos, dict) and pos:
                effective = dict(effective)
                effective.pop("loop_positions", None)
                applied = []
                for k in self.LOOP_POSITION_KEYS:
                    v = pos.get(k)
                    if v not in (None, "", []):
                        effective[k] = v
                        applied.append(k)
                if applied:
                    self._log("INFO",
                              f"第 {loop_i} 轮 · 第 {idx} 步 · 使用第 {used_no} 次循环设置的点击位置"
                              f"{'（循环回用）' if used_no != loop_i else ''}："
                              f"{effective.get('template') or '沿用默认模板、仅更换落点'}"
                              f"（落点 {effective.get('click_rx')}, {effective.get('click_ry')}）")
                    self._event("loop_position_override",
                                f"第 {loop_i} 轮 · 第 {idx} 步 · 使用第 {used_no} 次循环点击位置："
                                f"{effective.get('template') or '仅更换落点'}",
                                extra={"loop": loop_i, "step": idx, "position_loop": used_no,
                                       "wrapped": used_no != loop_i,
                                       "template": effective.get("template", ""),
                                       "click_rx": effective.get("click_rx"),
                                       "click_ry": effective.get("click_ry"),
                                       "fields": applied})
        elif isinstance(effective, dict) and "loop_positions" in effective:
            effective = dict(effective)
            effective.pop("loop_positions", None)
        if idx in getattr(self, "_paste_row_disabled", ()) and effective.get("paste_row_auto"):
            effective = dict(effective)
            effective["paste_row_auto"] = False
        return effective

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

    def _shot(self, tag, mark_xy=None, mark_extra_xy=None):
        if self.logger is not None and hasattr(self.logger, "save_screen"):
            return self.logger.save_screen(tag, mark_xy=mark_xy, mark_extra_xy=mark_extra_xy)
        return None

    def resolve_template(self, rel: str) -> Path:
        """把模板相对路径解析为实际路径。"""
        p = Path(rel)
        if p.is_absolute():
            return p
        return self.task_dir / p

    @staticmethod
    def _looks_like_menu_item(parent: dict, nxt: dict) -> bool:
        """判断 nxt 是否是紧随右键单击之后的「右键菜单项点击」步骤。"""
        if not str(nxt.get("template", "")).strip():
            return False
        if get_click_action(nxt) != "left_click":
            return False
        if (str(nxt.get("text", "")).strip() or str(nxt.get("key", "")).strip()
                or str(nxt.get("file_path", "")).strip()
                or nxt.get("input_from_clipboard")
                or nxt.get("paste_row_auto") or nxt.get("copy_row_auto")
                or float(nxt.get("seconds", 0) or 0) > 0):
            return False
        pa, na = parent.get("recorded_anchor") or [], nxt.get("recorded_anchor") or []
        if len(pa) >= 2 and len(na) >= 2:
            dx, dy = float(na[0]) - float(pa[0]), float(na[1]) - float(pa[1])
            # 菜单一般在右键点右下方，且距离不远；明显跨窗口/跨区域的点击不视为菜单项
            if not (0 <= dx <= 700 and -80 <= dy <= 900):
                return False
        return True

    def _learn_row_copy_input(self, steps: list, copy_menu_idx: int) -> None:
        """第 1 轮逐行复制后，识别「录制时把复制名称填进搜索框」的输入步骤。

        判定：剪贴板当前文本（去除单元格换行与首尾空白）与后续某输入步骤的固定文字一致。
        命中后记入 _clipboard_input_idxs，第 2 轮起自动改用最近复制的内容，
        无需用户手动逐条勾选「用最近复制的内容」。
        """
        try:
            import pyperclip
            copied = (pyperclip.paste() or "").strip()
        except Exception:
            copied = ""
        if not copied:
            return
        self._row_copy_first_text = copied
        self._last_copied_text = copied
        for j in range(copy_menu_idx + 1, len(steps) + 1):
            sj = steps[j - 1]
            txt = str(sj.get("text", "")).strip()
            if (txt and txt == copied and not sj.get("input_from_clipboard")
                    and not sj.get("paste_row_auto") and not sj.get("copy_row_auto")):
                self._clipboard_input_idxs.add(j)
                msg = (f"第 {j} 步输入文字 {txt!r} 与第 {copy_menu_idx} 步逐行复制的起始行一致；"
                       f"第 2 轮起自动改用最近复制的内容，逐行搜索对应名称")
                self._log("INFO", msg)
                self._event("auto_clipboard_input_learned", msg,
                            extra={"step": j, "copy_menu_step": copy_menu_idx,
                                   "recorded_text": txt})

    def _sheet_grid_lines(self, screen_bgr: np.ndarray,
                          anchor_xy: tuple[float, float],
                          sx: float, sy: float) -> tuple[list[int], float | None]:
        """检测表格空白列的水平网格线（屏幕绝对 y）并推算行高。

        返回 (lines, row_h)；lines 覆盖当前可见数据区，可用于判断表格底部边界，
        避免逐行下移时误点到 Sheet1/Sheet2 标签栏与任务栏。
        """
        h, w = screen_bgr.shape[:2]
        ex, ey = anchor_xy
        # 取目标列左侧的空白列带（避开数据文字与右键菜单），用中位灰度提取水平网格线
        x0 = max(0, int(ex - 650 * sx))
        x1 = min(w, max(x0 + 60, int(ex - 350 * sx)))
        y0 = max(0, int(ey - 280 * sy))
        y1 = max(y0 + 160, h - int(240 * sy))
        if x1 - x0 < 40 or y1 - y0 < 120:
            return [], None
        band = screen_bgr[y0:y1, x0:x1]
        prof = np.median(band.mean(axis=2), axis=1).astype(float)
        dips = [i for i in range(2, len(prof) - 2)
                if prof[i] < prof[i - 1] - 3 and prof[i] < prof[i + 1] - 3 and prof[i] < 248]
        lines: list[int] = []
        for d in dips:
            if not lines or d - lines[-1] > 4:
                lines.append(d)
        lo, hi = 20 * sy, 160 * sy
        diffs = [lines[j + 1] - lines[j] for j in range(len(lines) - 1)
                 if lo <= lines[j + 1] - lines[j] <= hi]
        val = None
        if len(diffs) >= 3:
            # 取出现最集中的周期（允许 ±2px 抖动），排除偶发文字/分隔线干扰
            buckets: dict[int, list[int]] = {}
            for d in diffs:
                b = int(round(d / 4.0) * 4)
                buckets.setdefault(b, []).append(d)
            best_b = max(buckets, key=lambda b: len(buckets[b]))
            val = float(np.median(buckets[best_b])) / sy
            # 若部分网格线漏检导致周期翻倍（如 160=2 行），折半校正
            for _ in range(3):
                if val >= 36 and sum(1 for d in diffs if abs(d / sy - 2 * val) <= 6) >= 2:
                    val /= 2.0
                else:
                    break
            if val < 16 or val > 200:
                val = None
        return [y0 + d for d in lines], val

    @staticmethod
    def _com_sheet():
        """连接当前前台 Excel/WPS 表格的 COM 实例（绝不启动新进程）。

        v0.0.66 根因修复：靠网格线像素周期猜行高、数竖线猜列号，在视图滚动、
        整列选中、非表格前景时都会算错（B 列被算成偏移 3/5、行高 48.5px、
        活动单元格误认到底部标签栏 1496px）。直接向表格编辑器查询真实单元格
        地址与屏幕矩形，行列与落点 100% 精确。
        """
        try:
            import ctypes
            u = ctypes.windll.user32
            fg = u.GetForegroundWindow()
            # comtypes 已随主程序打包（无需额外 pywin32 依赖）；兼容 win32com 环境
            try:
                import comtypes.client as cc
            except Exception:
                import win32com.client as cc
            for prog in ("Excel.Application", "Ket.Application", "et.Application"):
                try:
                    app = cc.GetActiveObject(prog)
                    hwnd = int(app.ActiveWindow.Hwnd)
                    h = fg
                    for _ in range(8):
                        if h == hwnd:
                            return app
                        h = u.GetParent(h)
                        if not h:
                            break
                except Exception:
                    continue
        except Exception:
            pass
        return None

    @staticmethod
    def _com_grid_origin(app) -> tuple[float, float, float]:
        """返回表格数据区左上角物理屏幕坐标 (ox, oy) 与 point→物理像素系数。"""
        import ctypes
        win = app.ActiveWindow
        u = ctypes.windll.user32
        ox = float(win.PointsToScreenPixelsX(0))
        oy = float(win.PointsToScreenPixelsY(0))
        sw, sh = pyautogui.size()
        if not (0 <= ox < sw and 0 <= oy < sh):
            return 0.0, 0.0, 0.0
        try:
            dpi = float(u.GetDpiForSystem()) / 96.0
        except Exception:
            dpi = 1.0
        return ox, oy, (96.0 / 72.0) * max(1.0, dpi)

    @classmethod
    def _com_cell_at_xy(cls, app, x: float, y: float) -> dict | None:
        """由物理屏幕坐标反查所在单元格 (row, col) 与屏幕矩形。"""
        try:
            win, ws = app.ActiveWindow, app.ActiveSheet
            ox, oy, pt2px = cls._com_grid_origin(app)
            if pt2px <= 0:
                return None
            vr = win.VisibleRange
            r0, c0 = max(1, int(vr.Row)), max(1, int(vr.Column))
            col, acc_x, c_left, c_w = 1, ox, None, 0.0
            while col <= 64:
                w = float(ws.Columns(col).Width) * pt2px
                if w <= 0:
                    break
                if x < acc_x + w:
                    c_left, c_w = acc_x, w
                    break
                acc_x += w
                col += 1
            row, acc_y, r_top, r_h = r0, oy, None, 0.0
            while row <= r0 + 200:
                h = float(ws.Rows(row).RowHeight) * pt2px
                if h <= 0:
                    break
                if y < acc_y + h:
                    r_top, r_h = acc_y, h
                    break
                acc_y += h
                row += 1
            if c_left is None or r_top is None:
                return None
            return {"row": row, "col": col, "left": c_left, "top": r_top,
                    "width": c_w, "height": r_h}
        except Exception:
            return None

    @classmethod
    def _com_cell_screen_rect(cls, app, row: int, col: int) -> tuple[float, float, float, float] | None:
        """返回指定单元格在物理屏幕上的 (left, top, width, height)。"""
        try:
            win, ws = app.ActiveWindow, app.ActiveSheet
            ox, oy, pt2px = cls._com_grid_origin(app)
            if pt2px <= 0:
                return None
            origin = win.VisibleRange.Cells(1, 1)
            cell = ws.Cells(int(row), int(col))
            left = ox + (float(cell.Left) - float(origin.Left)) * pt2px
            top = oy + (float(cell.Top) - float(origin.Top)) * pt2px
            w = float(cell.Width) * pt2px
            h = float(cell.Height) * pt2px
            if w <= 0 or h <= 0:
                return None
            return left, top, w, h
        except Exception:
            return None

    def _com_nav_cell(self, step: dict, idx: int, ex: float, ey: float,
                      shift_rows: int, right_click: bool) -> dict | None:
        """用 COM 精确选中本轮目标格并给出真实落点；失败返回 None 让键盘导航兜底。"""
        try:
            return self._com_nav_cell_inner(step, idx, ex, ey, shift_rows, right_click)
        except Exception:
            return None

    def _com_nav_cell_inner(self, step: dict, idx: int, ex: float, ey: float,
                            shift_rows: int, right_click: bool) -> dict | None:
        app = self._com_sheet()
        if app is None:
            return None
        cache = getattr(self, "_com_cell_cache", None)
        if cache is None:
            cache = {}
            self._com_cell_cache = cache
        base = cache.get(idx)
        if base is None:
            info = self._com_cell_at_xy(app, ex, ey)
            if info is None:
                return None
            # 只在第 1 轮（视图尚未被逐行下移）学习录制落点对应的基准单元格
            if self.loop_i != 1:
                return None
            base = {"row": info["row"], "col": info["col"],
                    "off_x": max(0.15, min(0.85, (ex - info["left"]) / info["width"])),
                    "off_y": max(0.15, min(0.85, (ey - info["top"]) / info["height"]))}
            cache[idx] = base
        target_row = int(base["row"]) + int(shift_rows)
        target_col = int(base["col"])
        app.ActiveSheet.Cells(target_row, target_col).Select()
        time.sleep(0.10)
        ac = app.ActiveCell
        if int(ac.Row) != target_row or int(ac.Column) != target_col:
            return None
        rect = self._com_cell_screen_rect(app, target_row, target_col)
        if rect is None:
            return None
        left, top, w, h = rect
        tx = left + base["off_x"] * w
        ty = top + base["off_y"] * h
        sw, sh = pyautogui.size()
        if not (4 <= tx < sw - 4 and 4 <= ty < sh - 4):
            return None
        addr = ac.Address() if callable(ac.Address) else str(ac.Address)
        msg = (f"第 {idx} 步 · 第 {self.loop_i} 轮目标第 {target_row} 行 "
               f"({app.ActiveSheet.Name}!{str(addr).replace('$', '')})："
               f"COM 精确选中并定位到 ({tx:.0f},{ty:.0f})，不再靠像素猜行列")
        self._log("INFO", msg)
        self._event("sheet_com_nav", msg,
                    extra={"step": idx, "loop": self.loop_i, "cell": str(addr),
                           "row": target_row, "col": target_col,
                           "shift_rows": int(shift_rows), "xy": [round(tx), round(ty)]})
        return {"tx": tx, "ty": ty, "shift_y": ty - ey, "row_h": h}

    @staticmethod
    def _ensure_sheet_foreground() -> bool:
        """逐行表格步骤前确保 Excel/WPS 在前台，避免把钉钉/浏览器画面当表格识图。"""
        if Executor._is_sheet_foreground():
            return True
        try:
            import ctypes
            import ctypes.wintypes as w
            u = ctypes.windll.user32
            targets = []
            def _cb(hwnd, lp):
                if u.IsWindowVisible(hwnd):
                    cn = ctypes.create_unicode_buffer(256)
                    u.GetClassNameW(hwnd, cn, 256)
                    n = u.GetWindowTextLengthW(hwnd)
                    tb = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(hwnd, tb, n + 1)
                    if cn.value == "XLMAIN" or any(
                            ext in tb.value.lower() for ext in (".xlsx", ".xls", ".et", ".csv")):
                        targets.append(hwnd)
                return True
            u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)(_cb), 0)
            for h in targets:
                u.ShowWindow(h, 9)
                u.SetForegroundWindow(h)
                time.sleep(0.15)
                if Executor._is_sheet_foreground():
                    return True
        except Exception:
            pass
        return False

    @staticmethod
    def _is_sheet_foreground() -> bool:
        """前台窗口是否为 Excel/WPS 表格（避免把钉钉/浏览器画面误当表格缓存行高）。"""
        try:
            import ctypes
            import ctypes.wintypes as w
            u = ctypes.windll.user32
            h = u.GetForegroundWindow()
            n = u.GetWindowTextLengthW(h)
            tb = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, tb, n + 1)
            cb = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(h, cb, 256)
            title = tb.value.lower()
            return (cb.value == "XLMAIN" or cb.value.startswith("XL")
                    or any(ext in title for ext in (".xlsx", ".xls", ".et", ".csv", "wps", "表格")))
        except Exception:
            return False

    def _sheet_row_height(self, screen_bgr: np.ndarray,
                          anchor_xy: tuple[float, float],
                          sx: float, sy: float) -> float | None:
        """从表格空白列的水平网格线周期推算当前行高（单位：当前屏幕像素）。

        Shift+F10 的键盘菜单位置与鼠标右键菜单不一致，需改用真实鼠标右键；
        逐行下移时只要知道行高，就能把录制落点按轮次平移到目标格再右键。
        只在表格前台时缓存，避免钉钉/浏览器画面的伪周期污染后续轮次。
        """
        if not hasattr(self, "_row_height_cache"):
            self._row_height_cache = {}
        key = (screen_bgr.shape[1], screen_bgr.shape[0], round(sx, 3), round(sy, 3))
        if key in self._row_height_cache:
            return self._row_height_cache[key]
        if not self._is_sheet_foreground():
            # 前台是钉钉/浏览器时不测行高，直接复用之前在表格前台缓存的可靠值
            return None
        _, val = self._sheet_grid_lines(screen_bgr, anchor_xy, sx, sy)
        if val is not None:
            self._row_height_cache[key] = val
        return val

    @staticmethod
    def _measure_view_rows(base_bgr: np.ndarray, cur_bgr: np.ndarray,
                           ex: float, ey: float, row_h: float,
                           max_rows: int = 24) -> tuple[int, float]:
        """实测表格视图相对基准帧已向下滚动了几行（不再假定「滚轮 1 格 = 3 行」）。

        WPS/Excel 的每格滚动行数取决于系统鼠标设置，滚轮还可能因焦点不在表格
        而完全无效；硬编码 3 行会让落点整体回跳 3 行，表现为「循环到下面又去
        复制上面几行」。做法：取表格内容带，用半行步长做垂直平移比较，误差最小
        的位移即真实滚动行数。返回 (rows, err)，err 过大表示画面不是纯滚动。
        """
        h, w = base_bgr.shape[:2]
        x0, x1 = max(0, int(ex - 260)), min(w, int(ex + 520))
        # 只取表格数据带，避开上方固定的功能区与名称框（它们不会随表格滚动）
        y0, y1 = max(0, int(ey - 0.5 * row_h)), min(h, int(ey + 9 * row_h))
        if x1 - x0 < 80 or y1 - y0 < 160:
            return 0, 999.0

        def band(img: np.ndarray) -> np.ndarray:
            b = img[y0:y1, x0:x1]
            b = cv2.resize(b, (max(16, (x1 - x0) // 6), max(16, (y1 - y0) // 6)),
                           interpolation=cv2.INTER_AREA)
            g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float32)
            return cv2.GaussianBlur(g, (5, 5), 0)

        b0, b1 = band(base_bgr), band(cur_bgr)
        hh = b0.shape[0]
        step = max(1.0, row_h / 6 / 2)  # 缩放后的「半行」步长
        best_k, best_err = 0, float("inf")
        for k in range(0, min(max_rows * 2, int((hh - 12) / step)) + 1):
            s = int(round(k * step))
            if s >= hh - 12:
                break
            # 向下滚动 k/2 行后，当前画面 y 处显示的是基准画面 y+s 处的内容
            err = float(np.abs(b0[s:] - b1[:hh - s]).mean())
            if err < best_err:
                best_err, best_k = err, k
        return int(round(best_k / 2.0)), best_err

    @staticmethod
    def _sheet_col_index(screen_bgr: np.ndarray, ex: float, ey: float,
                         sx: float, sy: float, row_h: float) -> int:
        """检测录制落点所在列相对 A 列的偏移（A=0, B=1, C=2…）。

        用表格数据带的垂直网格线 + 行号栏深色边界定位列边界，供 Ctrl+Home 后
        按右方向键精确回到同一列，不再依赖鼠标像素横坐标推算列号。
        """
        h, w = screen_bgr.shape[:2]
        y0 = max(0, int(ey - 0.5 * row_h))
        y1 = min(h, int(ey + 4 * row_h))
        if y1 - y0 < 60 or w < 80:
            return 0
        prof = np.median(screen_bgr[y0:y1].mean(axis=2), axis=0)
        dips = [x for x in range(2, w - 2)
                if prof[x] < prof[x - 1] - 3 and prof[x] < prof[x + 1] - 3 and prof[x] < 248]
        xs: list[int] = []
        for d in dips:
            if not xs or d - xs[-1] > 4:
                xs.append(d)
        # 行号栏是深色竖条，其右侧第一列起点为明显的「暗→亮」跳变
        jumps = [x for x in range(3, min(w - 1, 320))
                 if prof[x] > 200 and prof[x - 3] < 150]
        starts = ([jumps[0]] if jumps else []) + xs
        left = [x for x in starts if x <= ex + 2]
        return max(0, len(left) - 1)

    @staticmethod
    def _active_cell_y(screen_bgr: np.ndarray, ex: float, ey: float,
                       row_h: float, expected_y: float | None = None
                       ) -> tuple[float, float] | None:
        """识别当前活动单元格的上下边框，返回中心 y 与实测行高。

        键盘精确导航后用本函数找到活动单元格中心，再在该处真实右键单击，
        使右键菜单位置与录制一致，且不受表格是否已滚动影响。

        真机实测（v0.0.62）：上一轮复制后 Excel 会留下绿色复制虚线框，
        它与新选中格边框同色，若取「第一对」会把旧复制框误认为新活动格，
        导致第 2 轮重复复制 B1、第 3 轮点错行。改为收集所有合法边框对，
        按本轮目标行 expected_y 就近选择（无期望值时取最下方的一对，
        因为 ↓ 导航的活动格总在旧复制框下方）。
        """
        h, w = screen_bgr.shape[:2]
        band_w = max(60, int(1.5 * row_h))
        x0, x1 = max(0, int(ex - band_w)), min(w, int(ex + band_w))
        if x1 - x0 < 40:
            return None
        b, g, r = cv2.split(screen_bgr[:, x0:x1].astype(np.int16))
        # WPS/Excel 选中框通常为蓝/绿色，复制虚线框为深绿 (33,115,70)
        profiles = (
            (((g - r > 35) & (g - b > 25)).mean(axis=1), 0.35),
            (((b - r > 60) & (b - g > 20)).mean(axis=1), 0.45),
        )
        y_lo = max(0, int(ey - 3 * row_h))
        pairs: list[tuple[float, float]] = []
        for prof, thresh in profiles:
            ys = [y for y in range(y_lo, h) if prof[y] > thresh]
            clusters: list[list[int]] = []
            for y in ys:
                if not clusters or y - clusters[-1][-1] > 2:
                    clusters.append([y])
                else:
                    clusters[-1].append(y)
            bs = [(c[0], c[-1]) for c in clusters]
            for i in range(len(bs) - 1):
                top, bot = bs[i][1], bs[i + 1][0]
                ch = bot - top
                if 0.55 * row_h <= ch <= 2.2 * row_h:
                    pairs.append(((top + bot) / 2.0, float(ch)))
        if not pairs:
            return None
        if expected_y is None:
            return max(pairs, key=lambda p: p[0])
        return min(pairs, key=lambda p: (abs(p[0] - expected_y), -p[0]))

    def _shifted_cell_click(self, step: dict, idx: int, shift_y: float,
                            right_click: bool, shift_rows: int = 0,
                            row_h: float = 0.0,
                            force_nav: bool = False) -> StepResult:
        """按表格行高把录制落点平移到本轮目标格，超出一屏时自动滚动表格，再真实左/右键单击。

        force_nav=True 时即使第 1 轮（shift_rows=0）也走键盘归零导航，
        消除 Ctrl+A 等按键引起的表格视图滚动漂移。
        """
        ap = self._recorded_anchor_point(step)
        if ap is None:
            return StepResult(False, "录制落点缺失，无法按行高定位目标格", need_choice=True)
        cx, cy, iw, ih = ap
        sw, sh = pyautogui.size()
        sx, sy = sw / iw, sh / ih
        ex, ey = cx * sx, cy * sy
        tx, ty = ex, ey + shift_y
        scroll_clicks = 0
        # v0.0.66：优先用 Excel/WPS COM 直接定位真实单元格（行列与屏幕矩形都来自编辑器本身），
        # 彻底消除像素周期猜行高/列偏移在视图滚动、Ctrl+A 选整列、非表格前景时的错行。
        com_done = False
        if force_nav:
            com = self._com_nav_cell(step, idx, ex, ey, shift_rows, right_click)
            if com is not None:
                tx, ty, shift_y, row_h = com["tx"], com["ty"], com["shift_y"], com["row_h"]
                com_done = True
            else:
                # 无 COM 时先确保表格在前台、清掉可能污染的像素缓存，再做键盘精确导航
                self._ensure_sheet_foreground()
                self._row_height_cache = {}
                self._row_scroll_cache = None
        # 逐行下移不能把 y 无限加到标签栏/任务栏；同轮「复制起点」与「粘贴起点」
        # 必须共享同一份视图滚动状态，否则两边行号错位，表现为「到下面又去复制上面的」。
        # 安全底再预留 3 行给右键菜单，保证菜单始终朝下弹出（与录制菜单位置一致）。
        if (not com_done) and (shift_rows > 0 or force_nav) and row_h > 0:
            try:
                shot = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                grid_ys, det_h = self._sheet_grid_lines(shot, (ex, ey), sx, sy)
            except Exception:
                grid_ys, det_h = [], None
            row_h = det_h or row_h
            # 功能区里也可能有几条横线被误判成网格线；没有稳定周期就当作检测失败，
            # 用屏幕尺寸兜底，避免把安全底算得比录制落点还低、把目标行夹到错行。
            if det_h is None or len(grid_ys) < 5:
                grid_ys = []
            grid_bottom = (grid_ys[-1] - 1.5 * row_h) if grid_ys else (sh - 320 * sy)
            safe_bottom = max(ey + 4 * row_h,
                              min(sh - 280 * sy, grid_bottom))
            menu_room = 3 * row_h
            scroll_limit = safe_bottom - menu_room
            cache_key = (self.loop_i,)
            cached = getattr(self, "_row_scroll_cache", None)
            if not cached or cached.get("key") != cache_key:
                view_rows = 0
                scroll_clicks = 0
                key_presses = 0
                measured_err = 0.0
                nav_ok = False
                # v0.0.62 根因修复：旧版靠滚轮/像素平移把目标行「拉回录制落点附近」，
                # 一旦滚轮无效或 _measure_view_rows 误差超阈，view_rows 恒为 0，
                # row_offset=(shift_rows-0)*row_h 会被夹到 scroll_limit-ey（约 632px≈8 行），
                # 于是第 9 轮起每轮都点同一格 B9、反复复制同一个名称。
                # 现改为键盘精确导航：点回本列 → Esc 清复制虚线 → Ctrl+Home 归零 →
                # →×列偏移 → ↓×目标行 → 抓屏识别活动单元格边框中心 → 在该处真实右键。
                # 行数由编辑器本身保证（不依赖滚轮、不依赖画面滚动测量、不会撞到底部夹死）。
                try:
                    self._ensure_sheet_foreground()
                    shot_before = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                    col_idx = self._sheet_col_index(shot_before, ex, ey, sx, sy, row_h)
                    pyautogui.click(int(round(ex)), int(round(ey)))
                    time.sleep(0.08)
                    pyautogui.press("esc")
                    pyautogui.hotkey("ctrl", "home")
                    time.sleep(0.14)
                    if col_idx > 0:
                        pyautogui.press("right", presses=col_idx, interval=0.025)
                    if int(shift_rows) > 0:
                        pyautogui.press("down", presses=int(shift_rows), interval=0.035)
                    time.sleep(0.22)
                    shot_after = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                    det = self._active_cell_y(shot_after, ex, ey, row_h,
                                              expected_y=ey + shift_rows * row_h)
                    if det is not None:
                        active_y, _ = det
                        # 底部 Sheet 标签栏/水平滚动条常出现与单元格同色的边框，
                        # 必须留出足够下边距，否则会把标签栏误认成目标行（1496px 事故）。
                        if ey - 4 * row_h <= active_y <= sh - 220 * sy:
                            row_offset = active_y - ey
                            key_presses = col_idx + int(shift_rows)
                            view_rows = int(shift_rows)
                            nav_ok = True
                            self._row_scroll_cache = {
                                "key": cache_key, "row_offset": row_offset,
                                "view_rows": view_rows, "clicks": 0,
                                "key_presses": key_presses, "measured_err": 0.0,
                                "row_h": row_h, "shift_rows": int(shift_rows),
                                "method": "keyboard_nav"}
                            msg = (f"第 {self.loop_i} 轮目标第 {int(shift_rows) + 1} 行："
                                   f"键盘 Ctrl+Home → 右 {col_idx} 列 → 下 {int(shift_rows)} 行，"
                                   f"实测选中格中心 ({ex:.0f},{active_y:.0f})，不再靠滚轮估算")
                            self._log("INFO", f"第 {idx} 步 · {msg}")
                            self._event("sheet_keyboard_nav", f"第 {idx} 步 · {msg}",
                                        extra={"step": idx, "loop": self.loop_i,
                                               "shift_rows": int(shift_rows),
                                               "col_offset": col_idx,
                                               "key_presses": key_presses,
                                               "active_xy": [round(ex), round(active_y)],
                                               "row_h": row_h})
                except Exception as e:
                    self._log("WARN", f"第 {idx} 步 · 键盘精确导航失败，回退滚动定位：{friendly_error(e)}")
                if not nav_ok:
                    # 目标行偏低时右键长菜单会向上翻转、菜单项脱离录制位置，
                    # 因此只要偏离录制落点超过 3 行就主动把目标行滚回上方。
                    menu_limit = min(scroll_limit, ey + 3 * row_h)
                    if ty > menu_limit:
                        # 先把焦点点回表格数据区，再 Ctrl+Home 归零（消除累计误差）
                        pyautogui.click(int(round(tx)), int(round(min(scroll_limit, ey))))
                        time.sleep(0.1)
                        pyautogui.hotkey("ctrl", "home")
                        time.sleep(0.25)
                        pyautogui.moveTo(int(round(tx)), int(round(min(scroll_limit, ey + row_h))),
                                         duration=0.05)
                        try:
                            prev = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                        except Exception:
                            prev = None
                        # 理想状态：把目标行滚回录制落点附近，右键菜单与录制时位置一致
                        target_rows = max(1, int(shift_rows))
                        wheel_useful, wheel_stall, stall = True, 0, 0
                        for _ in range(60):
                            gap = target_rows - view_rows
                            if gap <= 0 or prev is None:
                                break
                            # 滚轮一格的行数因系统设置而异，甚至可能完全无效；
                            # 连续两格没有实测位移就改用键盘 ↓ 逐行推动视图。
                            use_wheel = wheel_useful and gap >= 3 and scroll_clicks < 10
                            if use_wheel:
                                pyautogui.scroll(-1)
                                scroll_clicks += 1
                            else:
                                presses = 3 if gap >= 3 else 1
                                pyautogui.press("down", presses=presses, interval=0.02)
                                key_presses += presses
                            time.sleep(0.06)
                            try:
                                cur = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                            except Exception:
                                break
                            # 只测「本次动作前后」的增量，避免累计位移超出测量范围
                            delta, err = self._measure_view_rows(prev, cur, ex, ey, row_h,
                                                                max_rows=6)
                            measured_err = err
                            prev = cur
                            if err <= 18 and delta > 0:
                                view_rows = min(target_rows + 2, view_rows + delta)
                                wheel_stall, stall = 0, 0
                            else:
                                stall += 1
                                if use_wheel:
                                    wheel_stall += 1
                                    if wheel_stall >= 2:
                                        wheel_useful = False
                                # 画面完全没再变：表格已滚到底，别再空转几十次
                                elif err <= 6 and stall >= 5:
                                    break
                    # 落点一律按「实测滚动行数」换算；没滚就等于没扣行，绝不再凭空减 3 行
                    row_offset = (int(shift_rows) - view_rows) * row_h
                    row_offset = max(-2 * row_h, min(scroll_limit - ey, row_offset))
                    self._row_scroll_cache = {"key": cache_key, "row_offset": row_offset,
                                              "view_rows": view_rows, "clicks": scroll_clicks,
                                              "key_presses": key_presses,
                                              "measured_err": round(measured_err, 2),
                                              "row_h": row_h, "shift_rows": int(shift_rows),
                                              "method": "scroll_fallback"}
                if scroll_clicks or key_presses or view_rows:
                    msg = (f"第 {self.loop_i} 轮目标行超出一屏，自动归零并实测向下滚动 "
                           f"{view_rows} 行（滚轮 {scroll_clicks} 格、键盘 {key_presses} 次↓），"
                           f"本轮统一行偏移 {row_offset:.0f}px（菜单安全底 {scroll_limit:.0f}）")
                    self._log("INFO", f"第 {idx} 步 · {msg}")
                    self._event("sheet_auto_scroll", f"第 {idx} 步 · {msg}",
                                extra={"step": idx, "loop": self.loop_i,
                                       "shift_rows": int(shift_rows),
                                       "view_rows": view_rows, "clicks": scroll_clicks,
                                       "key_presses": key_presses,
                                       "measured_err": round(measured_err, 2),
                                       "row_offset": round(row_offset, 1),
                                       "safe_bottom": round(scroll_limit, 1)})
            cached = self._row_scroll_cache
            ty = ey + float(cached["row_offset"])
            scroll_clicks = int(cached.get("clicks", 0))
            shift_y = float(cached["row_offset"])
        if tx < 4 or ty < 4 or tx >= sw - 4 or ty >= sh - 4:
            return StepResult(False, f"按行高推算的目标格坐标 ({tx:.0f},{ty:.0f}) 超出屏幕",
                              need_choice=True)
        # 先移动到目标格再点击，复现录制时的悬停状态，确保右键菜单位置与录制一致
        pyautogui.moveTo(int(round(tx)), int(round(ty)), duration=0.12)
        time.sleep(0.18)
        if right_click:
            pyautogui.click(int(round(tx)), int(round(ty)), button="right")
            action = "鼠标右键单击"
        else:
            pyautogui.click(int(round(tx)), int(round(ty)))
            action = "鼠标左键单击"
        scroll_note = f"，自动滚动 {scroll_clicks} 格" if scroll_clicks else ""
        view_rows = 0
        if shift_rows > 0 and row_h > 0:
            c = getattr(self, "_row_scroll_cache", None)
            view_rows = int(c.get("view_rows", 0)) if c else 0
        row_note = (f"第 {self.loop_i} 轮目标第 {int(shift_rows) + 1} 行"
                    + (f"（已向下滚动 {view_rows} 行）" if view_rows else "")
                    + f"，平移 {shift_y:.0f}px") if shift_rows > 0 else f"录制原格"
        msg = (f"{action}本轮目标格 ({int(round(tx))},{int(round(ty))})"
               f"（录制落点 ({int(round(ex))},{int(round(ey))})，{row_note}{scroll_note}）")
        self._log("INFO", f"第 {idx} 步 · {msg}")
        self._event("row_menu_cell_click", f"第 {idx} 步 · {msg}",
                    extra={"step": idx, "loop": self.loop_i, "xy": [int(round(tx)), int(round(ty))],
                           "recorded_xy": [int(round(ex)), int(round(ey))],
                           "shift_y": round(shift_y, 1), "right_click": right_click,
                           "scroll_clicks": scroll_clicks,
                           "target_row": int(shift_rows) + 1, "view_rows": view_rows})
        self._menu_row_last_shift_y = ty - ey
        return StepResult(True, msg)

    def _retry_menu_click(self, idx: int, step: dict) -> StepResult:
        """右键菜单项识图复核未通过时，重弹一次前置右键菜单再重试菜单项点击。

        典型场景：目标格右键因焦点/残留菜单未真正弹出，菜单项模板整块对不上；
        仅重试菜单项本身不会让菜单重新出现，补一次真实右键即可恢复。
        """
        parent = getattr(self, "_menu_parent_step", {}).get(idx)
        if not parent:
            return StepResult(False, "无前置右键菜单步骤", need_choice=True)
        p_idx, p_step = parent
        shift_y = float(getattr(self, "_menu_row_last_shift_y", 0.0) or 0.0)
        try:
            self._row_scroll_cache = None
            if p_idx in getattr(self, "_sheet_cell_steps", set()):
                stride = int(getattr(self, "_sheet_cell_stride", {}).get(p_idx, 1) or 1)
                shift_rows = (self.loop_i - 1) * stride
                ap = self._recorded_anchor_point(p_step)
                row_h = 40.0
                if ap is not None:
                    sx, sy = pyautogui.size()[0] / ap[2], pyautogui.size()[1] / ap[3]
                    shot = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                    row_h = self._sheet_row_height(shot, (ap[0] * sx, ap[1] * sy), sx, sy) or (40.0 * sy)
                pr = self._shifted_cell_click(p_step, p_idx, shift_rows * row_h,
                                              right_click=True, shift_rows=shift_rows,
                                              row_h=row_h, force_nav=True)
            elif abs(shift_y) > 0.5:
                stride = int(p_step.get("_menu_row_stride", 1) or 1)
                shift_rows = max(1, (self.loop_i - 1) * stride)
                row_h = abs(shift_y) / shift_rows
                pr = self._shifted_cell_click(p_step, p_idx, shift_y,
                                              right_click=True, shift_rows=shift_rows,
                                              row_h=row_h)
            else:
                pr = self._click_image(p_step, idx=p_idx)
            if not pr.ok:
                return StepResult(False, f"重弹右键菜单失败：{pr.message}")
            time.sleep(0.45)
            eff = dict(step)
            if abs(shift_y) > 0.5:
                eff["_roi_shift_y"] = shift_y
            r = self._click_image(eff, idx=idx)
            if r.ok:
                self._log("INFO", f"第 {idx} 步 · 重弹右键菜单后重试菜单项成功")
                self._event("menu_reclick_ok", f"第 {idx} 步 · 重弹右键菜单后重试菜单项成功",
                            extra={"step": idx, "parent_step": p_idx, "loop": self.loop_i})
            return r
        except Exception as e:
            return StepResult(False, f"重试右键菜单异常：{friendly_error(e)}")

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
        if self.input_overrides:
            self._log("INFO", f"已导入多轮输入内容表格：{len(self.input_overrides)} 轮，每轮按表格对应行输入")
        self._auto_skip_active = bool(self.auto_skip_on_fail or task.get("auto_skip_on_fail", False))
        if self._auto_skip_active:
            msg = "已勾选「步骤失败自动跳过」：任一步骤失败时不弹「是/否」确认窗口，自动跳过并继续运行下一步"
            self._log("INFO", msg)
            self._event("auto_skip_enabled", msg, extra={"auto_skip_on_fail": True})
        # 逐行粘贴只需在一个步骤勾选；同一任务多处勾选会导致每轮重复下移与重复粘贴
        paste_idxs = [i for i, s in enumerate(steps, 1) if s.get("paste_row_auto")]
        self._paste_row_disabled = set()
        if len(paste_idxs) > 1:
            self._paste_row_disabled.update(paste_idxs[1:])
            msg = (f"检测到第 {'、'.join(map(str, paste_idxs))} 步共 {len(paste_idxs)} 处勾选「逐行粘贴」；"
                   f"为避免同一轮重复下移与重复粘贴，已仅保留第 {paste_idxs[0]} 步执行逐行下移与自动 Ctrl+V，"
                   f"其余步骤按原鼠标/按键动作运行（若不需要请取消多余步骤的勾选）")
            self._log("WARN", msg)
            self._event("paste_row_warning", msg,
                        extra={"paste_steps": paste_idxs, "kept": paste_idxs[0]})
        # 兼容录制的「右键菜单 + 点菜单复制/匹配目标格式粘贴」流程（v0.0.54）：
        # 用户录制的是「左键选单元格 → 鼠标右键 → 点菜单『复制』/『粘贴选项-匹配目标格式』」。
        # 旧版跳过菜单步改发 Ctrl+V/C 会丢「匹配目标格式」；v0.0.53 改用 Shift+F10 弹菜单，
        # 但键盘菜单比鼠标右键菜单横向偏移约 180px 且高亮态不同，菜单项模板无法匹配。
        # 现改为按表格行高把鼠标移到目标格，做真实鼠标右键单击：菜单位置与录制完全一致，
        # 同时第 1 轮起每轮点击的目标行自动下移，完整保留录制的复制/匹配目标格式方式。
        self._menu_row_converted: dict[int, dict] = {}
        self._menu_item_steps: set[int] = set()
        self._menu_row_last_shift_y = 0.0
        self._row_scroll_cache = None
        self._skip_steps: set[int] = set()
        self._last_copied_text = ""
        self._row_copy_first_text = ""
        self._clipboard_input_idxs: set[int] = set()
        self._row_copy_menu_steps: set[int] = set()
        for i, s in enumerate(steps, 1):
            if get_click_action(s) != "right_click":
                continue
            nxt = steps[i] if i < len(steps) else None
            if nxt is None or not self._looks_like_menu_item(s, nxt):
                continue
            src_i, row_mode = i, ""
            if s.get("copy_row_auto") or s.get("paste_row_auto"):
                row_mode = "copy" if s.get("copy_row_auto") else "paste"
            elif i >= 2 and get_click_action(steps[i - 2]) == "left_click" and (
                    steps[i - 2].get("copy_row_auto") or steps[i - 2].get("paste_row_auto")):
                src_i = i - 1
                row_mode = "copy" if steps[i - 2].get("copy_row_auto") else "paste"
            if not row_mode:
                continue
            src_step = steps[src_i - 1]
            stride = int(src_step.get("paste_row_stride", 1) or 1)
            conv = dict(s)
            conv["_menu_row_mode"] = row_mode
            conv["_menu_row_stride"] = stride
            conv["copy_row_auto"] = False
            conv["paste_row_auto"] = False
            self._menu_row_converted[i] = conv
            if src_i != i:
                prev = dict(src_step)
                prev["copy_row_auto"] = False
                prev["paste_row_auto"] = False
                prev["_menu_row_shift"] = stride
                self._menu_row_converted[src_i] = prev
            self._menu_item_steps.add(i + 1)
            if row_mode == "copy":
                self._row_copy_menu_steps.add(i + 1)
            verb = "逐行复制" if row_mode == "copy" else "逐行粘贴"
            msg = (f"第 {i} 步与第 {i+1} 步为录制的右键菜单操作（{verb}）；"
                   f"已改为「按表格行高把鼠标移到本轮目标格 → 鼠标右键单击弹菜单」，"
                   f"第 {i+1} 步菜单项照常执行，完整保留录制的复制/匹配目标格式粘贴方式")
            self._log("INFO", msg)
            self._event("paste_row_menu_converted", msg,
                        extra={"step": i, "menu_step": i + 1, "source_step": src_i,
                               "mode": row_mode})
        # 记录每个「右键菜单项」对应的前置右键单击步骤，供菜单识图失败时重弹菜单重试
        self._menu_parent_step: dict[int, tuple[int, dict]] = {}
        for i, conv in self._menu_row_converted.items():
            if str(conv.get("_menu_row_mode", "") or ""):
                self._menu_parent_step[i + 1] = (i, conv)
        # v0.0.66：逐行复制/粘贴链路的「选单元格」步骤（含前置左键单击与右键菜单弹出步）
        # 一律改用键盘 Ctrl+Home 归零 + 精确行列导航，不再假定表格视图仍停在录制时的滚动位置。
        # 典型事故：第 2 步录制带 ctrl+a，WPS 选中整列后自动滚到第 17 行，
        # 后续右键复制识图失败被跳过，最终粘贴按录制坐标落到 F17 而非 F1/F2。
        self._sheet_cell_steps: set[int] = set()
        self._sheet_cell_stride: dict[int, int] = {}
        for i, conv in self._menu_row_converted.items():
            if str(conv.get("_menu_row_mode", "") or ""):
                stride = int(conv.get("_menu_row_stride", 1) or 1)
                self._sheet_cell_steps.add(i)
                self._sheet_cell_stride[i] = stride
                prev_idx = i - 1
                if prev_idx >= 1 and get_click_action(steps[prev_idx - 1]) == "left_click":
                    self._sheet_cell_steps.add(prev_idx)
                    self._sheet_cell_stride[prev_idx] = stride
        # v0.0.65：第 1 轮复制菜单项偶发识图未通过时，靠剪贴板文本学习不到后续搜索输入步，
        # 第 2 轮起就会继续搜第一行的固定文字、贴回第一行的项目编码。
        # 结构兜底：存在「逐行复制菜单项」时，在它与「逐行粘贴菜单项」之间若只有 1 个
        # 固定文字输入步（典型链路：复制站点名 → 搜索 → 复制编码 → 粘贴编码），
        # 直接把它标为跟随最近复制内容，保证逐轮业务数据严格对应。
        if self._row_copy_menu_steps and not self._clipboard_input_idxs:
            copy_first = min(self._row_copy_menu_steps)
            paste_steps = self._menu_item_steps - self._row_copy_menu_steps
            paste_first = min(paste_steps) if paste_steps else len(steps) + 1
            text_idxs = [j for j in range(copy_first + 1, min(paste_first, len(steps) + 1))
                         if str(steps[j - 1].get("text", "")).strip()
                         and not steps[j - 1].get("input_from_clipboard")
                         and not steps[j - 1].get("paste_row_auto")
                         and not steps[j - 1].get("copy_row_auto")]
            if len(text_idxs) == 1:
                j = text_idxs[0]
                self._clipboard_input_idxs.add(j)
                msg = (f"第 {j} 步位于第 {copy_first} 步逐行复制与第 {paste_first} 步逐行粘贴之间，"
                       f"且是唯一固定文字输入步；第 2 轮起自动改用最近复制的内容，逐行搜索对应名称")
                self._log("INFO", msg)
                self._event("auto_clipboard_input_learned", msg,
                            extra={"step": j, "copy_menu_step": copy_first,
                                   "recorded_text": str(steps[j - 1].get("text", ""))[:80],
                                   "method": "structure"})
        try:
            loop_i = 0
            while infinite or loop_i < loops:
                if self.stop_cb():
                    break
                loop_i += 1
                self.loop_i = loop_i
                self._menu_row_last_shift_y = 0.0
                self._row_scroll_cache = None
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
                    eff_step = self._step_for_loop(
                        loop_i, idx, self._menu_row_converted.get(idx, step))
                    # 右键菜单项随目标格一起下移：把识图搜索窗口同步平移，
                    # 否则目标行下移后菜单脱离录制的 ROI 导致「复制/匹配目标格式」找不到。
                    if (idx in self._menu_item_steps
                            and abs(self._menu_row_last_shift_y) > 0.5):
                        eff_step = dict(eff_step,
                                        _roi_shift_y=self._menu_row_last_shift_y)
                    # 逐行复制已生效时，第 1 轮若某输入步骤的固定文字正好等于本行复制内容，
                    # 说明录制时是把复制的名称填进搜索框；第 2 轮起自动改用「最近复制的内容」，
                    # 避免搜回第一行的旧结果（如第 2 轮仍贴第一行的编码）。
                    if (loop_i >= 2 and idx in self._clipboard_input_idxs
                            and str(eff_step.get("text", "")).strip()
                            and not eff_step.get("input_from_clipboard")
                            and not self.input_overrides):
                        eff_step = dict(eff_step, input_from_clipboard=True)
                        self._event("auto_clipboard_input",
                                    f"第 {loop_i} 轮 · 第 {idx} 步 · 输入文字自动改用最近复制的内容"
                                    f"（录制时固定文字 {str(step.get('text', ''))[:20]!r} 与逐行复制的起始行一致）",
                                    extra={"loop": loop_i, "step": idx,
                                           "recorded_text": str(step.get("text", ""))[:80]})
                        self._log("INFO", f"第 {loop_i} 轮 · 第 {idx} 步：输入文字自动跟随最近复制的内容")
                    self._event("step_start", f"第 {loop_i} 轮 · 第 {idx} 步开始",
                                extra={"loop": loop_i, "step": idx, "config": eff_step})
                    if idx in self._skip_steps:
                        stats["skipped"] += 1
                        msg = (f"第 {idx} 步跳过：本步是上一步右键菜单中的点击项，"
                               f"已由第 {idx - 1} 步「左键起始格 + 按轮次下移 + 自动复制/粘贴」替代")
                        self._log("INFO", f"第 {loop_i} 轮 · {msg}")
                        self._event("step_skip", f"第 {loop_i} 轮 · {msg}",
                                    extra={"loop": loop_i, "step": idx, "auto": True})
                        continue
                    t0 = time.perf_counter()
                    result = self._execute_one(idx, eff_step)
                    cost = time.perf_counter() - t0
                    if result.ok:
                        stats["ok"] += 1
                        shot = self._shot(f"第{idx}步完成")
                        self._event("step_ok", f"第 {idx} 步成功（耗时 {cost:.1f} 秒）：{result.message}",
                                    extra={"loop": loop_i, "step": idx, "cost": round(cost, 2)},
                                    screenshot=shot)
                        self._log("OK", f"第 {idx} 步成功（耗时 {cost:.1f} 秒）：{result.message}")
                        if idx in self._row_copy_menu_steps and not self._row_copy_first_text:
                            self._learn_row_copy_input(steps, idx)
                    else:
                        if getattr(self, "_auto_skip_active", False):
                            choice = "skip"
                            self._event("auto_failure_choice",
                                        f"第 {idx} 步失败，已按「步骤失败自动跳过」设置自动跳过并继续运行下一步",
                                        extra={"loop": loop_i, "step": idx, "choice": "skip",
                                               "error": result.message})
                            self._log("WARN",
                                      f"第 {idx} 步失败，已按「步骤失败自动跳过」设置自动跳过并继续运行下一步")
                        else:
                            choice = self.on_failure(idx, eff_step, result.message)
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
        upload_handled = False
        row_mode = "copy" if step.get("copy_row_auto") else ("paste" if step.get("paste_row_auto") else "")
        # 录制的「右键菜单 + 点菜单复制/匹配目标格式粘贴」：按表格行高把鼠标移到
        # 本轮目标格后做真实鼠标右键单击，使菜单位置/高亮态与录制完全一致，
        # 下一步的菜单项照常识图点击，完整保留录制的粘贴格式与复制方式。
        menu_row_mode = str(step.get("_menu_row_mode", "") or "")
        menu_row_shift = int(step.get("_menu_row_shift", 0) or 0)
        if menu_row_mode:
            row_mode = ""
        shift_y = 0.0
        shift_rows = 0
        row_h = 0.0
        sheet_cell_nav = idx in getattr(self, "_sheet_cell_steps", set())
        if (menu_row_mode or menu_row_shift) and self.loop_i > 1:
            stride = int(step.get("_menu_row_stride", menu_row_shift) or 1)
            shift_rows = (self.loop_i - 1) * stride
            ap = self._recorded_anchor_point(step)
            if ap is not None:
                sx, sy = pyautogui.size()[0] / ap[2], pyautogui.size()[1] / ap[3]
                shot0 = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                row_h = self._sheet_row_height(shot0, (ap[0] * sx, ap[1] * sy), sx, sy)
                if row_h is not None:
                    shift_y = shift_rows * row_h
                    self._log("INFO", f"第 {idx} 步 · 表格行高={row_h:.1f}px，"
                                      f"第 {self.loop_i} 轮按 {shift_rows} 行平移 {shift_y:.0f}px 到目标格")
                else:
                    self._log("WARN", f"第 {idx} 步 · 未能从表格网格线识别行高，"
                                      f"本轮流用录制原格（如需逐行请改用「左键单击起始格 + 逐行粘贴/复制」）")
                    self._event("row_height_detect_fail", f"第 {idx} 步 · 未能识别表格行高",
                                extra={"step": idx, "loop": self.loop_i})
        elif sheet_cell_nav:
            # v0.0.66：第 1 轮也做精确归零导航，防止 ctrl+a 等按键让表格滚到别的行
            stride = int(getattr(self, "_sheet_cell_stride", {}).get(idx, 1) or 1)
            shift_rows = (self.loop_i - 1) * stride
            ap = self._recorded_anchor_point(step)
            if ap is not None:
                sx, sy = pyautogui.size()[0] / ap[2], pyautogui.size()[1] / ap[3]
                self._ensure_sheet_foreground()
                shot0 = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
                row_h = self._sheet_row_height(shot0, (ap[0] * sx, ap[1] * sy), sx, sy)
                if row_h is not None:
                    shift_y = shift_rows * row_h
                else:
                    row_h = 40.0 * sy
        # 右键单击会弹出菜单：菜单弹出后按 ↓ 移动的是菜单项而非单元格，
        # 而在点击前按 ↓ 又可能落到上一个步骤所在的窗口。此类步骤不自动下移/补按键，
        # 明确提示改成「左键单击目标单元格 + 勾逐行粘贴 + 按键留空自动 Ctrl+V」。
        right_row_conflict = bool(row_mode) and get_click_action(step) == "right_click"
        if right_row_conflict:
            msg = (f"第 {idx} 步同时勾选了逐行{ '复制' if row_mode == 'copy' else '粘贴' }与「右键单击」；"
                   "右键菜单会吃掉 ↓ 键，无法逐行移动单元格。请改为「左键单击目标单元格 + 勾选逐行粘贴/复制 + 按键留空」，"
                   "并删除多余的右键菜单/菜单粘贴步骤；本步已跳过自动下移与自动复制/粘贴，避免误操作")
            self._log("WARN", msg)
            self._event("paste_row_right_click_warning", msg, extra={"step": idx, "mode": row_mode})
            row_mode = ""

        try:
            # 1) 鼠标移动到粘贴截图框选的位置并执行所选动作
            if str(step.get("template", "")).strip():
                if shift_y > 0.5 or sheet_cell_nav:
                    r = self._shifted_cell_click(
                        step, idx, shift_y, right_click=(get_click_action(step) == "right_click"),
                        shift_rows=shift_rows, row_h=row_h, force_nav=sheet_cell_nav)
                else:
                    r = self._click_image(step, idx=idx)
                self._log("DEBUG", f"第 {idx} 步 · 鼠标动作：{r.message}")
                if not r.ok and sheet_cell_nav:
                    # 键盘导航未成功（例如行高识别失效）：清掉轮次缓存后再尝试一次归零点击
                    self._row_scroll_cache = None
                    r2 = self._shifted_cell_click(
                        step, idx, 0.0, right_click=(get_click_action(step) == "right_click"),
                        shift_rows=shift_rows, row_h=row_h or 40.0, force_nav=True)
                    if r2.ok:
                        r = r2
                if not r.ok and idx in getattr(self, "_menu_parent_step", {}):
                    r = self._retry_menu_click(idx, step)
                    self._log("DEBUG", f"第 {idx} 步 · 重弹右键菜单重试结果：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)
                if idx in self._row_copy_menu_steps:
                    try:
                        import pyperclip
                        copied = pyperclip.paste()
                        if copied:
                            self._last_copied_text = copied
                            self._log("INFO", f"第 {idx} 步 · 菜单复制内容：{copied[:60]!r}")
                    except Exception:
                        pass
                # 鼠标点击上传按钮后弹出的「选择文件」窗口：自动接入本步配置的文件夹
                if str(step.get("file_path", "")).strip():
                    dlg = _wait_file_dialog(1.5)
                    if dlg is not None:
                        ur = self._upload_folder(step, idx=idx, dialog=dlg)
                        self._log("DEBUG", f"第 {idx} 步 · 弹出「{dlg[1]}」后自动接入本步文件夹：{ur.message}")
                        if not ur.ok:
                            return ur
                        done.append(ur.message)
                        upload_handled = True

            # 2) 输入文字
            if str(step.get("text", "")).strip():
                r = self._input_text(step)
                self._log("DEBUG", f"第 {idx} 步 · 输入文字：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 3) 上传文件夹（或兼容旧任务里的单个文件；已在鼠标动作后自动接入则跳过）
            if not upload_handled and str(step.get("file_path", "")).strip():
                r = self._upload_folder(step, idx=idx)
                self._log("DEBUG", f"第 {idx} 步 · 上传文件夹：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 3.5) 按循环次数自动下移行（逐行复制/逐行粘贴：第 1 轮起始行，第 2 轮下移 1 行…）
            # 菜单组已通过真实鼠标右键完成定位，不再按 ↓ 或 Shift+F10
            if row_mode:
                r = self._move_down_rows(step, idx=idx, mode=row_mode)
                self._log("DEBUG", f"第 {idx} 步 · 逐行下移：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            # 4) 按键（逐行复制/粘贴留空时自动补 ctrl+c / ctrl+v；菜单组不自动补键）
            key = str(step.get("key", "")).strip()
            if not key and row_mode == "copy":
                key = "ctrl+c"
            elif not key and row_mode == "paste":
                key = "ctrl+v"
            if key:
                key_step = dict(step, key=key) if key != step.get("key") else step
                r = self._press_key(key_step)
                self._log("DEBUG", f"第 {idx} 步 · 按键：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)
                # v0.0.66：Ctrl+A 等按键可能让 WPS/Excel 选中整列并自动滚到数据末尾，
                # 清掉轮次定位缓存，逼迫下一个表格单元格步骤重新按实际画面归零导航。
                self._row_scroll_cache = None

            # 5) 等待（填了秒数才等）
            if step.get("seconds") and float(step.get("seconds", 0) or 0) > 0:
                r = self._wait(step)
                self._log("DEBUG", f"第 {idx} 步 · 等待：{r.message}")
                if not r.ok:
                    return r
                done.append(r.message)

            if not done:
                self._log("DEBUG", f"第 {idx} 步 · 空白步骤，已自动跳过")
                return StepResult(True, "空白步骤，已自动跳过")
            return StepResult(True, "；".join(done))

        except Exception as e:
            tb = traceback.format_exc()
            self._log("ERROR", f"第 {idx} 步执行异常：{friendly_error(e)}", detail=tb)
            self._event("step_exception", f"第 {idx} 步执行异常：{friendly_error(e)}",
                        extra={"traceback": tb})
            return StepResult(False, friendly_error(e), need_choice=True)

    # ---------- 各动作实现 ----------
    def _find_candidates(self, tpl: np.ndarray, screen: np.ndarray, confidence: float,
                         diag: list | None = None, max_per_scale: int = 4,
                         max_total: int = 14,
                         roi: tuple[int, int, int, int] | None = None) -> list[dict]:
        """多尺度搜索所有可能的候选位置（不再只取单个最高分，避免相似邻居抢赢）。

        每个尺度用非极大值抑制取前 max_per_scale 个 >= confidence 的峰值，
        跨尺度去重后按匹配分排序返回。每个候选用左上角 + 缩放尺寸表示，
        便于后续对「框选区域 + 周围上下文」做识图复核。
        传入 roi=(x0,y0,x1,y1) 时只在该区域内查找（录制步骤用原落点附近区域）。
        """
        ox, oy = 0, 0
        if roi is not None:
            rx0, ry0, rx1, ry1 = [int(v) for v in roi]
            sh0, sw0 = screen.shape[:2]
            rx0, ry0 = max(0, rx0), max(0, ry0)
            rx1, ry1 = min(sw0, rx1), min(sh0, ry1)
            if rx1 - rx0 >= 8 and ry1 - ry0 >= 8:
                screen = screen[ry0:ry1, rx0:rx1]
                ox, oy = rx0, ry0
        th, tw = tpl.shape[:2]
        sh, sw = screen.shape[:2]
        ratios = [1.0]
        for base_w in (1920, 1366, 1280, 1600, 1440):
            r = sw / base_w
            if 0.5 <= r <= 4.0:
                ratios.append(r)
        ratios += [1.25, 1.5, 1.75, 2.0, 0.8, 0.75, 0.5]
        seen = set()
        all_cands: list[dict] = []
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
            _, max_val, _, _ = cv2.minMaxLoc(res)
            if diag is not None:
                diag.append((round(r, 3), round(float(max_val), 4), f"{nw}x{nh}"))
            for _ in range(max_per_scale):
                _, val, _, loc = cv2.minMaxLoc(res)
                if val < confidence:
                    break
                x, y = loc
                ax, ay = int(x) + ox, int(y) + oy
                all_cands.append({
                    "score": float(val), "scale": r, "left": ax, "top": ay,
                    "nw": nw, "nh": nh, "cx": ax + nw / 2.0, "cy": ay + nh / 2.0,
                })
                # 抑制该峰值附近区域，继续找下一个不同位置
                rx = max(6, nw // 3)
                ry = max(6, nh // 3)
                res[max(0, y - ry):min(res.shape[0], y + ry + 1),
                    max(0, x - rx):min(res.shape[1], x + rx + 1)] = -1.0

        all_cands.sort(key=lambda c: c["score"], reverse=True)
        chosen: list[dict] = []
        for c in all_cands:
            # 跨尺度合并位置非常接近的重复候选
            dup = False
            for k in chosen:
                if abs(c["cx"] - k["cx"]) <= max(10, min(c["nw"], k["nw"]) / 4) and \
                   abs(c["cy"] - k["cy"]) <= max(10, min(c["nh"], k["nh"]) / 4):
                    dup = True
                    break
            if not dup:
                chosen.append(c)
            if len(chosen) >= max_total:
                break
        return chosen

    def _find_template(self, tpl_path: Path, confidence: float, diag: list | None = None):
        """兼容旧接口：返回得分最高的 (cx, cy, scale, score) 或 None。"""
        screen = np.array(pyautogui.screenshot().convert("RGB"))[:, :, ::-1]
        tpl = _imread_unicode(tpl_path)
        if tpl is None:
            return None
        cands = self._find_candidates(tpl, screen, confidence, diag)
        if not cands:
            return None
        c = cands[0]
        return c["cx"], c["cy"], c["scale"], c["score"]

    @staticmethod
    def _taskbar_icon_glyph(tpl: np.ndarray) -> tuple[int, int, int, int] | None:
        """提取任务栏图标的彩色字形区域（最大高饱和连通域，排除背景/状态条/相邻图标）。"""
        hsv = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV)
        mask = ((hsv[:, :, 1] > 90) & (hsv[:, :, 2] > 90)).astype(np.uint8)
        h, w = mask.shape
        mask[:int(h * 0.08), :] = 0
        mask[int(h * 0.92):, :] = 0
        mask[:, :int(w * 0.08)] = 0
        mask[:, int(w * 0.92):] = 0
        _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        comps = [s for s in stats[1:] if s[4] >= 120]
        if not comps:
            return None
        x, y, bw, bh, _ = max(comps, key=lambda s: s[4])
        pad = 2
        return (max(0, x - pad), max(0, y - pad),
                min(w, x + bw + pad), min(h, y + bh + pad))

    @staticmethod
    def _taskbar_icon_candidates(tpl: np.ndarray, screen: np.ndarray,
                                 min_core: float = 0.85) -> list[dict]:
        """任务栏重排兜底：只按图标彩色字形搜索，不受悬停高亮/壁纸/网格背景变化影响。

        整块模板含任务栏背景与运行态状态条，切换窗口时背景可能由桌面壁纸变成
        Excel 网格，整块相关度掉到 0.4~0.5 连候选都进不去；图标字形始终稳定
        （真机实测真图标 0.96~0.98，相邻图标 <=0.72）。
        """
        box = Executor._taskbar_icon_glyph(tpl)
        if box is None:
            return []
        gx0, gy0, gx1, gy1 = box
        glyph = tpl[gy0:gy1, gx0:gx1]
        gh, gw = glyph.shape[:2]
        sh, sw = screen.shape[:2]
        y_lo = max(0, sh - 220)
        res = cv2.matchTemplate(screen[y_lo:sh, :], glyph, cv2.TM_CCOEFF_NORMED)
        flat = res.ravel()
        cands: list[dict] = []
        for idx in np.argsort(flat)[-80:][::-1]:
            v = float(flat[idx])
            if v < min_core:
                break
            py, px = np.unravel_index(idx, res.shape)
            cx, cy = px + gw / 2.0, y_lo + py + gh / 2.0
            if cy < sh - 120:
                continue
            if any(abs(cx - p["cx"]) < 60 and abs(cy - p["cy"]) < 60 for p in cands):
                continue
            th, tw = tpl.shape[:2]
            left = min(max(0, int(round(cx - (gx0 + gw / 2.0)))), max(0, sw - tw))
            top = min(max(0, int(round(cy - (gy0 + gh / 2.0)))), max(0, sh - th))
            full = _corr(_safe_crop(screen, left, top, tw, th), tpl) or 0.0
            cands.append({"left": left, "top": top, "nw": tw, "nh": th,
                          "scale": 1.0, "score": round(full, 4), "cx": cx, "cy": cy,
                          "glyph_score": round(v, 4), "icon_core": round(v, 4),
                          "taskbar_reflow": True})
        return cands

    @staticmethod
    def _icon_core_corr(cand: dict, tpl: np.ndarray, screen: np.ndarray) -> float | None:
        """任务栏图标中心 60% 核心相关度：区分相邻图标的关键证据。

        真机实测：同一图标在不同运行/悬停态下核心相关 0.95~0.98，
        相邻图标即使整块背景相似也只有 <=0.72，可据此可靠认出图标本身。
        """
        nw, nh = cand["nw"], cand["nh"]
        left, top = cand["left"], cand["top"]
        ch, cw = max(8, int(nh * 0.6)), max(8, int(nw * 0.6))
        y0, x0 = (nh - ch) // 2, (nw - cw) // 2
        scaled = cv2.resize(tpl, (nw, nh),
                            interpolation=cv2.INTER_AREA if cand["scale"] < 1 else cv2.INTER_CUBIC)
        patch = _safe_crop(screen, left + x0, top + y0, cw, ch)
        if patch is None or patch.shape[:2] != (ch, cw):
            return None
        v = _corr(patch, scaled[y0:y0 + ch, x0:x0 + cw])
        return None if v is None else float(v)

    def _verify_candidate(self, cand: dict, tpl: np.ndarray, ctx: np.ndarray | None,
                          pad: int, rx: float, ry: float, screen: np.ndarray,
                          verify_enabled: bool, confidence: float,
                          core_match: bool = False,
                          anchor_xy: tuple[float, float] | None = None,
                          taskbar_reflow: bool = False,
                          menu_relocated: bool = False) -> dict:
        """识图复核：确认候选位置与用户框选的「是同一个地方」，而非仅靠坐标。

        核对三层证据：
          1) 整块模板相似度（位置匹配分）
          2) 周围上下文相似度（区分相邻图标/按钮的关键，如「新建文件夹」vs 旁边文本）
          3) 落点附近特征相似度 + ORB 局部特征点匹配
        任一硬门槛未通过即判定复核失败，宁可重试/报失败，也不误点相邻目标。
        """
        tpl_score = cand["score"]
        scale = cand["scale"]
        nw, nh = cand["nw"], cand["nh"]
        left, top = cand["left"], cand["top"]
        if not verify_enabled:
            return {"passed": True, "tpl_score": round(tpl_score, 4), "ctx_score": None,
                    "ring_score": None, "ring_bad": None, "anchor_score": None, "orb_score": None,
                    "combined": round(tpl_score, 4),
                    "reason": "仅位置匹配（未开启识图复核）"}

        ctx_score = None
        ring_score = None
        ring_bad = None
        side_bad = None
        side_comp = None
        comp_bad = None
        anchor_score = None
        orb_score = None
        if ctx is not None:
            # 上下文图 = 框选区域 + 四周 pad；按同样比例缩放后与屏幕对应块比对
            pad_s = int(round(pad * scale))
            cw, ch = nw + 2 * pad_s, nh + 2 * pad_s
            if cw > 0 and ch > 0:
                ctx_scaled = cv2.resize(ctx, (cw, ch),
                                        interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
                screen_ctx = _safe_crop(screen, left - pad_s, top - pad_s, cw, ch)
                ctx_score = _corr(screen_ctx, ctx_scaled)
                ring = max(6, min(pad_s, int(round(24 * scale))))
                stats = _ring_stats(ctx_scaled, screen_ctx, pad_s, nw, nh, ring)
                if stats is not None:
                    ring_score, ring_bad, side_bad, side_comp, comp_bad = stats
                orb_score = _orb_similarity(ctx_scaled, screen_ctx)
                # 落点附近小图复核（用户实际点击的那个图标/文字）
                aw = max(12, min(int(44 * scale), nw))
                ah = max(12, min(int(44 * scale), nh))
                ax0 = max(0, min(cw - aw, int(round(pad_s + nw * rx - aw / 2))))
                ay0 = max(0, min(ch - ah, int(round(pad_s + nh * ry - ah / 2))))
                anchor_score = _corr(screen_ctx[ay0:ay0 + ah, ax0:ax0 + aw],
                                     ctx_scaled[ay0:ay0 + ah, ax0:ax0 + aw])
        else:
            # 旧任务没有上下文图：退回用框选模板自身做落点局部 + 特征复核
            scaled = cv2.resize(tpl, (nw, nh),
                                interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
            screen_tpl = _safe_crop(screen, left, top, nw, nh)
            orb_score = _orb_similarity(scaled, screen_tpl)
            aw = max(12, min(int(44 * scale), nw))
            ah = max(12, min(int(44 * scale), nh))
            ax0 = max(0, min(nw - aw, int(round(nw * rx - aw / 2))))
            ay0 = max(0, min(nh - ah, int(round(nh * ry - ah / 2))))
            anchor_score = _corr(screen_tpl[ay0:ay0 + ah, ax0:ax0 + aw],
                                 scaled[ay0:ay0 + ah, ax0:ax0 + aw])

        menu_content_same = False
        if menu_relocated:
            # v0.0.67/0.0.68：右键菜单在目标格靠近底部时会向上翻转并被顶到屏幕顶部，
            # 菜单本身内容与录制完全一致，但菜单外的表格背景/行号/功能区已完全不同。
            # v0.0.68 起：菜单整体位移后，菜单外上下文分数可能低到 0.26~0.28，
            # 只要「菜单项模板 + 紧邻菜单行外圈 + 落点局部」三项强一致，
            # 即确认是同一菜单项并直接放行，不再被菜单外背景阈值误拦。
            menu_content_same = (tpl_score >= 0.72
                                 and ring_score is not None and ring_score >= 0.80
                                 and ring_bad is not None and ring_bad <= 0.08
                                 and anchor_score is not None and anchor_score >= 0.72)
            score_min, ctx_min, ring_min, ring_bad_max, anchor_min = min(confidence, 0.65), 0.20, 0.62, 0.16, 0.58
        elif core_match:
            # 抗悬停核心匹配：录制模板含鼠标悬停高亮背景，回放时未悬停导致整块/上下文分数下降；
            # 核心图标相似度 + 录制锚点就近 + 落点局部一致共同把关，放宽整块背景门槛
            score_min, ctx_min, ring_min, ring_bad_max, anchor_min = min(confidence, 0.62), 0.35, 0.35, 0.60, 0.58
        else:
            score_min, ctx_min, ring_min, ring_bad_max, anchor_min = confidence, 0.55, 0.55, 0.10, 0.50
        ctx_ok = ctx_score is None or ctx_score >= ctx_min
        if menu_content_same:
            ctx_ok = True  # 菜单本体三项强一致，菜单外背景变化不再作为硬门槛
        anchor_ok = anchor_score is None or anchor_score >= anchor_min
        # 紧邻外圈阈值 10%：正常循环里鼠标悬停高亮、窗口边缘、提示条会带来约 5% 轻微变化，
        # 而点到相邻图标/文字时坏点占比通常 >15%（实测相邻目标 17.7%），10% 既能放行轻微变化又能拦住误点。
        # 例外：同一按钮悬停/激活态配色变化导致的均匀色差，结构一致时放行
        uniform_tint = _uniform_tint_ok(
            ring_bad, ring_bad_max, ring_score, ring_min,
            ctx_ok, anchor_ok, tpl_score, score_min, comp_bad, side_bad, side_comp)
        # 真机实测：Windows 任务栏图标会随「已运行/未运行」切换底部状态条，且图标位置
        # 会因固定/运行分组重排而整体平移 ~200px。旧版只按外圈色差放行，会把相邻图标
        # 误认成目标（点到别的图标），或把真图标拦下（回 Excel 粘贴全线跳过）。
        # 现以「图标中心 60% 核心相关度」区分是否同一个图标：真图标 0.95~0.98，相邻 <=0.72。
        in_taskbar = cand.get("top", 0) >= screen.shape[0] - 160
        icon_core = cand.get("glyph_score")
        if icon_core is None and in_taskbar:
            icon_core = self._icon_core_corr(cand, tpl, screen)
        icon_same = icon_core is not None and icon_core >= 0.85
        near_anchor = False
        if anchor_xy is not None:
            cpx = left + nw * rx
            cpy = top + nh * ry
            near_anchor = abs(cpx - anchor_xy[0]) <= 72 and abs(cpy - anchor_xy[1]) <= 72
        taskbar_tint = False
        if in_taskbar and icon_same and not uniform_tint:
            if (near_anchor and ctx_ok and ctx_score is not None and ctx_score >= 0.62
                    and ring_bad is not None and ring_bad <= 0.45):
                taskbar_tint = True  # 录制位置附近：运行态状态条/外圈变化补偿
            elif taskbar_reflow and tpl_score >= 0.72 and (ctx_score is None or ctx_score >= 0.55):
                taskbar_tint = True  # 任务栏整体重排：按图标核心重新定位
        if taskbar_tint:
            anchor_ok = True  # 任务栏状态条变化会拉低落点局部相关，核心图标与上下文已足够
        ring_ok = ring_score is None or (ring_score >= ring_min and (
            ring_bad is None or ring_bad <= ring_bad_max or uniform_tint or taskbar_tint))
        score_ok = tpl_score >= score_min or (taskbar_reflow and icon_same and tpl_score >= 0.30)
        if taskbar_reflow and icon_same and not uniform_tint:
            ctx_ok = True  # 图标核心 0.85+ 已足以确认是同一个图标，忽略背景/状态条变化
            ring_ok = True
            anchor_ok = True
        if uniform_tint or taskbar_tint:
            bad_for_score = comp_bad if comp_bad is not None else 0.0
        else:
            bad_for_score = ring_bad or 0.0
        if ctx is not None:
            combined = (0.35 * tpl_score
                        + 0.30 * (ctx_score if ctx_score is not None else tpl_score)
                        + 0.25 * (ring_score if ring_score is not None else tpl_score)
                        + 0.10 * (orb_score or 0.0)
                        - 2.0 * bad_for_score)
        else:
            combined = 0.70 * tpl_score + 0.30 * (anchor_score if anchor_score is not None else tpl_score)
        reasons = []
        if not ctx_ok:
            reasons.append(f"周围环境不一致({ctx_score:.2f}<0.55)")
        if not ring_ok:
            reasons.append(f"紧邻外圈不一致(相关{ring_score},差异占比{ring_bad})")
        if not anchor_ok:
            reasons.append(f"落点局部不一致({anchor_score:.2f}<0.50)")
        if menu_content_same:
            reasons.append("右键菜单上翻/顶部钳位，菜单本体三项强一致已放行")
        if uniform_tint:
            reasons.append("外圈均匀色偏已补偿（同一按钮悬停/激活态配色变化）")
        if taskbar_tint:
            reasons.append("任务栏图标核心一致（运行态/重排补偿）")
        elif taskbar_reflow and icon_same:
            reasons.append(f"任务栏图标核心一致({icon_core:.3f})，已忽略背景与状态条变化")
        return {
            "passed": score_ok and ctx_ok and ring_ok and anchor_ok,
            "icon_core": None if icon_core is None else round(icon_core, 4),
            "core_match": core_match,
            "uniform_tint": uniform_tint,
            "taskbar_tint": taskbar_tint,
            "menu_content_same": menu_content_same,
            "tpl_score": round(tpl_score, 4),
            "ctx_score": None if ctx_score is None else round(ctx_score, 4),
            "ring_score": None if ring_score is None else round(ring_score, 4),
            "ring_bad": None if ring_bad is None else round(ring_bad, 4),
            "comp_bad": None if comp_bad is None else round(comp_bad, 4),
            "side_bad": None if side_bad is None else [round(b, 4) for b in side_bad],
            "side_comp": None if side_comp is None else [round(b, 4) for b in side_comp],
            "anchor_score": None if anchor_score is None else round(anchor_score, 4),
            "orb_score": None if orb_score is None else round(orb_score, 4),
            "combined": round(combined, 4),
            "reason": "；".join(reasons) if reasons else "识图复核通过",
        }

    @staticmethod
    def _recorded_roi(step: dict, sw: int, sh: int,
                      tw: int, th: int) -> tuple[int, int, int, int] | None:
        """录制步骤：按录制时的落点比例换算到当前屏幕，只在附近区域找目标。

        桌面壁纸、图标在其它位置可能高度相似；限定在原落点附近可避免
        全屏误匹配到别的相似元素，同时允许窗口小范围移动。
        """
        anchor = step.get("recorded_anchor") or []
        if len(anchor) != 4:
            return None
        try:
            cx, cy, iw, ih = [float(v) for v in anchor]
            if iw <= 0 or ih <= 0:
                return None
            ex = cx * sw / iw
            ey = cy * sh / ih + float(step.get("_roi_shift_y", 0) or 0)
            margin = max(96, int(1.5 * max(tw, th)))
            return (int(ex - margin - tw / 2), int(ey - margin - th / 2),
                    int(ex + margin + tw / 2), int(ey + margin + th / 2))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _hover_point(anchor: list, candidates: list[dict], sw: int, sh: int) -> tuple[int, int] | None:
        """录制落点换算到当前屏幕，并收进最近候选框内部，用于复现录制时的鼠标悬停态。"""
        if len(anchor) != 4:
            return None
        try:
            cx, cy, iw, ih = [float(v) for v in anchor]
            if iw <= 0 or ih <= 0:
                return None
            ex, ey = cx * sw / iw, cy * sh / ih
        except (TypeError, ValueError, ZeroDivisionError):
            return None
        near = min(candidates, key=lambda c: math.hypot(c["cx"] - ex, c["cy"] - ey),
                   default=None) if candidates else None
        if near is not None and (abs(ex - near["cx"]) > near["nw"] * 0.5 or
                                 abs(ey - near["cy"]) > near["nh"] * 0.5):
            # 录制落点偏离候选较多时，收进候选框内侧 30%~70%，避免悬停到控件外
            hx = min(max(ex, near["left"] + near["nw"] * 0.30), near["left"] + near["nw"] * 0.70)
            hy = min(max(ey, near["top"] + near["nh"] * 0.30), near["top"] + near["nh"] * 0.70)
        else:
            # 录制落点就在目标框内：直接用原落点，才能精确复现录制时的悬停/提示气泡
            hx, hy = ex, ey
        return int(max(10, min(sw - 10, hx))), int(max(10, min(sh - 10, hy)))

    @staticmethod
    def _recorded_anchor_point(step: dict) -> tuple[float, float, float, float] | None:
        """取录制落点与录制屏幕尺寸；旧任务无 recorded_anchor 时回退 capture_box。"""
        anchor = step.get("recorded_anchor") or []
        if len(anchor) == 4:
            try:
                cx, cy, iw, ih = [float(v) for v in anchor]
                if iw > 0 and ih > 0:
                    return cx, cy, iw, ih
            except (TypeError, ValueError):
                pass
        box = step.get("capture_box") or []
        size = step.get("capture_image_size") or []
        if len(box) == 4 and len(size) == 2:
            try:
                x0, y0, x1, y1 = [float(v) for v in box]
                iw, ih = float(size[0]), float(size[1])
                if iw > 0 and ih > 0:
                    return (x0 + x1) / 2.0, (y0 + y1) / 2.0, iw, ih
            except (TypeError, ValueError):
                pass
        return None

    def _tooltip_missing_candidate(self, step: dict, tpl: np.ndarray,
                                   ctx: np.ndarray | None, pad: int,
                                   rx: float, ry: float, screen: np.ndarray,
                                   sw: int, sh: int, confidence: float,
                                   verify_enabled: bool) -> tuple[dict, dict] | None:
        """悬停提示气泡未复现时的兜底候选：在录制落点附近按中心 40% 核心找对齐。

        录制时悬停/右键弹出的提示气泡（如 WPS「最小化」黄底气泡）会被包进模板，
        回放气泡出现时机不稳定，导致整块模板、外圈与落点局部分数骤降。
        只在录制落点 ±10px 内搜索中心核心匹配峰值（>=0.82）并要求大范围上下文一致，
        避免误点相邻图标；通过时返回带 tooltip_miss 标记的候选与复核结果。
        """
        ap = self._recorded_anchor_point(step)
        if ap is None:
            return None
        cx, cy, iw, ih = ap
        sx, sy = sw / iw, sh / ih
        ex, ey = cx * sx, cy * sy
        th, tw = tpl.shape[:2]
        nw, nh = max(12, int(round(tw * sx))), max(12, int(round(th * sy)))
        scaled = cv2.resize(tpl, (nw, nh),
                            interpolation=cv2.INTER_AREA if sx < 1 else cv2.INTER_CUBIC)
        ch, cw = max(8, int(nh * 0.4)), max(8, int(nw * 0.4))
        y0, x0 = (nh - ch) // 2, (nw - cw) // 2
        core_tpl = scaled[y0:y0 + ch, x0:x0 + cw]
        best = None
        for dx in range(-10, 11, 2):
            for dy in range(-10, 11, 2):
                left = int(round(ex - nw * rx)) + dx
                top = int(round(ey - nh * ry)) + dy
                if left < 0 or top < 0 or left + nw > sw or top + nh > sh:
                    continue
                core = _corr(_safe_crop(screen, left + x0, top + y0, cw, ch), core_tpl)
                if core is not None and (best is None or core > best[0]):
                    best = (core, left, top)
        if best is None or best[0] < 0.82:
            return None
        core, left, top = best
        full = _corr(_safe_crop(screen, left, top, nw, nh), scaled) or 0.0
        cand = {"score": round(float(full), 4), "scale": round(float(sx), 4),
                "left": left, "top": top, "nw": nw, "nh": nh,
                "cx": left + nw / 2.0, "cy": top + nh / 2.0, "tooltip_miss": True}
        v = self._verify_candidate(cand, tpl, ctx, pad, rx, ry, screen, verify_enabled, confidence)
        if v.get("ctx_score") is not None and v["ctx_score"] < 0.45:
            return None
        v["passed"] = True
        v["tooltip_miss"] = True
        v["combined"] = round(max(float(v.get("combined") or 0), float(core)), 4)
        v["reason"] = (f"悬停提示气泡未复现·中心核心匹配放行"
                       f"（核心={core:.3f}，上下文={v.get('ctx_score')}）")
        return cand, v

    def _anchor_candidate(self, step: dict, tpl_img: np.ndarray,
                          rx: float, ry: float, screen_bgr: np.ndarray,
                          sw: int, sh: int) -> dict | None:
        """按录制落点比例构造一个候选位置，供识图复核单独把关。

        低信息模板（搜索框空白内部、只有两条细边线、纯色块等）会让整条边线上
        多个位置都得到几乎相同的模板分，真正的录制落点可能被 NMS 挤掉，
        剩下的高分空白位置上下文不符而被全部拦下。把录制落点作为独立候选
        送进同一套复核（模板/上下文/外圈/落点），画面一致时即可通过，
        画面已变则依旧会被上下文与外圈拦住，不会盲点。
        """
        ap = self._recorded_anchor_point(step)
        if ap is None:
            return None
        cx, cy, iw, ih = ap
        sx, sy = sw / iw, sh / ih
        ex, ey = cx * sx, cy * sy
        th, tw = tpl_img.shape[:2]
        nw, nh = max(12, int(round(tw * sx))), max(12, int(round(th * sy)))
        left = int(round(ex - nw * rx))
        top = int(round(ey - nh * ry))
        if left < 0 or top < 0 or left + nw > sw or top + nh > sh:
            return None
        ref = cv2.resize(tpl_img, (nw, nh), interpolation=cv2.INTER_CUBIC)
        cur = screen_bgr[top:top + nh, left:left + nw]
        score = _corr(cur, ref)
        if score is None:
            score = 0.0
        return {"score": float(score), "scale": sx, "left": left, "top": top,
                "nw": nw, "nh": nh, "cx": ex, "cy": ey, "anchor_match": True}

    def _dynamic_content_candidate(self, step: dict, tpl_img: np.ndarray,
                                   ctx_img: np.ndarray | None, pad: int,
                                   rx: float, ry: float, screen_bgr: np.ndarray,
                                   sw: int, sh: int, confidence: float,
                                   checked: list) -> tuple[dict, dict] | None:
        """模板含「逐轮变化的数据文字」时，按同场景录制落点严格放行。

        录制框选常落在列表行里的站点名/编号/金额上，多轮运行时搜索词变化后
        这些文字必然不同：模板分、周围外圈相关性一起下降，识图复核会拦下，
        但页面结构（工具栏、表格列、行高、窗口位置）其实完全没变，正确动作
        仍是点同一位置。仅在以下证据全部成立时放行，不会盲点：
          1) 已有候选在录制落点附近且模板分不低（说明找对了区域）；
          2) 当前画面与录制完整帧属于同一窗口/页面（顶部、左侧、整体边缘结构）；
          3) 录制落点周围的「结构」一致（大尺度模糊抹掉文字后比相关性），
             且颜色差很小（排除弹窗/遮罩/新页面覆盖）。
        放行后点击坐标严格取录制落点换算值，不采用候选位置。
        """
        ap = self._recorded_anchor_point(step)
        if ap is None or ctx_img is None or not checked:
            return None
        cx, cy, iw, ih = ap
        sx, sy = sw / iw, sh / ih
        ex, ey = cx * sx, cy * sy
        th, tw = tpl_img.shape[:2]
        nw = max(12, int(round(tw * sx)))
        nh = max(12, int(round(th * sy)))
        left = int(round(ex - nw * rx))
        top = int(round(ey - nh * ry))
        if left < 0 or top < 0 or left + nw > sw or top + nh > sh:
            return None

        # 证据 1：候选确实在录制落点附近，且仍有可辨识的相似度
        near, best_tpl = False, 0.0
        for c, v in checked:
            px = c["left"] + c["nw"] * rx
            py = c["top"] + c["nh"] * ry
            best_tpl = max(best_tpl, float(v.get("tpl_score") or 0))
            if math.hypot(px - ex, py - ey) <= max(60.0, 0.6 * max(tw, th)):
                near = True
        if not near or best_tpl < min(confidence, 0.62):
            return None

        # 证据 2：与录制完整画面做同场景结构比对
        top_corr = left_corr = edge_corr = None
        try:
            cap_rel = str(step.get("capture_full") or Path(str(step.get("template", ""))).with_name(
                Path(str(step.get("template", ""))).stem + ".full.png"))
            cap = self.resolve_template(cap_rel)
            if cap.exists():
                ref = _imread_unicode(cap)
                if ref is not None:
                    ref = cv2.resize(ref, (sw, sh), interpolation=cv2.INTER_AREA)
                    band_h = max(24, int(sh * 0.20))
                    band_w = max(24, int(sw * 0.20))
                    top_corr = _corr(cv2.resize(ref[:band_h], (160, 60)),
                                     cv2.resize(screen_bgr[:band_h], (160, 60)))
                    left_corr = _corr(cv2.resize(ref[:, :band_w], (60, 160)),
                                      cv2.resize(screen_bgr[:, :band_w], (60, 160)))
                    r_small = cv2.resize(ref, (160, 100), interpolation=cv2.INTER_AREA)
                    s_small = cv2.resize(screen_bgr, (160, 100), interpolation=cv2.INTER_AREA)
                    edge_corr = _corr(cv2.Canny(cv2.cvtColor(r_small, cv2.COLOR_BGR2GRAY), 50, 150),
                                      cv2.Canny(cv2.cvtColor(s_small, cv2.COLOR_BGR2GRAY), 50, 150))
        except Exception:
            pass
        scene_ok = (edge_corr is not None and edge_corr >= 0.70
                    and ((top_corr is not None and top_corr >= 0.70)
                         or (left_corr is not None and left_corr >= 0.70)))
        if not scene_ok:
            return None

        # 证据 3：落点周围结构一致（抹掉文字差异），且未被新窗口/遮罩覆盖
        pad_s = int(round(pad * sx))
        cw, ch = nw + 2 * pad_s, nh + 2 * pad_s
        ctx_scaled = cv2.resize(ctx_img, (cw, ch),
                                interpolation=cv2.INTER_AREA if sx < 1 else cv2.INTER_CUBIC)
        cur_ctx = _safe_crop(screen_bgr, left - pad_s, top - pad_s, cw, ch)
        blur_s = 21
        b_ref = cv2.GaussianBlur(ctx_scaled, (blur_s, blur_s), 0)
        b_cur = cv2.GaussianBlur(cur_ctx, (blur_s, blur_s), 0)
        struct_corr = _corr(b_cur, b_ref)
        struct_diff = float(np.mean(np.abs(b_cur.astype(np.float32) - b_ref.astype(np.float32))))
        if struct_corr is None or struct_corr < 0.75 or struct_diff > 14.0:
            return None

        cand = {"score": round(best_tpl, 4), "scale": sx, "left": left, "top": top,
                "nw": nw, "nh": nh, "cx": ex, "cy": ey, "dynamic_content": True}
        v = {
            "passed": True, "dynamic_content": True, "core_match": False,
            "uniform_tint": False, "tpl_score": round(best_tpl, 4),
            "ctx_score": None if struct_corr is None else round(struct_corr, 4),
            "ring_score": None if edge_corr is None else round(edge_corr, 4),
            "ring_bad": None, "comp_bad": None, "anchor_score": None,
            "orb_score": None, "combined": round(0.35 * best_tpl + 0.35 * struct_corr
                                                 + 0.30 * (edge_corr or 0.0), 4),
            "top_corr": None if top_corr is None else round(top_corr, 4),
            "left_corr": None if left_corr is None else round(left_corr, 4),
            "edge_corr": None if edge_corr is None else round(edge_corr, 4),
            "struct_corr": None if struct_corr is None else round(struct_corr, 4),
            "struct_diff": round(struct_diff, 2),
            "reason": (f"模板含逐轮变化的数据文字；同场景结构一致（顶部{top_corr:.2f}/"
                       f"左侧{left_corr:.2f}/边缘{edge_corr:.2f}）、落点周围结构{struct_corr:.2f}，"
                       f"按录制落点放行"),
        }
        return cand, v

    def _flat_anchor_check(self, step: dict, tpl_img: np.ndarray,
                           rx: float, ry: float, screen_bgr: np.ndarray,
                           sw: int, sh: int) -> tuple[dict, dict]:
        """纯色/平滑背景模板的专用定位与安全校验。

        按录制落点比例换算当前点击位置，再核对两层证据：
          1) 落点处仍是录制时的同类平滑背景（未被弹窗、白底提示或其他窗口覆盖）；
          2) 当前画面与录制完整画面属于同一窗口/页面（顶部工具栏或左侧区域结构一致）。
        两层任一不过就拒绝点击，避免画面已切换时盲点。
        """
        ap = self._recorded_anchor_point(step)
        if ap is None:
            return ({"score": 0.0, "scale": 1.0, "left": 0, "top": 0, "nw": 1, "nh": 1,
                     "cx": 0.0, "cy": 0.0},
                    {"passed": False, "flat_anchor": True, "tpl_score": 0.0,
                     "reason": "缺少录制落点信息，无法按空白背景定位"})
        cx, cy, iw, ih = ap
        sx, sy = sw / iw, sh / ih
        ex, ey = cx * sx, cy * sy
        th, tw = tpl_img.shape[:2]
        nw, nh = max(12, int(round(tw * sx))), max(12, int(round(th * sy)))
        left = int(round(ex - nw * rx))
        top = int(round(ey - nh * ry))
        cand = {"score": 1.0, "scale": sx, "left": left, "top": top,
                "nw": nw, "nh": nh, "cx": left + nw / 2.0, "cy": top + nh / 2.0,
                "flat_anchor": True}

        ref_patch = cv2.resize(tpl_img, (nw, nh), interpolation=cv2.INTER_CUBIC)
        cur_patch = _safe_crop(screen_bgr, left, top, nw, nh)
        bg_diff = float(np.mean(np.abs(cur_patch.astype(np.float32) - ref_patch.astype(np.float32))))
        bg_std = float(cv2.cvtColor(cur_patch, cv2.COLOR_BGR2GRAY).std())
        if bg_diff > 32.0 or bg_std > 28.0:
            return cand, {"passed": False, "flat_anchor": True, "tpl_score": 1.0,
                          "ctx_score": None, "ring_score": None, "ring_bad": None,
                          "anchor_score": None, "orb_score": None, "combined": 0.0,
                          "bg_diff": round(bg_diff, 2), "bg_std": round(bg_std, 2),
                          "reason": f"落点处不再是录制时的空白背景(颜色差{bg_diff:.1f}/纹理{bg_std:.1f})"}

        # 与录制时的完整画面做结构比对（忽略搜索建议、轮播新闻等动态内容）
        top_corr = left_corr = edge_corr = None
        try:
            cap_rel = str(step.get("capture_full") or Path(str(step.get("template", ""))).with_name(
                Path(str(step.get("template", ""))).stem + ".full.png"))
            cap = self.resolve_template(cap_rel)
            if cap.exists():
                ref = _imread_unicode(cap)
                if ref is not None:
                    ref = cv2.resize(ref, (sw, sh), interpolation=cv2.INTER_AREA)
                    band_h = max(24, int(sh * 0.20))
                    band_w = max(24, int(sw * 0.20))
                    top_corr = _corr(cv2.resize(ref[:band_h], (160, 60)),
                                     cv2.resize(screen_bgr[:band_h], (160, 60)))
                    left_corr = _corr(cv2.resize(ref[:, :band_w], (60, 160)),
                                      cv2.resize(screen_bgr[:, :band_w], (60, 160)))
                    size = (160, 100)
                    r_small = cv2.resize(ref, size, interpolation=cv2.INTER_AREA)
                    s_small = cv2.resize(screen_bgr, size, interpolation=cv2.INTER_AREA)
                    edge_corr = _corr(cv2.Canny(cv2.cvtColor(r_small, cv2.COLOR_BGR2GRAY), 50, 150),
                                      cv2.Canny(cv2.cvtColor(s_small, cv2.COLOR_BGR2GRAY), 50, 150))
        except Exception:
            pass
        scene_ok = ((top_corr is not None and top_corr >= 0.42)
                    or (left_corr is not None and left_corr >= 0.40)
                    or (edge_corr is not None and edge_corr >= 0.18))
        if not scene_ok:
            return cand, {"passed": False, "flat_anchor": True, "tpl_score": 1.0,
                          "ctx_score": None, "ring_score": None, "ring_bad": None,
                          "anchor_score": None, "orb_score": None, "combined": 0.0,
                          "bg_diff": round(bg_diff, 2), "bg_std": round(bg_std, 2),
                          "top_corr": None if top_corr is None else round(top_corr, 4),
                          "left_corr": None if left_corr is None else round(left_corr, 4),
                          "edge_corr": None if edge_corr is None else round(edge_corr, 4),
                          "reason": f"当前画面与录制时不同(顶部{top_corr}/左侧{left_corr}/结构{edge_corr})"}
        return cand, {
            "passed": True, "flat_anchor": True, "tpl_score": 1.0,
            "ctx_score": None, "ring_score": None, "ring_bad": None,
            "anchor_score": None, "orb_score": None, "combined": 1.0,
            "bg_diff": round(bg_diff, 2), "bg_std": round(bg_std, 2),
            "top_corr": None if top_corr is None else round(top_corr, 4),
            "left_corr": None if left_corr is None else round(left_corr, 4),
            "edge_corr": None if edge_corr is None else round(edge_corr, 4),
            "reason": "纯色空白区域按录制落点定位并通过背景+同场景校验",
        }

    def _core_candidates(self, tpl_img: np.ndarray, screen_bgr: np.ndarray,
                         roi: tuple[int, int, int, int], confidence: float,
                         rx: float, ry: float, anchor: list,
                         sw: int, sh: int, diag: list | None = None) -> list[dict]:
        """录制步骤备用通道：只比模板中心 60% 的图标主体，避开鼠标悬停高亮背景。

        录制点击时鼠标必然悬停在目标上，任务栏/按钮会画出悬停高亮方块并被收进模板；
        回放时鼠标未悬停，整块模板相似度骤降。改为比对中心图标主体，并用录制落点
        (recorded_anchor) 限制候选距离，既放行悬停态变化，又不会点到相邻图标。
        """
        th, tw = tpl_img.shape[:2]
        mx, my = int(tw * 0.2), int(th * 0.2)
        if tw - 2 * mx < 12 or th - 2 * my < 12:
            return []
        core = tpl_img[my:th - my, mx:tw - mx]
        core_conf = min(confidence, 0.62)
        core_diag: list = []
        hits = self._find_candidates(core, screen_bgr, core_conf, core_diag,
                                     max_per_scale=3, max_total=8, roi=roi)
        if diag is not None:
            diag.extend(core_diag)
        ex = ey = None
        if len(anchor) == 4:
            try:
                ex = float(anchor[0]) * sw / float(anchor[2])
                ey = float(anchor[1]) * sh / float(anchor[3])
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        max_dist = max(48.0, 0.45 * max(tw, th))
        out: list[dict] = []
        for c in hits:
            sc = c["scale"]
            left = int(round(c["left"] - mx * sc))
            top = int(round(c["top"] - my * sc))
            nw, nh = int(round(tw * sc)), int(round(th * sc))
            if ex is not None and math.hypot(left + nw * rx - ex, top + nh * ry - ey) > max_dist:
                continue
            out.append({
                "score": c["score"], "scale": c["scale"],
                "left": left, "top": top, "nw": nw, "nh": nh,
                "cx": left + nw / 2.0, "cy": top + nh / 2.0,
                "core_match": True,
            })
        return out

    def _click_image(self, step: dict, idx: int = 0) -> StepResult:
        rel = str(step.get("template", ""))
        tpl = self.resolve_template(rel)
        if not tpl.exists():
            msg = f"图片模板不存在：{tpl}"
            self._log("ERROR", f"第 {idx} 步 · {msg}",
                      detail="排查建议：重新截图后 Ctrl+V 粘贴框选，或检查任务是否导出了 templates/ 图片")
            self._event("action_click_fail", msg, extra={"template": rel})
            return StepResult(False, msg, need_choice=True)

        tpl_img = _imread_unicode(tpl)
        if tpl_img is None:
            msg = f"图片模板无法读取（可能已损坏或格式不支持）：{tpl}"
            self._log("ERROR", f"第 {idx} 步 · {msg}")
            self._event("action_click_fail", msg, extra={"template": rel})
            return StepResult(False, msg, need_choice=True)

        th, tw = tpl_img.shape[:2]
        screen = pyautogui.screenshot()
        sw, sh = screen.size
        screen_bgr = np.array(screen.convert("RGB"))[:, :, ::-1]
        confidence = float(step.get("confidence", 0.8) or 0.8)
        verify_enabled = bool(step.get("image_verify", True))
        retries = max(0, int(step.get("retries", 3) or 3))
        wait_after = float(step.get("wait_after", 1) or 0)
        rx = min(1.0, max(0.0, float(step.get("click_rx", 0.5) or 0.5)))
        ry = min(1.0, max(0.0, float(step.get("click_ry", 0.5) or 0.5)))
        click_action = get_click_action(step)
        click_way = CLICK_ACTION_SHORT.get(click_action, "左键单击")
        click_desc = CLICK_ACTIONS.get(click_action, click_way)
        # 录制时屏幕分辨率与回放不同时，按屏幕宽高比例缩放拖动距离
        rec_screen = step.get("recorded_screen") or []
        scale_x = (sw / float(rec_screen[0])) if len(rec_screen) >= 2 and float(rec_screen[0]) > 0 else 1.0
        scale_y = (sh / float(rec_screen[1])) if len(rec_screen) >= 2 and float(rec_screen[1]) > 0 else 1.0
        scale_x = min(4.0, max(0.25, scale_x))
        scale_y = min(4.0, max(0.25, scale_y))
        detail_desc = click_desc
        if click_action in DRAG_ACTIONS:
            detail_desc += (f"（横向 {int(round(float(step.get('drag_dx', 0) or 0) * scale_x)):+d}，"
                            f"纵向 {int(round(float(step.get('drag_dy', 0) or 0) * scale_y)):+d}，"
                            f"按住 {float(step.get('drag_duration', 0.5) or 0.5):.2f} 秒）")
        elif click_action in WHEEL_ACTIONS:
            detail_desc += f"（{abs(int(step.get('wheel_clicks', 0) or 0)) or 1} 格）"

        # 识图复核基准：框选区域 + 周围一圈上下文（旧任务无此文件时回退模板自身）
        ctx_path = tpl.with_name(tpl.stem + ".ctx.png")
        ctx_img = _imread_unicode(ctx_path) if ctx_path.exists() else None
        pad = context_pad((tw, th))
        base_roi = self._recorded_roi(step, sw, sh, tw, th)
        roi = base_roi
        menu_step = idx in getattr(self, "_menu_item_steps", set())
        menu_shift = float(step.get("_roi_shift_y", 0) or 0)
        if menu_step and base_roi is not None:
            # v0.0.67：目标格靠近底部时 WPS/Excel 右键菜单会向上翻转并被顶到屏幕顶部，
            # 菜单项实际落在录制锚点上方 300~450px；而旧逻辑按「目标格下移量」把 ROI
            # 往下平移，恰好把真正的「复制 / 选择性粘贴」排除在搜索范围外。
            # 纵向覆盖「翻转后顶部位置 ~ 顺移后位置」，横向仍限制在录制列附近。
            ap0 = self._recorded_anchor_point(step)
            ay0 = (ap0[1] * sh / ap0[3]) if ap0 is not None else (base_roi[1] + base_roi[3]) / 2.0
            roi = (base_roi[0], max(0, int(ay0 - 1000 * sh / 1800)),
                   base_roi[2], min(sh, int(ay0 + menu_shift + 400 * sh / 1800)))
        flat, flat_std, flat_edge = _flat_template_info(tpl_img)
        # 仅对录制生成的纯色空白步骤启用落点比例定位，避免影响手动框选的纯色按钮
        flat_anchor = flat and roi is not None and self._recorded_anchor_point(step) is not None
        verify_mode = "模板+周围上下文+落点特征+ORB" if ctx_img is not None else "模板+落点局部+ORB（旧任务）"
        if menu_step and roi is not None:
            verify_mode += "+右键菜单翻转/顶部钳位补偿"
        if flat_anchor:
            verify_mode = f"纯色空白区域按录制落点定位+背景色与同场景校验（灰度标准差{flat_std:.1f}，边缘{flat_edge:.4f}）"
        roi_desc = f"，搜索范围=录制落点附近{roi}" if roi and not flat_anchor else ""
        core_desc = "，备用=中心60%抗悬停匹配" if roi and not flat_anchor else ""
        header = (
            f"第 {idx} 步 · 图片鼠标动作参数：模板={rel}，模板尺寸={tw}x{th}，"
            f"屏幕尺寸={sw}x{sh}，置信度={confidence}，重试={retries}，"
            f"鼠标动作={detail_desc}，落点比例=({rx:.2f}, {ry:.2f})，动作后等待={wait_after}秒，"
            f"识图复核={'开启(' + verify_mode + ')' if verify_enabled else '关闭'}{roi_desc}{core_desc}"
        )
        self._log("DEBUG", header)
        self._event("action_click_start", f"第 {idx} 步 · 准备按截图执行「{click_desc}」：{rel}",
                    extra={"template": rel, "template_size": [tw, th], "screen_size": [sw, sh],
                           "confidence": confidence, "retries": retries,
                           "image_verify": verify_enabled, "verify_mode": verify_mode if verify_enabled else "关闭",
                           "flat_template": flat, "flat_anchor": flat_anchor,
                           "has_context": ctx_img is not None, "recorded_roi": roi,
                           "click_action": click_action, "click_desc": click_desc,
                           "double_click": click_action == "double_click",
                           "drag_dx": step.get("drag_dx", 0), "drag_dy": step.get("drag_dy", 0),
                           "wheel_clicks": step.get("wheel_clicks", 0),
                           "recorded_screen": rec_screen,
                           "click_ratio": [rx, ry], "wait_after": wait_after})
        if tw > sw or th > sh:
            self._log("WARN", "第 %d 步 · 模板比屏幕还大，请重新框选更小的按钮区域" % idx)

        before_hwnd, before_title = _foreground_window()
        last_err = ""
        verify_failed = False
        hover_tried = False
        hover_note = ""
        for attempt in range(1, retries + 1):
            diag: list = []
            try:
                ap_scan = self._recorded_anchor_point(step)
                anchor_xy = None
                taskbar_step = False
                if ap_scan is not None:
                    anchor_xy = (ap_scan[0] * sw / ap_scan[2], ap_scan[1] * sh / ap_scan[3])
                    taskbar_step = anchor_xy[1] >= sh - 160

                def _menu_relocated(cand: dict) -> bool:
                    """候选是否相对录制锚点明显位移（右键菜单上翻或顶部钳位）。

                    v0.0.68：不能只看是否超出 base_roi。菜单上翻后可能仍落在 base_roi 内
                    （录制锚点 y=542、margin=192 时 base_roi 上界 286，而真菜单项 y=379），
                    但相对录制锚点已偏移 >72px，菜单外上下文必然改变，同样应走翻转补偿。
                    """
                    if not menu_step or base_roi is None:
                        return False
                    cpy = cand["top"] + cand["nh"] * ry
                    if cpy < base_roi[1] - 8 or cpy > base_roi[3] + 8:
                        return True
                    if anchor_xy is not None:
                        return abs(cpy - anchor_xy[1]) > max(72.0, 0.55 * cand["nh"])
                    return False

                def _scan():
                    if flat_anchor:
                        # 纯色空白模板没有可辨识特征：直接按录制落点换算并用背景+同场景把关
                        cand, v = self._flat_anchor_check(step, tpl_img, rx, ry, screen_bgr, sw, sh)
                        if not verify_enabled:
                            v = dict(v, passed=True, reason="按录制落点定位（未开启识图复核）")
                        chk = [(cand, v)]
                        return [cand], ([ (cand, v) ] if v["passed"] else []), chk
                    find_conf = min(confidence, 0.65) if (menu_step and roi != base_roi) else confidence
                    cands = self._find_candidates(tpl_img, screen_bgr, find_conf, diag, roi=roi)
                    # 录制步骤增加中心图标抗悬停备用通道（只围绕录制锚点，不跟随菜单翻转扩大）
                    if base_roi is not None:
                        cands.extend(self._core_candidates(
                            tpl_img, screen_bgr, base_roi, confidence, rx, ry,
                            step.get("recorded_anchor") or [], sw, sh, diag))
                    chk = []
                    for cand in cands:
                        relocated = _menu_relocated(cand)
                        v = self._verify_candidate(cand, tpl_img, ctx_img, pad, rx, ry,
                                                   screen_bgr, verify_enabled, confidence,
                                                   core_match=bool(cand.get("core_match")),
                                                   anchor_xy=anchor_xy,
                                                   menu_relocated=relocated)
                        if relocated and v["passed"]:
                            cand["menu_relocated"] = True
                        chk.append((cand, v))
                    passed = [(c, v) for c, v in chk if v["passed"]]
                    if any(c.get("menu_relocated") for c, _ in passed):
                        best = next(c for c, _ in passed if c.get("menu_relocated"))
                        self._event("menu_relocated_pass",
                                    f"第 {idx} 步 · 右键菜单上翻/顶部钳位，按菜单内容重新定位到 "
                                    f"({best['left'] + best['nw'] * rx:.0f},{best['top'] + best['nh'] * ry:.0f})",
                                    extra={"step": idx, "loop": self.loop_i,
                                           "recorded_xy": [round(anchor_xy[0]), round(anchor_xy[1])] if anchor_xy else None,
                                           "found_xy": [round(best["left"] + best["nw"] * rx),
                                                        round(best["top"] + best["nh"] * ry)]})
                    if not passed:
                        # 低信息模板（空白框/细线边）会让多个无关空白位置拿到相同高分，
                        # 把真落点挤出候选；单独用录制落点做同一套复核把关。
                        ac = self._anchor_candidate(step, tpl_img, rx, ry, screen_bgr, sw, sh)
                        if ac is not None:
                            v = self._verify_candidate(ac, tpl_img, ctx_img, pad, rx, ry,
                                                       screen_bgr, verify_enabled, confidence,
                                                       anchor_xy=anchor_xy)
                            chk.append((ac, v))
                            if v["passed"]:
                                passed.append((ac, v))
                                cands.append(ac)
                    if not passed and roi is not None and verify_enabled and taskbar_step:
                        # 任务栏图标会随固定/运行分组整体重排，录制的 ROI 可能整体错过真图标。
                        # 在整个任务栏条带内按「图标核心一致」重新定位，避免误点相邻图标。
                        tb_cands = self._taskbar_icon_candidates(tpl_img, screen_bgr, min_core=0.85)
                        for cand in tb_cands:
                            v = self._verify_candidate(cand, tpl_img, ctx_img, pad, rx, ry,
                                                       screen_bgr, verify_enabled, confidence,
                                                       core_match=bool(cand.get("core_match")),
                                                       anchor_xy=anchor_xy,
                                                       taskbar_reflow=True)
                            cand["taskbar_reflow"] = True
                            chk.append((cand, v))
                            if v["passed"]:
                                passed.append((cand, v))
                                cands.append(cand)
                        if passed:
                            best = max(passed, key=lambda item: item[1]["combined"])
                            self._event("taskbar_reflow",
                                        f"第 {idx} 步 · 任务栏图标重排后按图标核心重新定位",
                                        extra={"step": idx, "recorded_xy": [round(anchor_xy[0]), round(anchor_xy[1])],
                                               "found_xy": [round(best[0]["cx"]), round(best[0]["cy"])],
                                               "icon_core": best[1].get("icon_core")})
                    return cands, passed, chk

                candidates, passed, checked = _scan()
                if not passed and roi is not None and not hover_tried and not flat_anchor:
                    # 录制时鼠标悬停在目标上会触发按钮/任务栏高亮（如浏览器右上角关闭 X 变红），
                    # 还可能弹出悬停提示气泡（如 WPS「最小化」黄色提示，约需 0.5~2 秒才出现）。
                    # 回放时复现悬停，并在 0.35 / 1.25 / 2.5 秒三次抓屏，覆盖高亮与气泡延迟。
                    hover_tried = True
                    hv_anchor = list(step.get("recorded_anchor") or [])
                    roi_shift = float(step.get("_roi_shift_y", 0) or 0)
                    if len(hv_anchor) == 4 and roi_shift and hv_anchor[3] > 0:
                        hv_anchor[1] += roi_shift * hv_anchor[3] / sh
                    hp = self._hover_point(hv_anchor, candidates, sw, sh)
                    if hp is not None:
                        pyautogui.moveTo(hp[0], hp[1], duration=0.15)
                        # 轻微抖动一次，确保部分控件重新收到 WM_MOUSEMOVE 并启动 tooltip 计时
                        pyautogui.moveTo(min(sw - 2, hp[0] + 2), min(sh - 2, hp[1] + 1), duration=0.05)
                        pyautogui.moveTo(hp[0], hp[1], duration=0.05)
                        for extra_wait, note in ((0.35, "复现悬停高亮"),
                                                 (0.9, "等待悬停提示气泡弹出"),
                                                 (1.25, "继续等待悬停提示气泡")):
                            time.sleep(extra_wait)
                            screen = pyautogui.screenshot()
                            screen_bgr = np.array(screen.convert("RGB"))[:, :, ::-1]
                            diag.clear()
                            candidates, passed, checked = _scan()
                            hover_note = f"（悬停复现 {hp}、{note}后重新识图）"
                            self._log("DEBUG", f"第 {idx} 步 · 第 {attempt} 次未直接命中，已移动鼠标到录制落点 {hp}，"
                                               f"{note}后重新抓屏匹配")
                            self._event("match_hover_retry",
                                        f"第 {idx} 步 · 移动鼠标到 {hp} {note}后重新识图",
                                        extra={"step": idx, "attempt": attempt, "hover_xy": list(hp),
                                               "wait": extra_wait})
                            if passed:
                                break
                if not passed and hover_tried and roi is not None and not flat_anchor and verify_enabled:
                    # 悬停提示气泡仍未弹出：按录制落点附近中心核心匹配作最后兜底
                    tm = self._tooltip_missing_candidate(
                        step, tpl_img, ctx_img, pad, rx, ry, screen_bgr,
                        sw, sh, confidence, verify_enabled)
                    if tm is not None:
                        passed.append(tm)
                        checked.append(tm)
                        hover_note = "（悬停提示气泡未复现·中心核心匹配放行）"
                        self._log("INFO", f"第 {idx} 步 · {hover_note}：{tm[1]['reason']}")
                if not passed and roi is not None and not flat_anchor and verify_enabled:
                    # 模板恰好框在逐轮变化的数据文字上（站点名/编号/金额等）：
                    # 文字变了会拉低模板与外圈分数，但页面结构没变，仍应按录制落点执行。
                    dc = self._dynamic_content_candidate(
                        step, tpl_img, ctx_img, pad, rx, ry, screen_bgr,
                        sw, sh, confidence, checked)
                    if dc is not None:
                        passed.append(dc)
                        checked.append(dc)
                        hover_note = "（模板内容随轮变化·同场景录制落点放行）"
                        self._log("INFO", f"第 {idx} 步 · {hover_note}：{dc[1]['reason']}")
                        self._event("dynamic_content_anchor_pass",
                                    f"第 {idx} 步 · {dc[1]['reason']}",
                                    extra={"step": idx, "loop": self.loop_i, "verify": dc[1]})
                if passed:
                    cand, v = max(passed, key=lambda item: item[1]["combined"])
                    scale, score = cand["scale"], cand["score"]
                    left, top, nw, nh = cand["left"], cand["top"], cand["nw"], cand["nh"]
                    cx, cy = cand["cx"], cand["cy"]
                    px = left + nw * rx
                    py = top + nh * ry
                    # 录制步骤极端边缘落点（如右上角关闭按钮 ry=0）往控件内收一点，
                    # 避免点在窗口/屏幕边缘 1 像素上没触发控件
                    if roi is not None and not flat_anchor:
                        if ry <= 0.05 and top <= 4:
                            py = top + max(6.0, nh * 0.25)
                        if rx >= 0.95 and left + nw >= sw - 4:
                            px = left + nw - max(6.0, nw * 0.25)
                    core_tag = ("（纯色空白按录制落点定位）" if flat_anchor else
                                ("（模板内容随轮变化·同场景录制落点放行）" if v.get("dynamic_content") else
                                ("（悬停提示气泡未复现·中心核心放行）" if v.get("tooltip_miss") else
                                 ("（抗悬停核心匹配）" if cand.get("core_match") else
                                  ("（低信息模板·录制落点兜底复核）" if cand.get("anchor_match") else "")))))
                    self._log("DEBUG",
                              f"第 {idx} 步 · 第 {attempt} 次识图复核通过{core_tag}{hover_note}：候选 {len(checked)} 个，"
                              f"模板相似度={score:.3f}，周围上下文={v['ctx_score']}，紧邻外圈={v['ring_score']}，"
                              f"落点局部={v['anchor_score']}，特征点={v['orb_score']}，综合={v['combined']:.3f}，缩放={scale:.3f}，"
                              f"命中中心=({int(cx)},{int(cy)})，实际点击坐标=({int(px)},{int(py)})，"
                              f"校验说明={v['reason']}")
                    self._event("match_ok",
                                f"第 {idx} 步 · 第 {attempt} 次识图复核通过{core_tag}{hover_note}：模板 {score:.3f} / 上下文 {v['ctx_score']} / "
                                f"落点 {v['anchor_score']} / 综合 {v['combined']:.3f}，点击 ({int(px)},{int(py)})，"
                                f"校验说明={v['reason']}",
                                extra={"attempt": attempt, "score": round(score, 4),
                                       "scale": round(scale, 3), "center": [int(cx), int(cy)],
                                       "click_xy": [int(px), int(py)], "click_ratio": [rx, ry],
                                       "candidates_count": len(checked), "core_match": bool(cand.get("core_match")),
                                       "verify": v})
                    t_wait = time.perf_counter()
                    action_extra: dict = {}
                    if click_action in DRAG_ACTIONS:
                        # 完全复原「按住鼠标左键不放 → 拖动到终点 → 松开」（含拖滚动条/拖选复制）
                        dx = float(step.get("drag_dx", 0) or 0) * scale_x
                        dy = float(step.get("drag_dy", 0) or 0) * scale_y
                        tx = min(max(2.0, px + dx), sw - 3.0)
                        ty = min(max(2.0, py + dy), sh - 3.0)
                        dur = min(8.0, max(0.12, float(step.get("drag_duration", 0.5) or 0.5)))
                        btn = str(step.get("drag_button", "left") or "left")
                        if btn not in ("left", "right", "middle"):
                            btn = "left"
                        pyautogui.moveTo(px, py, duration=0.12)
                        pyautogui.mouseDown(px, py, button=btn)
                        pts = step.get("drag_points") or []
                        try:
                            if isinstance(pts, list) and len(pts) >= 3:
                                stride = max(1, len(pts) // 24)
                                sample = pts[1::stride]
                                n = max(1, len(sample))
                                for rdx, rdy in sample:
                                    qx = min(max(2.0, px + float(rdx) * scale_x), sw - 3.0)
                                    qy = min(max(2.0, py + float(rdy) * scale_y), sh - 3.0)
                                    pyautogui.moveTo(qx, qy, duration=dur / n)
                            else:
                                pyautogui.moveTo(tx, ty, duration=dur)
                        finally:
                            pyautogui.moveTo(tx, ty, duration=0.04)
                            time.sleep(0.10)
                            pyautogui.mouseUp(tx, ty, button=btn)
                        action_extra = {"drag_from": [int(px), int(py)],
                                        "drag_to": [int(tx), int(ty)],
                                        "drag_button": btn, "drag_duration": dur,
                                        "screen_scale": [round(scale_x, 3), round(scale_y, 3)],
                                        "drag_points_count": len(pts) if isinstance(pts, list) else 0}
                    elif click_action in WHEEL_ACTIONS:
                        # 完全复原鼠标滚轮方向与格数
                        clicks = abs(int(step.get("wheel_clicks", 0) or 0)) or 1
                        if click_action == "wheel_down":
                            clicks = -clicks
                        pyautogui.moveTo(px, py, duration=0.12)
                        pyautogui.scroll(clicks)
                        time.sleep(0.15)
                        action_extra = {"wheel_clicks": clicks,
                                        "scroll_xy": [int(px), int(py)]}
                    elif click_action == "double_click":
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
                    elif click_action == "middle_click":
                        pyautogui.click(px, py, button="middle")
                    elif click_action == "move_only":
                        pyautogui.moveTo(px, py, duration=0.2)
                    else:
                        pyautogui.click(px, py)
                    elapsed = time.perf_counter() - t_wait
                    if wait_after > elapsed:
                        time.sleep(wait_after - elapsed)
                    total_wait = max(wait_after, elapsed)
                    end_mark = action_extra.get("drag_to") or action_extra.get("scroll_xy")
                    shot = self._shot(f"第{idx}步{click_way}落点", mark_xy=(px, py),
                                      mark_extra_xy=end_mark)
                    after_title = _foreground_window()[1]
                    self._event("action_click_ok",
                                f"第 {idx} 步 · 识图复核通过后已{detail_desc}屏幕坐标 ({int(px)},{int(py)})"
                                + (f" → 终点 {end_mark}" if end_mark else "")
                                + f"（红圈标注位置，等待 {total_wait:.1f} 秒）",
                                extra=dict({"click_xy": [int(px), int(py)], "score": round(score, 4),
                                            "scale": round(scale, 3), "core_match": bool(cand.get("core_match")),
                                            "click_action": click_action,
                                            "click_desc": click_desc, "double_click": click_action == "double_click",
                                            "image_verify": verify_enabled, "verify": v,
                                            "wait_after": wait_after, "waited": round(total_wait, 2),
                                            "before_window": before_title, "after_window": after_title},
                                           **action_extra),
                                screenshot=shot)
                    if before_title != after_title and after_title:
                        self._log("INFO", f"第 {idx} 步 · 动作后前台窗口变化：{before_title or '桌面'} → {after_title}"
                                          "（若后续步骤目标是桌面图标，请先关闭/最小化该窗口）")
                    return StepResult(
                        True,
                        f"识图复核通过并{click_desc}框选位置（第 {attempt} 次，位置 {int(px)},{int(py)}，"
                        f"相似度 {score:.2f}，综合 {v['combined']:.2f}，缩放 {scale:.2f}）",
                    )

                # 有相似候选但识图复核全部不通过：绝不盲点，避免点到相邻图标/按钮
                if checked:
                    verify_failed = True
                    top = [(c, v) for c, v in checked[:3]]
                    if flat_anchor:
                        c0, v0 = top[0]
                        detail = (f"录制空白落点换算为({int(c0['left'] + c0['nw'] * rx)},"
                                  f"{int(c0['top'] + c0['nh'] * ry)})，{v0['reason']}")
                        last_err = f"纯色空白落点校验未通过（已阻止点击以防点错）：{detail}"
                    else:
                        detail = "；".join(
                            f"({int(c['left'] + c['nw'] * rx)},{int(c['top'] + c['nh'] * ry)}) "
                            f"模板{v['tpl_score']:.2f}/上下文{v['ctx_score']}/外圈{v['ring_score']}/落点{v['anchor_score']}/{v['reason']}"
                            for c, v in top)
                        last_err = f"找到 {len(checked)} 个相似位置，但识图复核未通过（已阻止点击以防点错）：{detail}"
                    self._log("WARN", f"第 {idx} 步 · 第 {attempt}/{retries} 次{last_err}")
                    self._event("action_verify_fail",
                                f"第 {idx} 步 · 第 {attempt}/{retries} 次识图复核未通过，未执行鼠标动作：{detail}",
                                extra={"attempt": attempt, "flat_anchor": flat_anchor, "candidates": [
                                    {"click_xy": [int(c['left'] + c['nw'] * rx), int(c['top'] + c['nh'] * ry)],
                                     "verify": v} for c, v in checked[:5]]})
                else:
                    ranked = sorted([d for d in diag if d[1] >= 0], key=lambda x: x[1], reverse=True)[:5]
                    top_text = "；".join(f"比例{r} 得分{s:.3f}({sz})" for r, s, sz in ranked) or "无有效比例"
                    last_err = f"屏幕上未找到该截图（最高相似度低于 {confidence}）：{top_text}"
                    self._event("match_attempt",
                                f"第 {idx} 步 · 第 {attempt}/{retries} 次匹配未命中：{top_text}",
                                extra={"attempt": attempt, "confidence": confidence, "top_scores": ranked})
            except Exception as e:
                last_err = friendly_error(e)
                self._log("ERROR", f"第 {idx} 步 · 匹配过程异常：{last_err}", detail=traceback.format_exc())
            if not verify_failed:
                self._log("WARN", f"第 {idx} 步 · 第 {attempt}/{retries} 次未找到图片模板：{last_err}")
            time.sleep(1)

        advice = (
            "排查建议：①目标是否被别的窗口遮挡（本软件运行时会自动最小化，也请确认其他窗口未挡住目标）；"
            "②目标还没加载出来，可加长上一步等待秒数；"
            "③页面/图标是否变化，请重新截图并框选得更贴近目标本身（能带上少量周围参照更好）；"
            "④若只是识图复核过严，可在「识图复核」处取消勾选，或把「置信度」调低到 0.6~0.7。"
        )
        if flat_anchor:
            advice = (
                "这一步录制时点的是纯色空白区域（无图标特征），回放按录制落点比例定位，"
                "并核对落点背景与当前画面结构。校验未通过说明该位置已被弹窗/新窗口遮挡，"
                "或整个页面已切换；请恢复录制时的界面后重跑，或删掉该步重新录制。"
            )
        elif roi is not None:
            advice = (
                "这是录制生成的步骤，只在录制时的原位置附近查找（避免点到别的相似图标）。"
                "该位置画面已与录制时不同，常见原因是录制结束后桌面新增/移动了图标或窗口，"
                "或上一步打开的新窗口挡住了桌面/目标页面。请关闭或最小化挡住目标的窗口、"
                "恢复录制时的界面后重跑，或删掉该步重新录制/重新框选（框选时尽量贴近图标本身，"
                "少带任务栏/按钮的悬停高亮背景与悬停提示气泡，如『最小化』黄色提示）。"
            )
            # 与录制时的完整画面做整体比对，直接点明「画面已被新窗口/页面改变」
            try:
                cap_rel = str(step.get("capture_full") or Path(rel).with_name(Path(rel).stem + ".full.png"))
                cap = self.resolve_template(cap_rel)
                if cap.exists():
                    ref = _imread_unicode(cap)
                    if ref is not None:
                        size = (160, 100)
                        whole = float(_corr(cv2.resize(ref, size, interpolation=cv2.INTER_AREA),
                                            cv2.resize(screen_bgr, size, interpolation=cv2.INTER_AREA)))
                        if whole < 0.75:
                            advice += (f"\n画面整体比对：与录制时相似度仅 {whole:.2f}，"
                                       "说明整个屏幕已切换（例如上一步双击打开了新的软件窗口），"
                                       "而非仅该图标变化；请回到录制时的界面再运行。")
                            self._event("scene_drift",
                                        f"第 {idx} 步 · 当前画面与录制时整体不同（相似度 {whole:.2f}），"
                                        "通常是上一步打开了新窗口或切换了页面，挡住了本步目标",
                                        extra={"step": idx, "whole_scene_corr": round(whole, 4),
                                               "recorded_full": cap_rel})
            except Exception:
                pass
        self._log("ERROR", f"第 {idx} 步 · 图片匹配失败（重试 {retries} 次）：{last_err}\n{advice}")
        shot = self._shot(f"第{idx}步匹配失败现场")
        self._event("action_click_fail",
                    f"第 {idx} 步 · 未执行鼠标动作！{'识图复核未通过' if verify_failed else '图片匹配失败'}（重试 {retries} 次）："
                    f"{last_err}。{advice}",
                    extra={"template": rel, "confidence": confidence, "retries": retries,
                           "image_verify": verify_enabled, "verify_failed": verify_failed,
                           "click_action": click_action},
                    screenshot=shot)
        return StepResult(False, f"{'识图复核未通过' if verify_failed else '未找到图片模板'}（重试 {retries} 次）：{last_err}",
                          need_choice=True)

    def _input_text(self, step: dict) -> StepResult:
        """把配置内容直接粘贴到当前焦点输入框（剪贴板 Ctrl+V，不模拟键盘逐字输入）。

        直接粘贴可完整支持中文、表情、特殊符号和换行，也避免 pyautogui.write
        对非 ASCII 字符输入为空的问题；仅在「输入前先清空」勾选时先按 Ctrl+A。
        """
        import pyperclip

        from_clipboard = bool(step.get("input_from_clipboard", False))
        append = bool(step.get("append_prev", False))
        clear = bool(step.get("clear_first", True)) and not append
        if from_clipboard:
            # 把前面「逐行复制 / Ctrl+C」得到的内容粘进当前输入框；
            # WPS/Excel 复制单个单元格会带尾随 \r\n 与空格，需去掉后再粘贴，否则搜索框会多出换行/空格。
            stripped_note = ""
            try:
                raw = pyperclip.paste() or ""
                text = raw.strip()
                if text and text != raw:
                    pyperclip.copy(text)
                    time.sleep(0.05)
                    stripped_note = "（已去除单元格复制自带的换行/首尾空白）"
            except Exception as e:
                text = ""
                self._log("WARN", f"读取剪贴板失败：{friendly_error(e)}")
            if not text:
                msg = "本步使用了「用最近复制的内容」，但剪贴板为空；请确认前面已有复制步骤"
                self._log("WARN", msg)
                self._event("action_input_fail", msg, extra={"input_from_clipboard": True})
                return StepResult(False, msg, need_choice=True)
            verified = True
            self._log("INFO", f"输入文字：直接粘贴最近复制的内容 {text[:60]!r}{stripped_note}")
        else:
            text = str(step.get("text", ""))
            self._log("DEBUG", f"输入文字（直接粘贴，非模拟键盘）：{text!r}（长度 {len(text)}，"
                               f"输入前清空={clear}，逐轮追加={append}）")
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
        if append:
            pyautogui.hotkey("ctrl", "end")
            time.sleep(0.08)
        elif clear:
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.35)
        shot = self._shot("输入文字后")
        self._event("action_input",
                    (f"直接粘贴最近复制的内容{stripped_note}：{text!r}（长度 {len(text)}，"
                     f"输入前清空={clear}{'，逐轮追加到上一轮后面' if append else ''}）"
                     if from_clipboard else
                     f"直接粘贴文字（剪贴板 Ctrl+V，非模拟键盘）：{text!r}（长度 {len(text)}，"
                     f"输入前清空={clear}{'，逐轮追加到上一轮后面' if append else ''}）"),
                    extra={"text": text, "text_length": len(text), "clear_first": clear,
                           "append_prev": append, "input_from_clipboard": from_clipboard,
                           "input_method": "clipboard_paste", "clipboard_verified": verified},
                    screenshot=shot)
        return StepResult(True, f"已直接{'追加' if append else '粘贴'}「{text[:20]}」"
                          + ("（最近复制内容）" if from_clipboard else ""))

    @staticmethod
    def _folder_files(folder: Path) -> list[Path]:
        """列出文件夹顶层所有普通文件，按自然顺序排序（2 排在 10 前面）。"""
        import re

        def key(p: Path):
            return [(0, int(t)) if t.isdigit() else (1, t.lower())
                    for t in re.split(r"(\d+)", p.name)]

        return sorted((p for p in folder.iterdir() if p.is_file()), key=key)

    def _paste_one_file(self, f: Path, step: dict, idx: int,
                        seq: int, total: int, mode: str,
                        hwnd: int | None = None) -> StepResult:
        """把一个文件的完整路径粘贴到「选择文件」窗口并回车确认。"""
        import pyperclip
        path = str(f.resolve())
        self._log("DEBUG", f"第 {idx} 步 · 上传文件（{mode}，第 {seq}/{total} 个）：{path}（粘贴路径并回车）")
        pyperclip.copy(path)
        if hwnd is not None:
            _activate_dialog(hwnd)
            edit = _dialog_filename_edit(hwnd)
            if edit:
                pyautogui.click(*edit)
                time.sleep(0.1)
            else:
                pyautogui.hotkey("alt", "n")
                time.sleep(0.12)
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.05)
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

    @staticmethod
    def _wait_dialog_closed(hwnd: int, timeout: float = 4.0) -> bool:
        """等待原「选择文件」窗口关闭（或被新的真实选择窗口替代），确认回车已生效。"""
        deadline = time.perf_counter() + max(0.0, timeout)
        while time.perf_counter() < deadline:
            cur = _find_file_dialog()
            if cur is None:
                return True
            if cur[0] != hwnd:
                # 另一个真实「选择文件」窗口：说明原窗口已确认关闭
                if _dialog_filename_edit(cur[0]) is not None:
                    return True
                # 无输入框的 #32770 通常是「文件名无效/不支持多选」提示框，回车关掉后继续等
                _activate_dialog(cur[0])
                pyautogui.press("enter")
            time.sleep(0.2)
        return False

    def _paste_into_filename_edit(self, hwnd: int, text: str) -> None:
        """把文本粘贴到「选择文件」窗口的「文件名」输入框并回车（不依赖界面语言）。"""
        import pyperclip

        pyperclip.copy(text)
        _activate_dialog(hwnd)
        edit = _dialog_filename_edit(hwnd)
        if edit:
            pyautogui.click(*edit)
            time.sleep(0.1)
        else:
            pyautogui.hotkey("alt", "n")
            time.sleep(0.12)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.06)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")

    def _attach_folder_to_dialog(self, folder: Path, hwnd: int, title: str,
                                 idx: int,
                                 files: list[Path] | None = None) -> bool:
        """把整个文件夹一次性接入「选择文件」窗口（多选一次确认）。

        files 不为空时表示「上传文件」对话框需要一次选中文件夹内全部文件：
        1) 首选：文件名框一次性粘贴全部带引号的完整路径
           （Windows 通用对话框原生支持 "a.txt" "b.txt" 多选语法，成功率最高）；
        2) 次选：进入目录 → 点击文件列表取得焦点 → Ctrl+A → 校验选中数 → 回车；
        3) 备选：已进入目录后再粘贴带引号的纯文件名。
        files 为空时为「选择文件夹」对话框，直接粘贴文件夹路径确认。
        """
        import pyperclip

        path = str(folder.resolve())
        if files is None:
            files = []
        self._log("DEBUG",
                  f"第 {idx} 步 · 自动接入文件夹到「{title}」：{path}"
                  + (f"（一次全选 {len(files)} 个文件）" if files else "（选择文件夹本身）"))
        self._attach_method = ""

        # 「选择文件夹」对话框：直接填入目录路径
        if not files:
            self._paste_into_filename_edit(hwnd, path)
            if self._wait_dialog_closed(hwnd, 4.0):
                self._attach_method = "直接填入文件夹路径"
                return True
            return False

        # 方案 1：Windows 通用对话框多文件语法，一次粘贴所有文件的带引号完整路径
        paths = " ".join('"' + str(f.resolve()) + '"' for f in files)
        if len(paths) <= 1500:
            self._attach_method = "文件名框一次粘贴全部文件完整路径"
            self._paste_into_filename_edit(hwnd, paths)
            if self._wait_dialog_closed(hwnd, 4.0):
                return True
            self._log("WARN", f"第 {idx} 步 · 多文件路径一次粘贴未生效，改用「进入目录 → 列表全选」")

        # 方案 2：进入目录 → 明确聚焦文件列表 → Ctrl+A → 校验选中数量 → 回车
        self._attach_method = "进入目录后列表全选"
        pyperclip.copy(path)
        _activate_dialog(hwnd)
        edit = _dialog_filename_edit(hwnd)
        if edit:
            pyautogui.click(*edit)
            time.sleep(0.1)
        else:
            pyautogui.hotkey("alt", "n")
            time.sleep(0.12)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.25)
        pyautogui.press("enter")  # 进入该文件夹
        time.sleep(0.8)
        if self._wait_dialog_closed(hwnd, 0.3):
            return True  # 「选择文件夹」或单目标对话框已直接确认
        cur = _find_file_dialog()
        if cur is None or cur[0] != hwnd:
            return True

        lst = _dialog_file_list(hwnd)
        if lst:
            list_hwnd, item_count, (l, t, r, b) = lst
            # 点击列表首行左侧取得焦点（避免焦点仍停留在文件名输入框）
            pyautogui.click(l + min(80, max(10, (r - l) // 3)), t + 25)
            time.sleep(0.15)
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.3)
            sel = _dialog_selected_count(list_hwnd)
            self._log("DEBUG", f"第 {idx} 步 · 文件列表共 {item_count} 项，已选中 {sel} 项")
            if sel >= min(len(files), item_count):
                pyautogui.press("enter")
                if self._wait_dialog_closed(hwnd, 4.0):
                    return True

        # 方案 3：已进入目录，再试一次短文件名多选语法
        names = " ".join('"' + f.name + '"' for f in files)
        if len(names) <= 1500:
            self._attach_method = "文件名框一次粘贴全部文件名"
            self._paste_into_filename_edit(hwnd, names)
            if self._wait_dialog_closed(hwnd, 4.0):
                return True
        return False

    def _upload_folder(self, step: dict, idx: int = 0,
                       dialog: tuple[int, str] | None = None) -> StepResult:
        """上传文件夹（自动接入弹出的「选择文件」窗口）：

        · 鼠标点击弹出「选择文件」后，自动把本步「上传文件夹」路径接入窗口，无需手动选文件。
        · 勾选「一次上传全部」：优先一次全选文件夹内所有文件；不支持多选时退回逐个粘贴。
        · 不勾「一次上传全部」：每轮按顺序取 1 个文件；
          第 1 轮第 1 个、第 2 轮第 2 个……传完最后一个又回到第 1 个。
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

        if dialog is None:
            dialog = _wait_file_dialog(6.0)
        if dialog is None or _find_file_dialog() is None:
            msg = ("未检测到「选择文件」窗口：请先用鼠标动作点击网页/软件里的上传按钮，"
                   "弹出选择文件窗口后会自动接入本步配置的文件夹")
            self._log("ERROR", f"第 {idx} 步 · 上传失败：{msg}")
            self._event("action_upload_fail", msg, extra={"folder": str(folder)})
            return StepResult(False, msg, need_choice=True)
        hwnd, title = dialog
        self._event("file_dialog_autofill",
                    f"第 {idx} 步 · 检测到系统「{title}」窗口，自动接入本步文件夹：{folder}",
                    extra={"dialog_title": title, "folder": str(folder),
                           "file_count": len(files), "upload_all": upload_all,
                           "loop": self.loop_i})

        # 「选择文件夹」对话框：直接把文件夹路径填进去确认
        if "文件夹" in title:
            try:
                if self._attach_folder_to_dialog(folder, hwnd, title, idx):
                    shot = self._shot(f"第{idx}步接入文件夹")
                    self._event("action_upload",
                                f"第 {idx} 步 · 已自动把文件夹接入「{title}」：{folder}",
                                extra={"folder": str(folder), "mode": "选择文件夹", "loop": self.loop_i},
                                screenshot=shot)
                    return StepResult(True, f"已自动接入文件夹 {folder.name}")
            except Exception as e:
                self._log("ERROR", f"第 {idx} 步 · 接入文件夹异常：{friendly_error(e)}", detail=traceback.format_exc())
            return StepResult(False, f"自动接入文件夹失败：{title}", need_choice=True)

        # 勾选「一次上传全部」且文件夹有多个文件：在同一个选择窗口里一次选中全部
        if upload_all and p.is_dir() and len(files) > 1:
            ok = False
            try:
                ok = self._attach_folder_to_dialog(folder, hwnd, title, idx, files=files)
            except Exception as e:
                self._log("WARN", f"第 {idx} 步 · 一次全选异常：{friendly_error(e)}",
                          detail=traceback.format_exc())
            if ok:
                shot = self._shot(f"第{idx}步全选文件夹")
                method = getattr(self, "_attach_method", "一次全选")
                self._event("action_upload",
                            f"第 {idx} 步 · 已自动接入文件夹全部 {len(files)} 个文件（{method}）：{folder}",
                            extra={"folder": str(folder), "files": [f.name for f in files],
                                   "total": len(files), "mode": "一次全选文件夹全部文件",
                                   "method": method, "loop": self.loop_i},
                            screenshot=shot)
                return StepResult(True, f"已自动接入文件夹全部 {len(files)} 个文件：" + "、".join(f.name for f in files[:5])
                                  + ("…" if len(files) > 5 else ""))
            # 本步没有点击模板时无法重新打开「选择文件」窗口，逐个粘贴只会传出 1 个文件，
            # 绝不能继续伪装成「全部上传成功」，直接给出明确失败原因。
            if not str(step.get("template", "")).strip():
                msg = (f"系统「{title}」窗口未接受一次选中全部 {len(files)} 个文件；"
                       "本步没有点击位置图片，无法重新打开选择文件窗口逐个补传。"
                       "请确认该上传入口是否支持多选（网页「上传文件」而非「上传文件夹」）")
                self._log("ERROR", f"第 {idx} 步 · 上传失败：{msg}")
                self._event("action_upload_fail", msg,
                            extra={"folder": str(folder), "files": [f.name for f in files],
                                   "total": len(files), "mode": "一次上传全部文件"},
                            screenshot=self._shot(f"第{idx}步全选失败"))
                return StepResult(False, msg, need_choice=True)
            self._log("WARN", f"第 {idx} 步 · 一次全选未成功，改用点击模板重新打开窗口后逐个粘贴")
            # 对话框可能仍开着，先确认当前句柄
            cur = _find_file_dialog()
            hwnd = cur[0] if cur else hwnd

        self._event("action_upload_start",
                    f"第 {idx} 步 · 开始上传（{mode}）：{folder}｜文件夹共 {len(files)} 个文件｜第 {self.loop_i} 轮",
                    extra={"folder": str(folder), "files": [f.name for f in files],
                           "count": len(files), "mode": mode, "upload_all": upload_all,
                           "loop": self.loop_i})

        # 逐个粘贴：勾选全部时传所有文件；不勾时按当前轮次取 1 个
        if upload_all:
            selected = [(seq, f, seq, len(files)) for seq, f in enumerate(files, start=1)]
        else:
            pos = (max(1, self.loop_i) - 1) % len(files)
            selected = [(1, files[pos], pos + 1, len(files))]

        names = []
        for item_no, f, seq, total in selected:
            if self.stop_cb():
                self._log("WARN", f"第 {idx} 步 · 用户请求停止，本次已上传 {len(names)}/{len(selected)} 个文件")
                return StepResult(True, f"用户请求停止，已上传 {len(names)} 个文件")
            # 第 2 个起需要重新打开选择文件窗口
            if item_no > 1:
                if str(step.get("template", "")).strip():
                    self._log("DEBUG", f"第 {idx} 步 · 重新点击上传按钮以打开第 {seq} 个文件的选择窗口")
                    cr = self._click_image(step, idx=idx)
                    if not cr.ok:
                        self._log("WARN", f"第 {idx} 步 · 重新点击上传按钮失败，继续尝试粘贴路径：{cr.message}")
                dlg = _wait_file_dialog(4.0)
                hwnd = dlg[0] if dlg else None
            try:
                r = self._paste_one_file(f, step, idx=idx, seq=seq, total=total,
                                         mode=mode, hwnd=hwnd)
            except Exception as e:
                tb = traceback.format_exc()
                self._log("ERROR", f"第 {idx} 步 · 上传第 {seq} 个文件异常：{friendly_error(e)}", detail=tb)
                self._event("action_upload_fail", f"上传 {f.name} 异常：{friendly_error(e)}",
                            extra={"file_path": str(f)}, screenshot=self._shot(f"第{idx}步上传异常"))
                return StepResult(False, f"上传 {f.name} 失败：{friendly_error(e)}", need_choice=True)
            if not r.ok:
                return r
            names.append(f.name)
        if upload_all and len(names) > 1:
            return StepResult(True, f"已按序上传文件夹全部 {len(names)} 个文件：" + "、".join(names[:5])
                              + ("…" if len(names) > 5 else ""))
        return StepResult(True, f"已上传 {names[0]}（{mode}）")

    def _move_down_rows(self, step: dict, idx: int = 0, mode: str = "paste") -> StepResult:
        """按循环次数从起始单元格下移若干行，配合本步按键实现逐行复制/逐行粘贴。

        第 1 轮不下移（起始格，如 A1 / G1），第 2 轮下移 1 行（A2 / G2），
        第 3 轮下移 2 行（A3 / G3）……每轮都从本步框选的起始格重新出发，不累积漂移。
        """
        label = "逐行复制" if mode == "copy" else "逐行粘贴"
        verb = "复制到" if mode == "copy" else "粘贴到"
        loop_i = max(1, int(self.loop_i or 1))
        stride = max(1, int(step.get("paste_row_stride", 1) or 1))
        rows = (loop_i - 1) * stride
        if not str(step.get("template", "")).strip():
            self._log("WARN", f"第 {idx} 步 · 已勾选{label}，但未框选起始单元格；"
                              "将在当前光标位置下移，建议先框选第一行首格（如 A1 或 G1）")
        if rows <= 0:
            msg = f"第 1 轮：{verb}起始行（不下移）"
            self._log("INFO", f"第 {loop_i} 轮 · 第 {idx} 步 · {label}：{msg}")
            self._event("paste_row_move", f"第 {loop_i} 轮 · 第 {idx} 步 · {msg}",
                        extra={"loop": loop_i, "step": idx, "rows": 0, "stride": stride, "mode": mode})
            return StepResult(True, msg)
        time.sleep(0.15)
        pyautogui.press("down", presses=rows, interval=0.03)
        msg = f"已自动下移 {rows} 行（第 {loop_i} 轮，每轮 {stride} 行）"
        self._log("INFO", f"第 {loop_i} 轮 · 第 {idx} 步 · {label}：{msg}")
        self._event("paste_row_move", f"第 {loop_i} 轮 · 第 {idx} 步 · {msg}",
                    extra={"loop": loop_i, "step": idx, "rows": rows, "stride": stride, "mode": mode})
        return StepResult(True, msg)

    def _press_key(self, step: dict) -> StepResult:
        key = str(step.get("key", "enter")).lower().strip()
        parts = [p.strip() for p in key.split("+") if p.strip()]
        append = bool(step.get("append_prev", False))
        is_paste = ("ctrl" in parts and "v" in parts) or ("shift" in parts and "insert" in parts)
        if append and is_paste:
            pyautogui.hotkey("ctrl", "end")
            time.sleep(0.08)
        self._log("DEBUG", f"按下按键：{key}{'（逐轮追加：先移到末尾）' if append and is_paste else ''}")
        if len(parts) > 1:
            pyautogui.hotkey(*parts)
        else:
            pyautogui.press(parts[0] if parts else "enter")
        extra = {"key": key}
        if append and is_paste:
            extra["append_prev"] = True
        if key == "ctrl+c":
            time.sleep(0.12)
            try:
                import pyperclip
                copied = pyperclip.paste()
                if copied:
                    self._last_copied_text = copied
                    extra["copied_text"] = copied[:200]
                    self._log("INFO", f"已复制内容：{copied[:60]!r}")
            except Exception:
                pass
        self._event("action_key", f"按下按键：{key}", extra=extra)
        return StepResult(True, f"已按键 {key}")

    def _wait(self, step: dict) -> StepResult:
        seconds = float(step.get("seconds", 2) or 0)
        self._log("DEBUG", f"等待 {seconds} 秒…")
        time.sleep(max(0, seconds))
        self._event("action_wait", f"等待 {seconds} 秒完成", extra={"seconds": seconds})
        return StepResult(True, f"等待 {seconds} 秒完成")
