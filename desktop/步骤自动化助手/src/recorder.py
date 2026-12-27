"""录制电脑操作 → 自动生成可编辑步骤。

用户点「🎥 录制生成步骤」后：
1. 软件自动最小化，后台同步做三件事：
   - 按约 8 帧/秒抓屏并保存为 MP4 视频（留档、可回放）；
   - 通过 Windows 低级鼠标/键盘钩子 + 剪贴板监听，记录真实鼠标点击、双击、
     右键、按键、粘贴内容；
   - 检测系统「选择文件」对话框，读出所选文件所在文件夹。
2. 停止后按时间顺序把操作合并成通用步骤（与手工配置的步骤结构完全一致），
   每个鼠标动作自动保存「点击位置图片模板 + 上下文图 + 完整原图 + 落点标注图」，
   因此生成的步骤可以直接运行，也可以逐条修改（动作、文字、文件夹、等待等）。

说明：纯视频画面无法可靠区分左键单击/双击/右键和输入文字，因此录制时
同步采集输入事件，视频作为操作留档，两者按时间戳对齐生成步骤。
"""
from __future__ import annotations

import ctypes
import io
import os
import queue
import re
import shutil
import threading
import time
import traceback
from collections import deque
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pyperclip
from PIL import Image, ImageGrab

from capture import _draw_mark_full
from executor import _find_file_dialog
from model import COMMON_DEFAULTS, context_pad

# Win32 常量
WH_MOUSE_LL = 14
WH_KEYBOARD_LL = 13
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_GETTEXT = 0x000D
PM_REMOVE = 0x0001
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_F10 = 0x79
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_TAB = 0x09
VK_BACK = 0x08
VK_DELETE = 0x2E
VK_SPACE = 0x20
VK_V = 0x56

SPECIAL_KEYS = {
    VK_RETURN: "enter", VK_ESCAPE: "esc", VK_TAB: "tab", VK_BACK: "backspace",
    VK_DELETE: "delete", VK_SPACE: "space",
    0x21: "pageup", 0x22: "pagedown", 0x23: "end", 0x24: "home",
    0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x70: "f1", 0x71: "f2", 0x72: "f3", 0x73: "f4", 0x74: "f5", 0x75: "f6",
    0x76: "f7", 0x77: "f8", 0x78: "f9", 0x79: "f10", 0x7A: "f11", 0x7B: "f12",
}

# 可打印字符映射（英文/数字/常用符号；中文输入法一般经剪贴板粘贴捕获）
_PRINTABLE = {}
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _PRINTABLE[ord(_c)] = _c
for _c in "0123456789":
    _PRINTABLE[ord(_c)] = _c
_PRINTABLE[VK_SPACE] = " "


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                              wintypes.WPARAM, wintypes.LPARAM)


def _setup_u32():
    """配置 64 位安全的 Win32 函数签名（必须在钩子回调触发前完成）。"""
    u32 = ctypes.windll.user32
    u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC,
                                      wintypes.HMODULE, wintypes.DWORD]
    u32.SetWindowsHookExW.restype = wintypes.HHOOK
    u32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int,
                                   wintypes.WPARAM, wintypes.LPARAM]
    u32.CallNextHookEx.restype = ctypes.c_ssize_t
    u32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    u32.UnhookWindowsHookEx.restype = wintypes.BOOL
    u32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND,
                                 wintypes.UINT, wintypes.UINT, wintypes.UINT]
    u32.PeekMessageW.restype = wintypes.BOOL
    u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                 wintypes.WPARAM, wintypes.LPARAM]
    u32.SendMessageW.restype = ctypes.c_ssize_t


class MOUSEHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("hwnd", wintypes.HWND),
        ("wHitTestCode", wintypes.UINT),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


_setup_u32()


