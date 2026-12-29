"""录制电脑操作 → 自动生成可编辑步骤。

用户点「🎥 录制生成步骤」后：
1. 软件自动最小化，后台同步做三件事：
   - 按约 8 帧/秒抓屏并保存为 MP4 视频（留档、可回放）；
   - 通过 Windows 低级鼠标/键盘钩子 + 剪贴板监听，按毫秒时间线完整记录
     键盘按下/松开与组合键、鼠标左/右/中键按下与松开、按住不放的拖动轨迹、
     界面滚动条拖动、鼠标滚轮、输入文字、复制/粘贴内容；
   - 检测系统「选择文件」对话框，读出所选文件所在文件夹。
2. 停止后严格按原始先后顺序生成通用步骤（与手工配置的步骤结构完全一致），
   每个鼠标动作自动保存「点击位置图片模板 + 上下文图 + 完整原图 + 落点标注图」，
   拖动/滚轮还保存位移、轨迹、时长与录制屏幕尺寸，因此生成的步骤可以直接
   完全复原当时的操作，也可以逐条修改（动作、文字、文件夹、等待等）。

说明：纯视频画面无法可靠区分按键、鼠标按钮和拖动轨迹，因此录制时
同步采集完整键鼠时间线，视频作为操作留档，两者按时间戳对齐生成步骤。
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
import pyautogui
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
WM_MBUTTONUP = 0x0206
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E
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
VK_PROCESSKEY = 0xE5   # 输入法（IME）处理键：此时真实文字不会以普通按键形式出现
VK_PACKET = 0xE7       # Unicode 包按键
OBJID_CLIENT = 0xFFFFFFFC
GA_ROOT = 2
GCS_COMPSTR = 0x0008   # ImmGetCompositionStringW：输入法尚未上屏的组字串

SPECIAL_KEYS = {
    VK_RETURN: "enter", VK_ESCAPE: "esc", VK_TAB: "tab", VK_BACK: "backspace",
    VK_DELETE: "delete", VK_SPACE: "space",
    0x2D: "insert", 0x2C: "printscreen", 0x2F: "help",
    0x21: "pageup", 0x22: "pagedown", 0x23: "end", 0x24: "home",
    0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down",
    0x70: "f1", 0x71: "f2", 0x72: "f3", 0x73: "f4", 0x74: "f5", 0x75: "f6",
    0x76: "f7", 0x77: "f8", 0x78: "f9", 0x79: "f10", 0x7A: "f11", 0x7B: "f12",
    0x90: "numlock", 0x91: "scrolllock", 0x5D: "apps",
    0xB0: "volumemute", 0xB1: "volumedown", 0xB2: "volumeup",
    0xB3: "nexttrack", 0xB4: "prevtrack", 0xB5: "playpause",
}
for _i in range(13, 25):
    SPECIAL_KEYS[0x6F + _i] = f"f{_i}"
for _i in range(10):
    SPECIAL_KEYS[0x60 + _i] = f"num{_i}"
SPECIAL_KEYS.update({0x6A: "numadd", 0x6B: "numsub", 0x6C: "nummult",
                     0x6D: "numdiv", 0x6E: "numdecimal"})

# 左右修饰键统一按 pyautogui 的组合键名称处理
_MOD_VKS = {
    VK_CONTROL: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
    VK_SHIFT: "shift", 0xA0: "shift", 0xA1: "shift",
    VK_MENU: "alt", 0xA4: "alt", 0xA5: "alt",
    VK_LWIN: "win", VK_RWIN: "win",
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
    u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.GetWindowRect.restype = wintypes.BOOL
    u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.GetAncestor.restype = wintypes.HWND
    u32.WindowFromPoint.argtypes = [wintypes.POINT]
    u32.WindowFromPoint.restype = wintypes.HWND
    u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND,
                                             ctypes.POINTER(wintypes.DWORD)]
    u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.c_void_p]
    u32.GetGUIThreadInfo.restype = wintypes.BOOL
    u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetClassNameW.restype = ctypes.c_int


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class MOUSEHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("hwnd", wintypes.HWND),
        ("wHitTestCode", wintypes.UINT),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    """WH_MOUSE_LL 低级鼠标钩子的数据结构（mouseData 高 16 位为滚轮增量）。"""
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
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


def win32_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """用 Win32 取窗口真实物理矩形（含 Windows 标题栏，不受 Tk DPI 坐标影响）。"""
    try:
        u32 = ctypes.windll.user32
        root = u32.GetAncestor(wintypes.HWND(int(hwnd)), GA_ROOT) or wintypes.HWND(int(hwnd))
        r = wintypes.RECT()
        if u32.GetWindowRect(root, ctypes.byref(r)) and r.right > r.left and r.bottom > r.top:
            return (int(r.left), int(r.top), int(r.right), int(r.bottom))
    except Exception:
        pass
    return None


def foreground_pid() -> int:
    """当前前台窗口所属进程 PID（只读）。"""
    try:
        u32 = ctypes.windll.user32
        fg = u32.GetForegroundWindow()
        if not fg:
            return 0
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def point_pid(x: int, y: int) -> int:
    """屏幕坐标处窗口的顶层所属进程 PID（只读）。"""
    try:
        u32 = ctypes.windll.user32
        h = u32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not h:
            return 0
        root = u32.GetAncestor(h, GA_ROOT) or h
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(root, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


_UIA_MOD = None
_UIA_ROOT = None


def window_rect_at(x: int, y: int) -> tuple[int, int, int, int] | None:
    """取屏幕坐标处所属顶层窗口的物理矩形（用于识别是否拖的是窗口滚动条）。"""
    try:
        u32 = ctypes.windll.user32
        h = u32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not h:
            return None
        root = u32.GetAncestor(h, GA_ROOT) or h
        return win32_window_rect(int(root))
    except Exception:
        return None


def _downsample_path(path: list[tuple], max_points: int = 40) -> list[tuple]:
    """等间隔抽样拖动轨迹，既保留拐点又避免步骤 JSON 过大。"""
    if len(path) <= max_points:
        return list(path)
    step = (len(path) - 1) / float(max_points - 1)
    return [path[min(len(path) - 1, int(round(i * step)))] for i in range(max_points)]


def _vk_name(vk: int) -> str:
    """虚拟键码 → pyautogui 按键名；不可直接回放的键返回空串。"""
    vk = int(vk)
    if vk in SPECIAL_KEYS:
        return SPECIAL_KEYS[vk]
    if vk in _MOD_VKS:
        return _MOD_VKS[vk]
    if vk in (VK_PROCESSKEY, VK_PACKET):
        return ""
    ch = vk_to_char(vk, False)
    return ch.lower() if len(ch) == 1 and ch.isascii() else ""


def _get_uia():
    """惰性创建 UI Automation 客户端（只读），支持 Edge/Chrome 自绘搜索框。"""
    global _UIA_MOD, _UIA_ROOT
    try:
        if _UIA_ROOT is None:
            import comtypes.client
            try:
                from comtypes.gen import UIAutomationClient as _mod  # 冻结 exe 内已打包
            except Exception:
                _mod = comtypes.client.GetModule("UIAutomationCore.dll")
            _UIA_MOD = _mod
            _UIA_ROOT = comtypes.client.CreateObject(_mod.CUIAutomation)
        return _UIA_MOD, _UIA_ROOT
    except Exception:
        return None, None


def focused_edit_text() -> tuple[int, str]:
    """只读当前焦点输入框文本：优先 UIA（浏览器自绘搜索框），回退标准 Edit 的 WM_GETTEXT。"""
    try:
        mod, uia = _get_uia()
        if uia is not None:
            e = uia.GetFocusedElement()
            if e is not None and int(e.CurrentControlType) in (
                    mod.UIA_EditControlTypeId, mod.UIA_ComboBoxControlTypeId):
                try:
                    vp = e.GetCurrentPattern(mod.UIA_ValuePatternId).QueryInterface(
                        mod.IUIAutomationValuePattern)
                    s = str(vp.CurrentValue or "")
                    if len(s) <= 300:
                        return (1, s)
                except Exception:
                    pass
    except Exception:
        pass
    try:
        u32 = ctypes.windll.user32
        fg = u32.GetForegroundWindow()
        if not fg:
            return 0, ""
        tid = u32.GetWindowThreadProcessId(fg, None)
        gi = GUITHREADINFO()
        gi.cbSize = ctypes.sizeof(GUITHREADINFO)
        if not u32.GetGUIThreadInfo(tid, ctypes.byref(gi)):
            return 0, ""
        h = int(gi.hwndFocus or fg)
        cls = ctypes.create_unicode_buffer(128)
        u32.GetClassNameW(wintypes.HWND(h), cls, 128)
        if not any(k in cls.value for k in ("Edit", "RichEdit", "ComboBox", "TextBox")):
            return h, ""
        buf = ctypes.create_unicode_buffer(1024)
        n = u32.SendMessageW(wintypes.HWND(h), WM_GETTEXT, 1024, buf)
        return h, (buf.value[: int(n)] if n else "")
    except Exception:
        return 0, ""


def ime_composing() -> bool:
    """当前输入框是否正处于输入法组字态（拼音尚未上屏）。

    组字期间输入框会临时显示拼音字母（如打「反反复复」时先出现 ffff），
    这不是用户要输入的文字，不能记成文字事件。
    """
    try:
        u32 = ctypes.windll.user32
        imm = ctypes.windll.imm32
        fg = u32.GetForegroundWindow()
        if not fg:
            return False
        imm.ImmGetContext.argtypes = [wintypes.HWND]
        imm.ImmGetContext.restype = wintypes.HIMC
        imm.ImmGetCompositionStringW.argtypes = [
            wintypes.HIMC, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        imm.ImmGetCompositionStringW.restype = ctypes.c_long
        imm.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HIMC]
        tid = u32.GetWindowThreadProcessId(fg, None)
        hwnds = []
        gi = GUITHREADINFO()
        gi.cbSize = ctypes.sizeof(GUITHREADINFO)
        if u32.GetGUIThreadInfo(tid, ctypes.byref(gi)) and gi.hwndFocus:
            hwnds.append(int(gi.hwndFocus))
        hwnds.append(int(fg))
        for h in hwnds:
            himc = imm.ImmGetContext(wintypes.HWND(h))
            if not himc:
                continue
            try:
                if imm.ImmGetCompositionStringW(
                        wintypes.HIMC(himc), GCS_COMPSTR, None, 0) > 0:
                    return True
            finally:
                imm.ImmReleaseContext(wintypes.HWND(h), wintypes.HIMC(himc))
    except Exception:
        pass
    return False


def _is_pinyin_draft(text: str) -> bool:
    """是否像输入法组字时残留的纯拼音草稿（纯 ASCII 字母，短且不含网址/路径）。"""
    t = str(text or "").strip()
    return bool(t) and len(t) <= 40 and t.isascii() and t.isalpha()


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(text or ""))


def _drop_ime_draft_events(events: list[dict]) -> list[dict]:
    """剔除被中文上屏文本替换掉的整串拼音草稿事件（TSF 输入法下 IMM 查不到组字态的兜底）。

    一次中文输入在组字期间可能被焦点轮询连续采样成多条草稿
    （如 fghhhhh → fghhhhhhkkjkj → 发过火哈哈哈哈航空科技科技），
    因此要回溯并合并紧邻中文上屏前的一整串草稿，而不只是最近一条。
    """
    out: list[dict] = []
    for ev in sorted((dict(e) for e in events), key=lambda e: float(e.get("t", 0))):
        if ev.get("kind") == "text":
            cur_text = str(ev.get("text", "")).strip()
            cur_t = float(ev.get("t", 0))
            if _has_cjk(cur_text):
                # 往前回溯连续的拼音草稿（允许夹选词 space/enter，相邻间隔 <=4 秒）
                j = len(out) - 1
                drafts: list[int] = []
                last_t = cur_t
                while j >= 0:
                    p = out[j]
                    pt = float(p.get("t", 0))
                    if last_t - pt > 4.0:
                        break
                    if p.get("kind") == "key" and str(p.get("key", "")) in ("space", "enter"):
                        last_t = pt
                        j -= 1
                        continue
                    if p.get("kind") == "text" and _is_pinyin_draft(str(p.get("text", ""))):
                        drafts.append(j)
                        last_t = pt
                        j -= 1
                        continue
                    break  # 中间发生过其它操作，说明确实是两段独立输入
                if drafts:
                    first = out[drafts[-1]]
                    first_text = str(first.get("text", ""))
                    # 中文只是接着英文草稿追加（而非替换）时，不删英文
                    if not (cur_text.startswith(first_text) or first_text in cur_text):
                        del out[j + 1:]
                        first["text"] = cur_text
                        first["t"] = cur_t
                        if ev.get("source"):
                            first["source"] = ev.get("source")
                        out.append(first)
                        continue
        out.append(ev)
    return out


def _clean_exclude_rects(arr: np.ndarray,
                         exclude_rects: list[tuple[int, int, int, int]]) -> np.ndarray:
    """把浮窗矩形用紧邻区域的中位背景色平铺遮除（纯函数，便于离线验证）。

    旧实现整块复制矩形正下方的画面，浏览器最大化时会把标签栏/文字重复一遍，
    在「查看点击位置」的完整原图里形成明显的界面重影。
    """
    out = arr.copy()
    ih, iw = out.shape[:2]
    for x0, y0, x1, y1 in exclude_rects:
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(iw, int(x1)), min(ih, int(y1))
        if x1 <= x0 or y1 <= y0:
            continue
        band = None
        for sl in (
            slice(y1, min(ih, y1 + 8)),
            slice(max(0, y0 - 8), y0),
            slice(y0, y1),
        ):
            if sl.start < sl.stop:
                cand = out[sl, x0:x1].reshape(-1, 3)
                if cand.size:
                    band = cand
                    break
        if band is None:
            continue
        color = np.median(band, axis=0).astype(np.uint8)
        out[y0:y1, x0:x1] = color[None, None, :]
    return out


def _looks_like_file_copy(text: str) -> bool:
    """复制文件路径/多选文件时剪贴板里是带盘符的路径列表，不当作输入文字。"""
    t = str(text or "").strip()
    if ":\\" not in t and ":/" not in t:
        return False
    return ("\n" in t) or ('"' in t) or len(t) > 260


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
    raw_timeline: list[dict] | None = None,
) -> list[dict]:
    """把录制事件流按原始先后顺序生成可编辑的通用步骤列表（纯函数，便于后台测试）。

    events 每项至少含 {"t": float, "kind": str, ...}：
      kind = click / double_click / right_click / middle_click / drag /
             scrollbar_drag / wheel / text / key / upload
      鼠标类需 x, y, frame_index；drag/scrollbar_drag 另需 dx, dy, duration, path；
      wheel 需 clicks（正=上滚，负=下滚）；upload 需 folder (str), upload_all (bool)。
    frames 为 frame_index -> PIL.Image 的映射（动作发生前的屏幕全图）。
    raw_timeline 为毫秒级原始键鼠时间线，按步骤时间段附到 recorded_trace。
    """
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    events = _drop_ime_draft_events(sorted(events, key=lambda e: float(e.get("t", 0))))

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
        # Ctrl+V 粘贴来的搜索词，回放时先清空旧词再粘贴，避免多轮累积
        from_paste = any(str(item[1]) == "ctrl_v" for item in text_buf)
        content = "".join(str(item[0]) for item in text_buf).strip()
        if content:
            # 清理按 backspace 产生的占位
            content = content.replace("\x08", "").strip()
        if content:
            # 已有上一段文字时先落盘，避免连续文字事件相互覆盖
            if has_cur and cur.get("text"):
                flush()
            cur["text"] = content
            cur["clear_first"] = bool(from_paste)
            cur["recorded_t"] = round(text_start if text_start is not None else until_t, 3)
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
            text_buf.append((str(ev.get("text", "")), str(ev.get("source", ""))))
            text_start = text_start if text_start is not None else t
            if text_frame is None:
                text_frame = ev.get("frame_index")
            last_t = t
            i += 1
            continue

        flush_text(t)

        if kind in ("click", "double_click", "right_click", "middle_click"):
            flush()  # 每个鼠标动作独立一步，便于单独修改
            x, y = int(ev.get("x", 0)), int(ev.get("y", 0))
            fidx = ev.get("frame_index")
            frame = frames.get(fidx) if fidx is not None else None
            act = {"click": "left_click", "double_click": "double_click",
                   "right_click": "right_click", "middle_click": "middle_click"}[kind]
            cur["click_action"] = act
            cur["double_click"] = (act == "double_click")
            cur["recorded_t"] = round(t, 3)
            if ev.get("screen"):
                cur["recorded_screen"] = list(ev["screen"])
            if frame is not None:
                cur.update(build_template(task_dir, frame, (x, y), stamp, seq))
            has_cur = True
            last_t = t
            i += 1
            continue

        if kind in ("drag", "scrollbar_drag"):
            # 按住鼠标按键不放拖动（含拖界面滚动条、拖选文字复制、拖文件）
            flush()
            x, y = int(ev.get("x", 0)), int(ev.get("y", 0))
            fidx = ev.get("frame_index")
            frame = frames.get(fidx) if fidx is not None else None
            cur["click_action"] = "left_drag" if kind == "drag" else kind
            cur["drag_button"] = str(ev.get("button") or "left")
            cur["drag_dx"] = int(ev.get("dx", 0))
            cur["drag_dy"] = int(ev.get("dy", 0))
            cur["drag_duration"] = float(ev.get("duration", 0.5) or 0.5)
            cur["drag_points"] = list(ev.get("path") or [])
            cur["recorded_t"] = round(t, 3)
            cur["recorded_screen"] = list(ev.get("screen") or [])
            if frame is not None:
                cur.update(build_template(task_dir, frame, (x, y), stamp, seq))
            has_cur = True
            last_t = float(ev.get("t_up") or t)
            i += 1
            continue

        if kind == "wheel":
            # 鼠标滚轮：正=向上滚，负=向下滚
            flush()
            x, y = int(ev.get("x", 0)), int(ev.get("y", 0))
            fidx = ev.get("frame_index")
            frame = frames.get(fidx) if fidx is not None else None
            clicks = int(ev.get("clicks", 0) or 0)
            cur["click_action"] = "wheel_up" if clicks > 0 else "wheel_down"
            cur["wheel_clicks"] = abs(clicks) or 1
            cur["recorded_t"] = round(t, 3)
            cur["recorded_screen"] = list(ev.get("screen") or [])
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
                if ev.get("copied_text"):
                    cur["copied_text"] = str(ev["copied_text"])[:200]
                cur["recorded_t"] = round(t, 3)
                has_cur = True
                last_t = t
            i += 1
            continue

        # 其他事件（移动、对话框中间态）忽略
        i += 1

    flush_text(time.time())
    flush()
    steps = [s for s in steps if any(s.get(k) for k in
                                     ("url", "template", "text", "file_path", "key", "seconds"))]
    if raw_timeline:
        # 把毫秒级原始键鼠时间线按时间段附到对应步骤，方便核对「什么时候按了什么」
        ordered = sorted(raw_timeline, key=lambda e: float(e.get("t", 0)))
        for i, s in enumerate(steps):
            t0 = float(s.get("recorded_t") or 0)
            t1 = float(steps[i + 1].get("recorded_t") or 0) if i + 1 < len(steps) else t0 + 1.0
            if t1 <= t0:
                t1 = t0 + 0.5
            trace = [dict(e, t=round(float(e.get("t", 0)), 3)) for e in ordered
                     if t0 - 0.04 <= float(e.get("t", 0)) <= t1 - 0.01]
            if trace:
                s["recorded_trace"] = trace[:60]
    return steps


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
        self._raw_timeline: list[dict] = []   # 完整毫秒级键鼠时间线（按下/松开/轨迹/滚轮）
        self._mouse_down: dict[str, dict] = {}  # 当前按住的鼠标键状态，用于识别拖动与滚动条拖动
        self._ignored_clicks: list[dict] = []  # 被浮窗/保护带/自身进程过滤的点击，用于排查漏录
        self._frames: dict[int, Image.Image] = {}
        self._frame_seq = 0
        self._jpeg_ring: deque = deque()  # (t, seq, jpeg_bytes)
        self._lock = threading.Lock()
        self._grab_lock = threading.Lock()  # 抓屏串行化，避免与视频线程竞争 ImageGrab
        self._capture_errors = 0
        self._grab_errors = 0      # 抓屏异常
        self._video_errors = 0     # 视频写入异常（与抓屏分开统计）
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
        self._ime_seen_t = 0.0
        self._focus_hwnd = 0
        self._focus_text = ""
        self._focus_poll_t = 0.0
        self._draft_text = ""
        self._draft_t = 0.0
        self._ctrl_down = False
        self._shift_down = False
        self._alt_down = False
        self._pending_copy_t = 0.0   # 按下 Ctrl+C 的时间，稍后读取剪贴板核对复制内容
        self._last_move_enq_t = 0.0  # 拖动轨迹采样节流
        try:
            sw, sh = pyautogui.size()
            self._screen_size = [int(sw), int(sh)]
        except Exception:
            self._screen_size = [0, 0]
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
        pressed: set[int] = set()

        def proc(code, wparam, lparam):
            if code >= 0 and not self._stop_event.is_set():
                msg = int(wparam)
                data = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                t = time.perf_counter() - self._start_t
                if msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN):
                    pressed.add(msg)
                    self._event_q.put(("mouse", msg, int(data.pt.x), int(data.pt.y), t))
                elif msg in (WM_LBUTTONUP, WM_RBUTTONUP, WM_MBUTTONUP):
                    pressed.discard(msg - 1)
                    self._event_q.put(("mouse", msg, int(data.pt.x), int(data.pt.y), t))
                elif msg == WM_MOUSEMOVE and pressed:
                    # 仅在按住鼠标键时采样移动轨迹，节流到 20ms，避免事件队列膨胀
                    if t - self._last_move_enq_t >= 0.02:
                        self._last_move_enq_t = t
                        self._event_q.put(("mouse", msg, int(data.pt.x), int(data.pt.y), t))
                elif msg == WM_MOUSEWHEEL:
                    delta = ctypes.c_short((int(data.mouseData) >> 16) & 0xFFFF).value
                    if delta:
                        self._event_q.put(("wheel", int(delta), int(data.pt.x), int(data.pt.y), t))
            return u32.CallNextHookEx(0, code, wparam, lparam)

        return HOOKPROC(proc)

    def _make_key_proc(self):
        u32 = ctypes.windll.user32

        def proc(code, wparam, lparam):
            if code >= 0 and not self._stop_event.is_set():
                # WH_KEYBOARD_LL 回调的 wparam 是消息号（WM_KEYDOWN=256 / WM_KEYUP=257），
                # 真正的虚拟键码在 KBDLLHOOKSTRUCT.vkCode；用错会导致所有按键/快捷键失效。
                data = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(data.vkCode)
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

    def _in_rec_corner(self, x: int, y: int) -> bool:
        """录制浮窗是左上角置顶窗口：仅保护其所在的左上角小带，绝不占用右上角关闭按钮区域。"""
        if not self.exclude_rects:
            return False
        right = max(int(r[2]) for r in self.exclude_rects)
        top = min(int(r[1]) for r in self.exclude_rects)
        bottom = max(int(r[3]) for r in self.exclude_rects)
        return 0 <= x <= right + 16 and y >= max(0, top - 16) and y <= bottom + 24

    def _clean_frame(self, img: Image.Image) -> Image.Image:
        """把录制浮窗所在矩形用相邻背景色平铺遮掉，避免红条/重影被录进模板/视频。"""
        if not self.exclude_rects:
            return img
        try:
            return Image.fromarray(_clean_exclude_rects(np.array(img), self.exclude_rects))
        except Exception:
            return img

    def _capture_error(self, msg: str, category: str = "grab"):
        """分类记录抓屏/视频异常并暴露到界面日志，避免后台线程静默死亡。"""
        with self._lock:
            if category == "video":
                self._video_errors += 1
                quota = self._video_errors <= 3
            else:
                self._grab_errors += 1
                quota = self._grab_errors <= 3
            self._capture_errors = self._grab_errors + self._video_errors
            if quota:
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
        vw, vh = 0, 0  # 自己记住视频尺寸：OpenCV 5.x 的 VideoWriter.get(3/4) 可能返回 0
        interval = 1.0 / self.FPS
        try:
            while not self._stop_event.is_set():
                t0 = time.perf_counter()
                try:
                    img = self._grab()
                except Exception as e:
                    self._capture_error(f"后台抓屏失败：{friendly_msg(e)}", "grab")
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
                        vw, vh = max(2, w - w % 2), max(2, h - h % 2)
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        writer = cv2.VideoWriter(str(video_path), fourcc, float(self.FPS), (vw, vh))
                        if not writer.isOpened():
                            self._capture_error("录制视频编码器初始化失败，步骤模板仍会正常生成", "video")
                            writer = None
                    if writer is not None:
                        cv_img = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
                        if cv_img.shape[1] != vw or cv_img.shape[0] != vh:
                            cv_img = cv2.resize(cv_img, (vw, vh))
                        writer.write(cv_img)
                except Exception as e:
                    self._capture_error(f"写入录制视频失败：{friendly_msg(e)}", "video")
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
            self._capture_error(f"屏幕录制线程异常终止：{friendly_msg(e)}", "grab")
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

    def _append_text_event(self, text: str, source: str, t: float):
        """添加文字输入事件，并按最近 1.5 秒去重，避免键盘/粘贴/焦点轮询重复记录。"""
        text = str(text or "").strip()
        if not text or _looks_like_file_copy(text):
            return
        with self._lock:
            recent = [e for e in self._events[-8:]
                      if e.get("kind") == "text" and abs(t - float(e.get("t", 0))) <= 1.5]
            joined = "".join(str(e.get("text", "")) for e in recent)
        if joined:
            if text in joined:
                return
            if text.startswith(joined):
                extra = text[len(joined):].strip()
                if extra:
                    # 增量直接并入最近一条文字事件，保持同一段输入为一步
                    with self._lock:
                        for ev in reversed(self._events[-8:]):
                            if ev.get("kind") == "text" and \
                                    abs(t - float(ev.get("t", 0))) <= 1.5:
                                ev["text"] = str(ev.get("text", "")) + extra
                                break
                return
        self._append_event({"t": t, "kind": "text", "text": text, "source": source})

    def _flush_draft(self, t: float, force: bool = False):
        """把暂缓的拼音草稿按真实英文输入落盘；稳定无按键或发生点击/切换时提交。"""
        if not self._draft_text:
            return
        if not force and (t - self._draft_t < 2.0 or t - self._ime_seen_t < 1.6):
            return
        text, draft_t = self._draft_text, self._draft_t
        self._draft_text, self._draft_t = "", 0.0
        self._append_text_event(text, "focus_edit", draft_t)

    def _poll_focus_text(self, t: float):
        """轮询当前焦点输入框文本变化，补获输入法上屏的文字。"""
        if ime_composing():
            # 拼音仍在组字候选阶段，此时读到的字母（如 ffff）不是真实输入，
            # 也不更新 _focus_text，等上屏后直接与上次已提交文本比较
            return
        h, s = focused_edit_text()
        if h != self._focus_hwnd:
            self._flush_draft(t, force=True)
            self._focus_hwnd, self._focus_text = h, s
            return
        # TSF 输入法下 IMM 往往查不到组字态：纯 ASCII 拼音字母先暂缓，
        # 若随后被中文上屏替换则不记，若稳定无按键则是真的英文输入
        if (_is_pinyin_draft(s)
                and (t - self._ime_seen_t <= 3.0 or self._draft_text)):
            if s != self._draft_text:
                self._draft_text, self._draft_t = s, t
            self._focus_text = s
            return
        if self._draft_text:
            draft, draft_t = self._draft_text, self._draft_t
            self._draft_text, self._draft_t = "", 0.0
            if not (_has_cjk(s) and 0.0 <= t - draft_t <= 4.0
                    and not s.startswith(draft) and draft not in s):
                self._append_text_event(draft, "focus_edit", draft_t)
        if not s or s == self._focus_text:
            return
        prev = self._focus_text
        self._focus_text = s
        if s.startswith(prev):
            delta = s[len(prev):]
        elif prev and prev in s:
            delta = s.split(prev, 1)[1]
        else:
            delta = s
        if delta.strip():
            # 传当前完整文本，由 _append_text_event 与最近已记录文字比对补增量，
            # 避免逐字输入相同字符（如 111）被误判为重复而丢弃
            self._append_text_event(s, "focus_edit", t)

    def _event_thread(self):
        while not self._stop_event.is_set():
            try:
                item = self._event_q.get(timeout=0.15)
            except queue.Empty:
                item = None
            except Exception:
                break
            if item is not None:
                tag = item[0]
                if tag == "mouse" and len(item) == 5:
                    self._on_mouse(int(item[1]), int(item[2]), int(item[3]), float(item[4]))
                elif tag == "wheel" and len(item) == 5:
                    self._on_wheel(int(item[1]), int(item[2]), int(item[3]), float(item[4]))
                elif tag == "key" and len(item) == 4:
                    self._on_key(int(item[1]), int(item[2]), float(item[3]))
            t = time.perf_counter() - self._start_t
            # 复制快捷键（Ctrl+C）后读取剪贴板，记录「复制了什么」供核对
            if self._pending_copy_t and t - self._pending_copy_t >= 0.25:
                self._pending_copy_t = 0.0
                try:
                    copied = pyperclip.paste() or ""
                except Exception:
                    copied = ""
                if copied:
                    with self._lock:
                        for ev in reversed(self._events[-6:]):
                            if ev.get("kind") == "key" and \
                                    str(ev.get("key", "")).lower() in ("ctrl+c", "win+c"):
                                ev["copied_text"] = copied[:200]
                                break
            # 剪贴板变化监测：捕获 Ctrl+V / 右键粘贴 / 输入法短语上屏
            try:
                txt = pyperclip.paste()
            except Exception:
                txt = ""
            if txt and txt != self._clipboard_prev:
                self._clipboard_prev = txt
                recent_paste = (t - self._paste_time < 2.0)
                ime_or_paste = (t - self._ime_seen_t < 2.0)
                if foreground_pid() != os.getpid() and (recent_paste or ime_or_paste):
                    self._append_text_event(txt, "clipboard", t)
            # 焦点输入框轮询：捕获中文输入法经 IME 上屏、普通按键钩子看不到的文字
            if t - self._focus_poll_t >= 0.20:
                self._focus_poll_t = t
                self._poll_focus_text(t)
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
            self._flush_draft(t)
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

    def _raw(self, kind: str, t: float, **kw):
        """追加一条毫秒级原始键鼠时间线记录（有上限，防止长时间录制占内存）。"""
        if len(self._raw_timeline) >= 20000:
            return
        rec = {"t": round(float(t), 4), "kind": kind}
        rec.update(kw)
        self._raw_timeline.append(rec)

    @staticmethod
    def _is_scrollbar_drag(start: dict, x1: int, y1: int, dx: int, dy: int) -> bool:
        """判断按住左键拖动的是不是窗口滚动条（贴窗口右/下边缘，或长距离纯纵向拖动）。"""
        sx, sy = start["x"], start["y"]
        rect = window_rect_at(sx, sy)
        if rect:
            l, top, r, bottom = rect
            if r - sx <= 28 and abs(dy) >= 20:
                return True
            if bottom - sy <= 28 and abs(dx) >= 20:
                return True
        return abs(dy) >= 120 and abs(dx) <= max(24, abs(dy) * 0.2)

    def _on_mouse(self, msg: int, x: int, y: int, t: float):
        # 点「停止并生成步骤」浮窗（含标题栏关闭按钮）等自身界面不应生成回放步骤
        if msg != WM_MOUSEMOVE:
            reason = None
            if self._in_exclude(x, y):
                reason = "浮窗排除矩形"
            elif self._in_rec_corner(x, y):
                reason = "左上角保护带"
            elif point_pid(x, y) == os.getpid():
                reason = "本软件窗口"
            if reason:
                with self._lock:
                    if len(self._ignored_clicks) < 60:
                        self._ignored_clicks.append({"t": round(t, 2), "x": x, "y": y, "reason": reason})
                return
        else:
            # 移动轨迹只记录按住鼠标键期间的采样，不再做重量级 PID 判断
            for st in self._mouse_down.values():
                path = st["path"]
                if not path or abs(x - path[-1][1]) >= 4 or t - st["last_t"] >= 0.05:
                    path.append((round(t, 3), int(x), int(y)))
                    st["last_t"] = t
                    if len(path) > 160:
                        path.pop(1)
            return

        self._flush_draft(t, force=True)
        btn_of_down = {WM_LBUTTONDOWN: "left", WM_RBUTTONDOWN: "right", WM_MBUTTONDOWN: "middle"}
        btn_of_up = {WM_LBUTTONUP: "left", WM_RBUTTONUP: "right", WM_MBUTTONUP: "middle"}

        if msg in btn_of_down:
            # 先按住不放，等收到「松开」再判断是单击/双击还是拖动，才能完整复原拖动
            btn = btn_of_down[msg]
            self._flush_typed()
            fr = self._frame_for_click(t - 0.12)
            st = {"t": t, "x": int(x), "y": int(y), "button": btn,
                  "frame_index": self._save_frame(*fr) if fr else None,
                  "path": [(round(t, 3), int(x), int(y))], "last_t": t}
            self._mouse_down[btn] = st
            self._raw("mouse_down", t, button=btn, x=int(x), y=int(y))
            return

        if msg in btn_of_up:
            btn = btn_of_up[msg]
            st = self._mouse_down.pop(btn, None)
            self._raw("mouse_up", t, button=btn, x=int(x), y=int(y))
            if st is None:
                return
            dx, dy = int(x) - st["x"], int(y) - st["y"]
            dist = (dx * dx + dy * dy) ** 0.5
            if dist >= 8.0:
                kind = "scrollbar_drag" if (btn == "left" and
                                            self._is_scrollbar_drag(st, int(x), int(y), dx, dy)) else "drag"
                path = st["path"] + [(round(t, 3), int(x), int(y))]
                pts = [[int(px - st["x"]), int(py - st["y"])]
                       for _pt, px, py in _downsample_path(path, 40)]
                ev = {"t": st["t"], "t_up": t, "kind": kind, "button": btn,
                      "x": st["x"], "y": st["y"], "x1": int(x), "y1": int(y),
                      "dx": dx, "dy": dy, "duration": round(max(0.05, t - st["t"]), 3),
                      "path": pts, "frame_index": st["frame_index"],
                      "screen": list(self._screen_size)}
                self._append_event(ev)
                return

            # 短按（未拖动）→ 单击 / 双击 / 右键 / 中键
            if btn == "left":
                if self._last_click and self._last_click[0] == "click" and \
                        self._events and self._events[-1].get("kind") == "click" and \
                        t - self._last_click[1] <= 0.45 and \
                        abs(x - self._last_click[2]) <= 14 and abs(y - self._last_click[3]) <= 14:
                    self._events[-1]["kind"] = "double_click"
                    self._events[-1]["t"] = st["t"]
                    self._last_click = ("double_click", t, st["x"], st["y"])
                    return
                kind = "click"
                self._last_click = ("click", t, st["x"], st["y"])
            else:
                kind = "right_click" if btn == "right" else "middle_click"
            ev = {"t": st["t"], "kind": kind, "x": st["x"], "y": st["y"],
                  "frame_index": st["frame_index"], "screen": list(self._screen_size)}
            self._append_event(ev)

    def _on_wheel(self, delta: int, x: int, y: int, t: float):
        """记录鼠标滚轮：delta > 0 向上滚，delta < 0 向下滚。"""
        if self._in_exclude(x, y) or self._in_rec_corner(x, y) or point_pid(x, y) == os.getpid():
            return
        self._flush_draft(t, force=True)
        clicks = int(round(delta / 120.0)) or (1 if delta > 0 else -1)
        self._raw("wheel", t, x=int(x), y=int(y), delta=int(delta), clicks=clicks)
        fr = self._frame_for_click(t - 0.12)
        ev = {"t": t, "kind": "wheel", "x": int(x), "y": int(y),
              "delta": int(delta), "clicks": clicks,
              "frame_index": self._save_frame(*fr) if fr else None,
              "screen": list(self._screen_size)}
        self._append_event(ev)

    def _on_key(self, vk: int, flags: int, t: float):
        is_up = bool(flags & 0x80)
        mods_now = []
        if self._ctrl_down:
            mods_now.append("ctrl")
        if self._alt_down or (flags & 0x20):
            mods_now.append("alt")
        if self._shift_down:
            mods_now.append("shift")
        # 完整记录每一次按键按下/松开（毫秒时间线，保证「什么时候按了什么」可核对）
        self._raw("key_up" if is_up else "key_down", t,
                  vk=int(vk), name=_vk_name(vk), mods=mods_now)

        mod_name = _MOD_VKS.get(vk, "")
        if is_up:  # 松开按键：清除修饰键状态
            if mod_name == "ctrl":
                self._ctrl_down = False
            elif mod_name == "shift":
                self._shift_down = False
            elif mod_name == "alt":
                self._alt_down = False
            return
        if mod_name:
            if mod_name == "ctrl":
                self._ctrl_down = True
            elif mod_name == "shift":
                self._shift_down = True
            elif mod_name == "alt":
                self._alt_down = True
            return
        if vk == VK_F10 and not self._alt_down and self.stop_hotkey_cb:
            try:
                self.stop_hotkey_cb()
            except Exception:
                pass
            return
        if vk in (VK_PROCESSKEY, VK_PACKET) or ime_composing():
            # 输入法正在处理按键/组字：拼音码和选词回车都不是独立操作，
            # 真实上屏文字稍后经焦点控件/剪贴板补获
            self._ime_seen_t = t
            return
        if vk == VK_V and self._ctrl_down:
            self._paste_time = t
            self._ime_seen_t = t
            # Ctrl+V 粘贴时剪贴板往往没变化，且网页/办公软件的编辑框 UIA 常读不到文字；
            # 必须在按下瞬间主动取剪贴板，否则「复制搜索词 → Ctrl+V」会整段丢失，
            # 导致回放时搜索框为空、后续结果列表步骤全部对不上。
            try:
                pasted = (pyperclip.paste() or "").strip()
            except Exception:
                pasted = ""
            if pasted and not _looks_like_file_copy(pasted):
                self._clipboard_prev = pasted
                self._append_text_event(pasted, "ctrl_v", t)
            return
        if vk == 0x43 and self._ctrl_down:  # Ctrl+C：稍后读取剪贴板核对复制内容
            self._pending_copy_t = t
        mods = []
        if self._ctrl_down:
            mods.append("ctrl")
        if self._alt_down or (flags & 0x20):
            mods.append("alt")
        if vk in SPECIAL_KEYS:
            self._flush_typed()
            key_name = SPECIAL_KEYS[vk]
            # alt+tab 属于系统任务切换，回放会打乱窗口，不生成步骤
            if not (mods == ["alt"] and key_name == "tab"):
                full_key = "+".join(mods + [key_name]) if mods else key_name
                self._append_event({"t": t, "kind": "key", "key": full_key})
            return
        ch = vk_to_char(vk, self._shift_down)
        if ch and (self._ctrl_down or self._alt_down):
            # Ctrl+C / Ctrl+V / Ctrl+W / Alt+N 等快捷键：记成组合键，不能当成普通文字输入
            self._flush_typed()
            self._append_event({"t": t, "kind": "key", "key": "+".join(mods + [ch.lower()])})
            return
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
        # 若停止时鼠标键仍按住，按当前状态补一次松开，保证拖动/点击不丢
        with self._lock:
            pending = dict(self._mouse_down)
            self._mouse_down.clear()
        up_msg = {"left": WM_LBUTTONUP, "right": WM_RBUTTONUP, "middle": WM_MBUTTONUP}
        for btn, st in pending.items():
            try:
                self._on_mouse(up_msg[btn], st["x"], st["y"], st["last_t"] + 0.01)
            except Exception:
                pass
        self._raw("record_stop", time.perf_counter() - self._start_t)
        with self._lock:
            events = list(self._events)
            frames = dict(self._frames)
            timeline = list(self._raw_timeline)
        try:
            self.steps = build_steps(events, frames, self.task_dir, self._stamp,
                                     raw_timeline=timeline)
        except Exception as e:
            self.error = "生成步骤失败：" + friendly_msg(e)
            self.steps = []
        return self.steps, self.video_path


def friendly_msg(exc: Exception) -> str:
    return f"{type(exc).__name__}：{exc}"