def vk_to_char(vk: int, shift: bool) -> str:
    """把虚拟键码转成可打印字符；不可打印返回空串。"""
    if 0x30 <= vk <= 0x39 or 0x61 <= vk <= 0x7A:
        return _PRINTABLE.get(vk, "")
    if 0x41 <= vk <= 0x5A:
        ch = chr(vk)
        return ch if shift else ch.lower()
    if vk in (0xBC, 0xBD, 0xBE, 0xBF, 0xBA, 0xBB, 0xC0, 0xDB, 0xDC, 0xDD, 0xDE):
        # 同一键在 shift 状态下对应另一符号，按 ASCII 序交替
        base = {0xBC: (",", "<"), 0xBD: ("-", "_"), 0xBE: (".", ">"), 0xBF: ("/", "?"),
                0xBA: (";", ":"), 0xBB: ("'", '"'), 0xC0: ("`", "~"), 0xDB: ("[", "{"),
                0xDC: ("\\", "|"), 0xDD: ("]", "}"), 0xDE: ("'", '"')}
        return base[vk][1 if shift else 0]
    if vk == VK_SPACE:
        return " "
    return ""


def _dialog_filename_hwnd(hwnd: int) -> int:
    """找「选择文件」窗口里「文件名」Edit 控件句柄。"""
    try:
        u32 = ctypes.windll.user32
        edits = []
        from ctypes import WINFUNCTYPE

        @WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(ch, _lp):
            cls = ctypes.create_unicode_buffer(128)
            u32.GetClassNameW(ch, cls, 128)
            if cls.value == "Edit":
                r = wintypes.RECT()
                u32.GetWindowRect(ch, ctypes.byref(r))
                if r.right - r.left >= 80 and r.bottom - r.top >= 12:
                    parent = u32.GetParent(ch)
                    pcls = ctypes.create_unicode_buffer(128)
                    u32.GetClassNameW(parent, pcls, 128)
                    edits.append((1 if "ComboBox" in pcls.value else 0, int(ch)))
            return True

        u32.EnumChildWindows(hwnd, cb, 0)
        for in_combo, ch in edits:
            if in_combo:
                return ch
        return edits[-1][1] if edits else 0
    except Exception:
        return 0


def dialog_filename_text(hwnd: int) -> str:
    """读取「选择文件」窗口「文件名」输入框里的文字（WM_GETTEXT 跨进程可用）。"""
    edit = _dialog_filename_hwnd(hwnd)
    if not edit:
        return ""
    try:
        u32 = ctypes.windll.user32
        buf = ctypes.create_unicode_buffer(4096)
        n = u32.SendMessageW(edit, WM_GETTEXT, 4096, buf)
        return buf.value[: int(n)] if n else ""
    except Exception:
        return ""


def parse_selected_paths(text: str) -> list[Path]:
    """从对话框文件名框文本解析出一个或多个已选文件路径。"""
    if not text:
        return []
    parts = [p.strip() for p in re.findall(r'"([^"]+)"', text) if p.strip()]
    if not parts:
        parts = [p.strip() for p in text.split() if p.strip()]
    out = []
    for p in parts:
        try:
            path = Path(p)
            if path.exists():
                out.append(path.resolve())
        except Exception:
            continue
    return out


def build_template(
    task_dir: Path,
    frame: Image.Image,
    click_xy: tuple[int, int],
    stamp: str,
    seq: int,
    half_size: int = 64,
) -> dict:
    """从录制帧中按点击点裁剪模板，并保存上下文图/完整原图/落点标注图。"""
    task_dir = Path(task_dir)
    templates_dir = task_dir / "templates"
    templates_dir.mkdir(parents=True, exist_ok=True)
    img = frame.convert("RGB")
    iw, ih = img.size
    cx, cy = int(round(click_xy[0])), int(round(click_xy[1]))
    cx = min(max(0, cx), max(0, iw - 1))
    cy = min(max(0, cy), max(0, ih - 1))
    half = max(16, int(half_size))
    x0, y0 = max(0, cx - half), max(0, cy - half)
    x1, y1 = min(iw, cx + half), min(ih, cy + half)
    out = templates_dir / f"rec_{stamp}_{seq:02d}_{int(time.time() * 1000) % 10000}.png"
    img.crop((x0, y0, x1, y1)).save(out)

    pad = context_pad((x1 - x0, y1 - y0))
    arr = np.array(img)
    padded = cv2.copyMakeBorder(arr, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    ctx = padded[y0:y1 + 2 * pad, x0:x1 + 2 * pad]
    ctx_out = out.with_name(out.stem + ".ctx.png")
    Image.fromarray(ctx).save(ctx_out)

    full_out = out.with_name(out.stem + ".full.png")
    img.save(full_out)
    marked_out = out.with_name(out.stem + ".full_marked.png")
    _draw_mark_full(img, (x0, y0, x1, y1), (cx, cy)).save(marked_out)

    return {
        "template": f"templates/{out.name}",
        "capture_full": f"templates/{full_out.name}",
        "capture_marked": f"templates/{marked_out.name}",
        "capture_orig": "",
        "capture_box": [x0, y0, x1, y1],
        "capture_image_size": [iw, ih],
        # 录制步骤有明确的原始屏幕落点：回放时只在该位置附近查找，
        # 避免同样的图标/壁纸在全屏其它地方被误匹配。
        "recorded_anchor": [cx, cy, iw, ih],
        "click_rx": min(1.0, max(0.0, (cx - x0) / max(1, x1 - x0))),
        "click_ry": min(1.0, max(0.0, (cy - y0) / max(1, y1 - y0))),
    }


def _is_url(text: str) -> bool:
    t = str(text).strip()
    return bool(re.match(r"^(https?://|www\.)[^\s]+$", t, re.I))


def build_steps(
    events: list[dict],
    frames: dict[int, Image.Image],
    task_dir: Path,
    stamp: str | None = None,
) -> list[dict]:
    """把录制事件流合并为可编辑的通用步骤列表（纯函数，便于后台测试）。

    events 每项至少含 {"t": float, "kind": str, ...}：
      kind = click / double_click / right_click / text / key / upload
      click 类需 x, y, frame_index；upload 需 folder (str), upload_all (bool)
    frames 为 frame_index -> PIL.Image 的映射（动作发生前的屏幕全图）。
    """
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    events = sorted(events, key=lambda e: float(e.get("t", 0)))

    def make_step() -> dict:
        s = {"type": "general"}
        s.update(COMMON_DEFAULTS)
        return s

    steps: list[dict] = []
    cur = make_step()
    has_cur = False
    last_t = 0.0
    seq = 0

    def flush():
        nonlocal cur, has_cur, seq
        if has_cur:
            steps.append(cur)
            seq += 1
            cur = make_step()
            has_cur = False

    # 文本连续输入缓冲：同一段落的多次键入/粘贴合并成一步
    text_buf = []
    text_start = None
    text_frame = None

    def flush_text(until_t: float):
        nonlocal cur, has_cur, text_buf, text_start, text_frame
        if not text_buf:
            return
        content = "".join(text_buf).strip()
        if content:
            # 清理按 backspace 产生的占位
            content = content.replace("\x08", "").strip()
        if content:
            cur["text"] = content
            cur["clear_first"] = False
            has_cur = True
            if text_frame is not None and not cur.get("template"):
                pass  # 文本步骤不绑定点击模板，避免误点
        text_buf = []
        text_start = None
        text_frame = None

    i = 0
    while i < len(events):
        ev = events[i]
        t = float(ev.get("t", 0))
        kind = str(ev.get("kind", ""))

        # 相邻动作间隔较长 → 记录为前一步的「动作后等待」，保留人工节奏
        if has_cur and last_t > 0 and t - last_t >= 1.6:
            gap = min(10.0, round(t - last_t, 1))
            if gap > cur.get("wait_after", 1.0):
                cur["wait_after"] = gap

        if kind == "text":
            if has_cur:
                flush()  # 文字独立成步，避免误并到前一个点击/上传步骤里
            flush_text(t)
            text_buf.append(str(ev.get("text", "")))
            text_start = text_start if text_start is not None else t
            if text_frame is None:
                text_frame = ev.get("frame_index")
            # 网址 + 紧随回车 → 合并成「打开网址」步骤
            joined = "".join(text_buf).strip()
            nxt = events[i + 1] if i + 1 < len(events) else {}
            if _is_url(joined) and nxt.get("kind") == "key" and nxt.get("key") == "enter" \
                    and float(nxt.get("t", 0)) - t <= 2.0:
                flush()
                cur["url"] = joined
                has_cur = True
                text_buf = []
                text_start = None
                text_frame = None
                last_t = float(nxt.get("t", t))
                i += 2
                continue
            last_t = t
            i += 1
            continue

        flush_text(t)

        if kind in ("click", "double_click", "right_click"):
            flush()  # 每个鼠标动作独立一步，便于单独修改
            x, y = int(ev.get("x", 0)), int(ev.get("y", 0))
            fidx = ev.get("frame_index")
            frame = frames.get(fidx) if fidx is not None else None
            act = {"click": "left_click", "double_click": "double_click",
                   "right_click": "right_click"}[kind]
            cur["click_action"] = act
            cur["double_click"] = (act == "double_click")
            if frame is not None:
                cur.update(build_template(task_dir, frame, (x, y), stamp, seq))
            has_cur = True
            last_t = t
            i += 1
            continue

        if kind == "upload":
            folder = str(ev.get("folder", "") or "").strip()
            up_all = bool(ev.get("upload_all", True))
            # 若前一步是紧邻的鼠标点击（如点击「上传文件」），合到同一步：
            # 执行顺序正好是「鼠标动作 → 上传文件夹」
            if has_cur and cur.get("click_action") and cur.get("wait_after", 1.0) <= 8.0:
                if folder:
                    cur["file_path"] = folder
                    cur["upload_all"] = up_all
                    cur["wait_after"] = max(1.5, float(cur.get("wait_after", 1.0)))
                last_t = max(last_t, t)
                i += 1
                continue
            flush()
            if folder:
                cur["file_path"] = folder
                cur["upload_all"] = up_all
                has_cur = True
                last_t = t
            i += 1
            continue

        if kind == "key":
            key = str(ev.get("key", "") or "").strip().lower()
            if key:
                if has_cur:
                    flush()
                cur["key"] = key
                has_cur = True
                last_t = t
            i += 1
            continue

        # 其他事件（移动、对话框中间态）忽略
        i += 1

    flush_text(time.time())
    flush()
    return [s for s in steps if any(s.get(k) for k in
                                    ("url", "template", "text", "file_path", "key", "seconds"))]


class ScreenRecorder:
    """后台录制器：抓屏视频 + 输入事件流 + 自动生成步骤。"""

    FPS = 8
    FRAME_HOLD = 12.0      # 内存中保留最近 12 秒全分辨率 JPEG 帧，供回取点击前画面
    TEMPLATE_HALF = 64     # 模板半宽（物理像素），200% 缩放下约 64x64 逻辑像素
    MAX_VIDEO_WIDTH = 1280

    def __init__(self, task_dir: Path, status_cb=None, stop_hotkey_cb=None,
                 exclude_rects: list[tuple[int, int, int, int]] | None = None):
        self.task_dir = Path(task_dir)
        self.status_cb = status_cb
        self.stop_hotkey_cb = stop_hotkey_cb
        # 需要从录制画面中遮除的界面矩形（例如「录制中」浮窗），单位为屏幕物理像素
        self.exclude_rects: list[tuple[int, int, int, int]] = list(exclude_rects or [])
        self._stop_event = threading.Event()
        self._events: list[dict] = []
        self._frames: dict[int, Image.Image] = {}
        self._frame_seq = 0
        self._jpeg_ring: deque = deque()  # (t, seq, jpeg_bytes)
        self._lock = threading.Lock()
        self._grab_lock = threading.Lock()  # 抓屏串行化，避免与视频线程竞争 ImageGrab
        self._capture_errors = 0
        self._event_q: queue.Queue = queue.Queue()
        self._threads: list[threading.Thread] = []
        self._hook_handles: list[int] = []
        self._hook_procs: list = []
        self._start_t = time.perf_counter()
        self._last_click: tuple[float, int, int] | None = None
        self._paste_time = 0.0
        self._clipboard_prev = ""
        self._typed_chars: list[str] = []
        self._typed_last_t = 0.0
        self._ctrl_down = False
        self._shift_down = False
        self._dialog_last_text = ""
        self._dialog_since = 0.0
        self.video_path: Path | None = None
        self.steps: list[dict] = []
        self.recording = False
        self.error = ""
        self._stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ---------- 底层 Win32 钩子 ----------
    def _make_mouse_proc(self):
        u32 = ctypes.windll.user32

        def proc(code, wparam, lparam):
            if code >= 0 and not self._stop_event.is_set():
                msg = int(wparam)
                if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN):
                    data = ctypes.cast(lparam, ctypes.POINTER(MOUSEHOOKSTRUCT)).contents
                    self._event_q.put(("mouse", msg, int(data.pt.x), int(data.pt.y),
                                       time.perf_counter() - self._start_t))
            return u32.CallNextHookEx(0, code, wparam, lparam)

        return HOOKPROC(proc)

    def _make_key_proc(self):
        u32 = ctypes.windll.user32

        def proc(code, wparam, lparam):
            if code >= 0 and not self._stop_event.is_set():
                vk = int(wparam)
                data = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                self._event_q.put(("key", vk, int(data.flags),
                                   time.perf_counter() - self._start_t))
            return u32.CallNextHookEx(0, code, wparam, lparam)

        return HOOKPROC(proc)

    def _hook_thread(self):
        try:
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            _setup_u32()
            # 低级全局钩子 hMod 必须传 0（Windows 会把回调映射回安装进程），
            # 传 exe 模块句柄会注册失败。
            mouse_proc = self._make_mouse_proc()
            key_proc = self._make_key_proc()
            self._hook_procs = [mouse_proc, key_proc]
            hm = u32.SetWindowsHookExW(WH_MOUSE_LL, mouse_proc, 0, 0)
            hk = u32.SetWindowsHookExW(WH_KEYBOARD_LL, key_proc, 0, 0)
            self._hook_handles = [int(h or 0) for h in (hm, hk)]
            if not hm or not hk:
                self.error = "全局输入钩子注册失败，只记录屏幕视频"
            msg = MSG()
            while not self._stop_event.is_set():
                if u32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_REMOVE):
                    u32.TranslateMessage(ctypes.byref(msg))
                    u32.DispatchMessageW(ctypes.byref(msg))
                else:
                    time.sleep(0.01)
        except Exception:
            self.error = "输入监听异常：" + traceback.format_exc(limit=3)
        finally:
            for h in self._hook_handles:
                try:
                    if h:
                        ctypes.windll.user32.UnhookWindowsHookEx(h)
                except Exception:
                    pass
            self._hook_handles = []

    # ---------- 抓屏与视频 ----------
    def _in_exclude(self, x: int, y: int) -> bool:
        """判断点击是否落在录制浮窗等需要忽略的界面矩形内。"""
        for x0, y0, x1, y1 in self.exclude_rects:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return True
        return False

    def _clean_frame(self, img: Image.Image) -> Image.Image:
        """把录制浮窗所在矩形用相邻画面补掉，避免红条被录进模板/上下文/视频。"""
        if not self.exclude_rects:
            return img
        try:
            arr = np.array(img)
            ih, iw = arr.shape[:2]
            for x0, y0, x1, y1 in self.exclude_rects:
                x0, y0 = max(0, int(x0)), max(0, int(y0))
                x1, y1 = min(iw, int(x1)), min(ih, int(y1))
                if x1 <= x0 or y1 <= y0:
                    continue
                h = y1 - y0
                # 优先复制矩形正下方同高度的一条画面；放不下则复制正上方一条
                if y1 + h <= ih:
                    arr[y0:y1, x0:x1] = arr[y1:y1 + h, x0:x1]
                elif y0 - h >= 0:
                    arr[y0:y1, x0:x1] = arr[y0 - h:y0, x0:x1]
                else:
                    row = arr[min(ih - 1, y1), x0:x1]
                    arr[y0:y1, x0:x1] = row[None, :, :]
            return Image.fromarray(arr)
        except Exception:
            return img

    def _capture_error(self, msg: str):
        """记录抓屏异常并暴露到界面日志，避免后台线程静默死亡。"""
        with self._lock:
            self._capture_errors += 1
            if self._capture_errors <= 3:
                self.error = (self.error + "；" if self.error else "") + msg

    def _grab(self) -> Image.Image:
        """统一抓屏入口：串行化 + 全屏失败自动回退主屏 + 遮除录制浮窗。"""
        with self._grab_lock:
            last_err = None
            for all_screens in (True, False):
                try:
                    img = ImageGrab.grab(all_screens=all_screens).convert("RGB")
                    return self._clean_frame(img)
                except Exception as e:
                    last_err = e
            raise last_err or RuntimeError("屏幕抓取失败")

    def _capture_thread(self):
        rec_dir = self.task_dir / "recordings"
        rec_dir.mkdir(parents=True, exist_ok=True)
        video_path = rec_dir / f"录制_{self._stamp}.mp4"
        self.video_path = video_path
        writer = None
        interval = 1.0 / self.FPS
        try:
            while not self._stop_event.is_set():
                t0 = time.perf_counter()
                try:
                    img = self._grab()
                except Exception as e:
                    self._capture_error(f"后台抓屏失败：{friendly_msg(e)}")
                    time.sleep(interval)
                    continue
                rel_t = time.perf_counter() - self._start_t
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=82)
                jpeg = buf.getvalue()
                with self._lock:
                    self._frame_seq += 1
                    seq = self._frame_seq
                    self._jpeg_ring.append((rel_t, seq, jpeg))
                    while self._jpeg_ring and rel_t - self._jpeg_ring[0][0] > self.FRAME_HOLD:
                        self._jpeg_ring.popleft()
                try:
                    if writer is None:
                        w, h = img.size
                        if w > self.MAX_VIDEO_WIDTH:
                            h = int(h * self.MAX_VIDEO_WIDTH / w)
                            w = self.MAX_VIDEO_WIDTH
                        w -= w % 2
                        h -= h % 2
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        writer = cv2.VideoWriter(str(video_path), fourcc, float(self.FPS), (w, h))
                        if not writer.isOpened():
                            self._capture_error("录制视频编码器初始化失败，步骤模板仍会正常生成")
                    if writer is not None and writer.isOpened():
                        cv_img = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
                        if cv_img.shape[1] != writer.get(cv2.CAP_PROP_FRAME_WIDTH) or \
                                cv_img.shape[0] != writer.get(cv2.CAP_PROP_FRAME_HEIGHT):
                            cv_img = cv2.resize(cv_img, (int(writer.get(3)), int(writer.get(4))))
                        writer.write(cv_img)
                except Exception as e:
                    self._capture_error(f"写入录制视频失败：{friendly_msg(e)}")
                    try:
                        if writer is not None:
                            writer.release()
                    except Exception:
                        pass
                    writer = None
                dt = time.perf_counter() - t0
                if dt < interval:
                    time.sleep(interval - dt)
        except Exception as e:
            self._capture_error(f"屏幕录制线程异常终止：{friendly_msg(e)}")
        finally:
            if writer is not None:
                try:
                    writer.release()
                except Exception:
                    pass
            if video_path.exists() and video_path.stat().st_size < 1024:
                try:
                    video_path.unlink()
                except OSError:
                    pass

    def _frame_before(self, event_t: float) -> tuple[int, Image.Image] | None:
        """取动作发生前最近的帧（避免点击后画面已变导致模板对不上）。"""
        with self._lock:
            cand = None
            for ft, seq, jpeg in self._jpeg_ring:
                if ft <= event_t + 0.02:
                    cand = (seq, jpeg)
                else:
                    break
            if cand is None and self._jpeg_ring:
                cand = (self._jpeg_ring[0][1], self._jpeg_ring[0][2])
        if cand is None:
            return None
        seq, jpeg = cand
        try:
            return seq, Image.open(io.BytesIO(jpeg)).convert("RGB")
        except Exception:
            return None

    def _fresh_frame_before(self, event_t: float, max_age: float = 0.35) -> tuple[int, Image.Image] | None:
        """只接受足够新的点击前缓存帧；缓存停住/过期时返回 None，改用实时抓屏。"""
        with self._lock:
            cand = None
            for ft, seq, jpeg in self._jpeg_ring:
                if ft <= event_t + 0.02:
                    cand = (ft, seq, jpeg)
                else:
                    break
            if cand is None or (event_t - cand[0]) > max_age:
                return None
            _, seq, jpeg = cand
        try:
            return seq, Image.open(io.BytesIO(jpeg)).convert("RGB")
        except Exception:
            return None

    def _frame_for_click(self, event_t: float) -> tuple[int, Image.Image] | None:
        """点击取帧：优先新鲜的点击前缓存帧；缓存过期（例如后台停在了桌面）时实时抓当前屏幕。"""
        fr = self._fresh_frame_before(event_t)
        if fr is not None:
            return fr
        try:
            img = self._grab()
            with self._lock:
                self._frame_seq += 1
                seq = self._frame_seq
            return seq, img
        except Exception as e:
            self._capture_error(f"点击时实时抓屏失败，回退缓存帧：{friendly_msg(e)}")
            return self._frame_before(event_t)

    def _save_frame(self, seq: int, img: Image.Image) -> int:
        """把帧登记到事件帧表并返回索引。"""
        with self._lock:
            self._frames[seq] = img
        return seq

    # ---------- 事件归并 ----------
    def _append_event(self, ev: dict):
        with self._lock:
            self._events.append(ev)
        if self.status_cb:
            try:
                self.status_cb(len(self._events))
            except Exception:
                pass

    def _event_thread(self):
        while not self._stop_event.is_set():
            try:
                item = self._event_q.get(timeout=0.15)
            except queue.Empty:
                item = None
            except Exception:
                break
            if item is not None:
                if len(item) == 5 and item[0] == "mouse":
                    self._on_mouse(int(item[1]), int(item[2]), int(item[3]), float(item[4]))
                elif len(item) == 4 and item[0] == "key":
                    self._on_key(int(item[1]), int(item[2]), float(item[3]))
            # 剪贴板变化监测（捕获 Ctrl+V 粘贴的文字 / 文件）
            try:
                txt = pyperclip.paste()
            except Exception:
                txt = ""
            if txt and txt != self._clipboard_prev:
                self._clipboard_prev = txt
                if time.perf_counter() - self._start_t - self._paste_time < 1.5:
                    self._flush_typed()
                    t = time.perf_counter() - self._start_t
                    self._append_event({"t": t, "kind": "text", "text": txt,
                                        "source": "clipboard"})
            # 对话框文本监测：窗口关闭前最后一次读到的路径用于生成上传步骤
            try:
                dlg = _find_file_dialog()
            except Exception:
                dlg = None
            if dlg:
                self._dialog_since = time.perf_counter() - self._start_t
                txt = dialog_filename_text(dlg[0])
                if txt:
                    self._dialog_last_text = txt
            elif self._dialog_since > 0 and self._dialog_last_text:
                t = time.perf_counter() - self._start_t
                paths = parse_selected_paths(self._dialog_last_text)
                if paths:
                    folders = sorted({str(p.parent if p.is_file() else p) for p in paths})
                    if folders:
                        self._append_event({"t": t, "kind": "upload",
                                            "folder": folders[0],
                                            "upload_all": len(paths) > 1})
                self._dialog_last_text = ""
                self._dialog_since = 0.0
            # 连续键入超过 0.7 秒无新字符 → 合成一步文本
            self._flush_typed()

    def _flush_typed(self):
        if not self._typed_chars:
            return
        if time.perf_counter() - self._typed_last_t >= 0.55 or self._stop_event.is_set():
            text = "".join(self._typed_chars)
            self._typed_chars = []
            if text.strip():
                t = time.perf_counter() - self._start_t
                self._append_event({"t": t, "kind": "text", "text": text, "source": "typed"})

    def _on_mouse(self, msg: int, x: int, y: int, t: float):
        # 点「停止并生成步骤」浮窗等自身界面不应生成回放步骤
        if self._in_exclude(x, y):
            return
        if msg == WM_LBUTTONDOWN:
            # 双击合并：0.45 秒内同一位置附近再按一次左键
            if self._last_click and self._last_click[0] == "click" and \
                    self._events and self._events[-1].get("kind") == "click" and \
                    t - self._last_click[1] <= 0.45 and \
                    abs(x - self._last_click[2]) <= 14 and abs(y - self._last_click[3]) <= 14:
                self._events[-1]["kind"] = "double_click"
                self._events[-1]["t"] = t
                self._events[-1]["x"], self._events[-1]["y"] = x, y
                fr = self._frame_for_click(t - 0.12)
                if fr:
                    self._events[-1]["frame_index"] = self._save_frame(*fr)
                self._last_click = ("double_click", t, x, y)
                return
            self._flush_typed()
            fr = self._frame_for_click(t - 0.12)
            ev = {"t": t, "kind": "click", "x": x, "y": y}
            if fr:
                ev["frame_index"] = self._save_frame(*fr)
            self._append_event(ev)
            self._last_click = ("click", t, x, y)
        elif msg == WM_RBUTTONDOWN:
            self._flush_typed()
            fr = self._frame_for_click(t - 0.12)
            ev = {"t": t, "kind": "right_click", "x": x, "y": y}
            if fr:
                ev["frame_index"] = self._save_frame(*fr)
            self._append_event(ev)

    def _on_key(self, vk: int, flags: int, t: float):
        if flags & 0x80:  # 松开按键：清除修饰键状态
            if vk == VK_CONTROL:
                self._ctrl_down = False
            if vk == VK_SHIFT:
                self._shift_down = False
            return
        if vk in (VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN):
            if vk == VK_CONTROL:
                self._ctrl_down = True
            if vk == VK_SHIFT:
                self._shift_down = True
            return
        if vk == VK_F10 and self.stop_hotkey_cb:
            try:
                self.stop_hotkey_cb()
            except Exception:
                pass
            return
        if vk == VK_V and self._ctrl_down:
            self._paste_time = t
            return
        if vk in SPECIAL_KEYS:
            self._flush_typed()
            self._append_event({"t": t, "kind": "key", "key": SPECIAL_KEYS[vk]})
            return
        ch = vk_to_char(vk, self._shift_down)
        if ch:
            if not self._typed_chars:
                self._typed_last_t = t
            self._typed_chars.append(ch)
            self._typed_last_t = t
            if len(self._typed_chars) > 200:
                self._flush_typed()

    def start(self):
        self._start_t = time.perf_counter()
        self._paste_time = -100.0
        try:
            self._clipboard_prev = pyperclip.paste() or ""
        except Exception:
            self._clipboard_prev = ""
        self.recording = True
        for name, target in (
            ("钩子监听", self._hook_thread),
            ("屏幕录制", self._capture_thread),
            ("事件归并", self._event_thread),
        ):
            th = threading.Thread(target=target, name=name, daemon=True)
            th.start()
            self._threads.append(th)

    def stop(self) -> tuple[list[dict], Path | None]:
        """停止录制并生成步骤；返回 (步骤列表, 视频路径)。"""
        self._stop_event.set()
        self._flush_typed()
        for th in self._threads:
            try:
                th.join(timeout=6.0)
            except Exception:
                pass
        self.recording = False
        with self._lock:
            events = list(self._events)
            frames = dict(self._frames)
        try:
            self.steps = build_steps(events, frames, self.task_dir, self._stamp)
        except Exception as e:
            self.error = "生成步骤失败：" + friendly_msg(e)
            self.steps = []
        return self.steps, self.video_path


def friendly_msg(exc: Exception) -> str:
    return f"{type(exc).__name__}：{exc}"
