"""任务与步骤的数据模型。

不再有「步骤类型」概念：每一步都是通用步骤，可同时配置
粘贴截图框选位置（左键单击、左键双击、右键单击、中键单击、仅移动不点击、
按住左键拖动、按住左键拖滚动条、滚轮上滚/下滚）
/ 输入文字 / 上传文件夹 / 按键 / 等待，执行时按固定顺序依次执行，
填了就执行、留空就跳过。

任务 JSON 结构：
{
  "name": "我的任务",
  "steps": [
    {"type": "general",
     "template": "templates/btn.png", "click_rx": 0.5, "click_ry": 0.5,
     "click_action": "left_click",
     "text": "hello", "file_path": "C:/上传文件夹", "upload_all": false,
     "key": "", "seconds": 0,
     "confidence": 0.8, "retries": 3, "wait_after": 1, "clear_first": true}
  ]
}
"""
from __future__ import annotations

import json
from pathlib import Path

# 通用步骤类型；旧类型是兼容老任务导入用的，界面不再出现
STEP_TYPES = {
    "general": "通用步骤",
    "open_url": "打开网址",
    "click_image": "点击图片",
    "input_text": "输入文字",
    "wait": "等待",
    "upload_file": "上传文件",
    "download": "下载",
    "press_key": "按键",
}

ALL_TYPES = list(STEP_TYPES.keys())

# 鼠标到达框选位置后的动作（界面单选，互斥；含拖动、滚动条拖动、滚轮）
CLICK_ACTIONS = {
    "left_click": "鼠标左键单击",
    "double_click": "鼠标左键双击",
    "right_click": "鼠标右键单击",
    "middle_click": "鼠标中键单击",
    "move_only": "仅移动到此位置（不点击）",
    "left_drag": "按住左键不放拖动到指定位置",
    "scrollbar_drag": "按住左键不放拖动界面滚动条",
    "wheel_down": "滚轮向下滚动",
    "wheel_up": "滚轮向上滚动",
}
# 界面单选按钮用简短文案，避免右侧编辑区横向被截断
CLICK_ACTION_UI = {
    "left_click": "鼠标左键单击",
    "double_click": "鼠标左键双击",
    "right_click": "鼠标右键单击",
    "middle_click": "鼠标中键单击",
    "move_only": "仅移动不点击",
    "left_drag": "按住左键拖动",
    "scrollbar_drag": "按住左键拖滚动条",
    "wheel_down": "滚轮向下滚动",
    "wheel_up": "滚轮向上滚动",
}
CLICK_ACTION_SHORT = {
    "left_click": "左键单击",
    "double_click": "左键双击",
    "right_click": "右键单击",
    "middle_click": "中键单击",
    "move_only": "仅移动",
    "left_drag": "左键拖动",
    "scrollbar_drag": "拖滚动条",
    "wheel_down": "滚轮下滚",
    "wheel_up": "滚轮上滚",
}
DRAG_ACTIONS = {"left_drag", "scrollbar_drag"}
WHEEL_ACTIONS = {"wheel_down", "wheel_up"}

# 所有动作字段（每一步都拥有全部字段，用哪个填哪个）
COMMON_DEFAULTS = {
    "template": "",             # 点击位置图片（粘贴截图框选的区域）
    "capture_full": "",         # 粘贴的完整原图（供「查看」显示全图）
    "capture_marked": "",       # 完整原图 + 红框 + 黄点标注（供「查看」显示落点）
    "capture_orig": "",         # 兼容旧字段：日志里的原始粘贴截图
    "capture_box": [],          # 框选区域在原图中的像素坐标
    "capture_image_size": [],   # 原始粘贴截图的像素尺寸
    "recorded_anchor": [],      # 录制步骤原始落点 [cx, cy, 原屏宽, 原屏高]，回放时局部查找
    "loop_positions": {},       # 按循环次数分别设置的点击位置 {"1": {...}, "2": {...}}
    "click_rx": 0.5,            # 点击点相对框选区域的横向比例（0~1）
    "click_ry": 0.5,            # 点击点相对框选区域的纵向比例（0~1）
    "click_action": "left_click",  # 鼠标动作：单击/双击/右键/中键/仅移动/左键拖动/拖滚动条/滚轮
    "drag_dx": 0,               # 按住左键拖动终点相对起点的水平位移（录制屏幕物理像素）
    "drag_dy": 0,               # 按住左键拖动终点相对起点的垂直位移
    "drag_duration": 0.5,       # 拖动耗时（秒），复原当时按住的节奏
    "drag_points": [],          # 可选拖动轨迹 [[dx,dy], ...]，完全复原拖动路径
    "drag_button": "left",      # 拖动按键（left / right / middle）
    "wheel_clicks": 0,          # 滚轮格数（正数向上、负数向下）
    "recorded_screen": [],      # 录制时屏幕尺寸 [宽, 高]，回放时按比例缩放拖动距离
    "recorded_t": 0.0,          # 录制原始时间戳（秒），用于核对当时的先后顺序
    "recorded_trace": [],       # 本步对应的原始键鼠明细（毫秒时间线，便于完全复原）
    "copied_text": "",          # 复制快捷键附带读到的剪贴板文本（仅作核对，回放不自动写剪贴板）
    "text": "",                 # 输入内容
    "input_from_clipboard": False,  # 输入内容取本步之前最近一次复制的文本（不改写剪贴板）
    "clear_first": True,        # 输入前是否先清空
    "file_path": "",            # 上传文件夹（兼容旧任务里的单个文件路径）
    "upload_all": False,        # 一次上传文件夹内全部文件（不勾则每轮按顺序传 1 个）
    "key": "",                  # 按键名（enter/tab/esc 等，留空跳过）
    "paste_row_auto": False,    # 按循环次数从起始单元格自动下移行再粘贴（逐行粘贴到表格）
    "copy_row_auto": False,     # 按循环次数从起始单元格自动下移行再复制（逐行复制表格内容）
    "paste_row_stride": 1,      # 每轮下移行数（1 = A1、A2、A3…；2 = A1、A3、A5…）
    "append_prev": False,       # 逐轮追加：不清空目标，光标移到末尾再输入/粘贴（接在上一轮后面）
    "seconds": 0,               # 等待秒数（0 表示不等待）
    "confidence": 0.8,          # 图片匹配置信度
    "image_verify": True,       # 识图复核：核对框选区域/周围内容/落点特征，防止点错相邻目标
    "retries": 3,               # 找不到图片时重试次数
    "wait_after": 1,            # 鼠标动作后等待秒数
}


def context_pad(size: tuple[int, int]) -> int:
    """识图复核用上下文图的单边外扩像素：带出相邻元素，又不引入过多无关背景。"""
    w, h = max(1, size[0]), max(1, size[1])
    return max(28, min(120, int(min(w, h) * 0.8 + 20)))


def get_click_action(step: dict) -> str:
    """取鼠标动作；兼容旧任务里的 double_click 布尔字段。"""
    act = str(step.get("click_action", "") or "").strip()
    if act in CLICK_ACTIONS:
        return act
    return "double_click" if step.get("double_click") else "left_click"


def new_step(step_type: str = "general") -> dict:
    """创建一个新步骤（默认通用步骤，含全部动作字段）。"""
    d = {"type": step_type}
    d.update(COMMON_DEFAULTS)
    return d


def step_summary(step: dict) -> str:
    """生成步骤列表里显示的一行摘要（把所有配置了的内容拼起来）。"""
    parts = []
    if step.get("template"):
        rx = float(step.get("click_rx", 0.5) or 0.5)
        ry = float(step.get("click_ry", 0.5) or 0.5)
        mark = "中心" if abs(rx - 0.5) < 0.02 and abs(ry - 0.5) < 0.02 else f"{int(rx*100)}%,{int(ry*100)}%"
        act_key = get_click_action(step)
        act = CLICK_ACTION_SHORT.get(act_key, "左键单击")
        if act == "仅移动":
            act = "移到"
        name = Path(step["template"]).name
        if act_key in DRAG_ACTIONS:
            dx = int(round(float(step.get("drag_dx", 0) or 0)))
            dy = int(round(float(step.get("drag_dy", 0) or 0)))
            parts.append(f"{act}:{name}({mark})→({dx:+d},{dy:+d})")
        elif act_key in WHEEL_ACTIONS:
            n = abs(int(step.get("wheel_clicks", 0) or 0)) or 1
            parts.append(f"{act}{n}格:{name}({mark})")
        else:
            parts.append(f"{act}:{name}({mark})")
    loops_pos = step.get("loop_positions") or {}
    if isinstance(loops_pos, dict) and loops_pos:
        nums = sorted(int(k) for k in loops_pos if str(k).isdigit())
        if nums:
            parts.append(f"多轮位置:第{','.join(str(n) for n in nums)}轮")
    if step.get("input_from_clipboard"):
        parts.append("输入:最近复制内容")
    elif step.get("text"):
        parts.append(f"输入:{str(step['text'])[:16]}")
    if step.get("file_path"):
        fp = Path(step["file_path"])
        mode = "全部" if step.get("upload_all") else "逐个"
        is_folder = fp.is_dir() or bool(step.get("upload_all")) or not fp.suffix
        parts.append(f"{'文件夹' if is_folder else '上传'}:{fp.name}({mode})")
    if step.get("key"):
        k = str(step["key"])
        if str(step.get("copied_text", "")).strip():
            k += f"(已复制「{str(step['copied_text']).strip()[:12]}」)"
        parts.append(f"按键:{k}")
    if step.get("paste_row_auto"):
        stride = max(1, int(step.get("paste_row_stride", 1) or 1))
        parts.append(f"逐行粘贴:每轮下移{stride}行")
    if step.get("copy_row_auto"):
        stride = max(1, int(step.get("paste_row_stride", 1) or 1))
        parts.append(f"逐行复制:每轮下移{stride}行")
    if step.get("append_prev"):
        parts.append("追加到上轮后面")
    if step.get("seconds") and float(step.get("seconds", 0) or 0) > 0:
        parts.append(f"等待:{step['seconds']}秒")
    return " ".join(parts) if parts else "空白步骤"


def type_label(step_type: str) -> str:
    """把步骤内部标识转成中文名称。"""
    return STEP_TYPES.get(step_type, step_type)


def has_action(step: dict) -> bool:
    """判断一个步骤是否配置了至少一个动作。"""
    return bool(
        step.get("template")
        or step.get("input_from_clipboard")
        or step.get("text") or step.get("file_path")
        or step.get("key")
        or (step.get("seconds") and float(step.get("seconds", 0) or 0) > 0)
    )


# 常见异常名的中文对照（让错误信息不出现英文）
_ERROR_NAMES = {
    "FileNotFoundError": "文件不存在",
    "UnidentifiedImageError": "图片格式无法识别",
    "ImageNotFoundException": "屏幕上未找到图片",
    "PermissionError": "没有权限",
    "TimeoutError": "操作超时",
    "ConnectionError": "连接失败",
    "OSError": "系统错误",
    "ValueError": "数值或参数错误",
    "TypeError": "数据类型错误",
    "KeyError": "数据缺失",
    "IndexError": "数据越界",
    "RuntimeError": "运行错误",
    "Exception": "未知错误",
}


def friendly_error(exc: Exception) -> str:
    """把异常转成中文提示，避免界面出现英文错误名。"""
    name = type(exc).__name__
    cn = _ERROR_NAMES.get(name, "运行出错")
    msg = str(exc).strip()
    return f"{cn}（{msg}）" if msg else cn


def new_task(name: str = "我的任务") -> dict:
    return {"name": name, "steps": []}


def validate_task(task: dict) -> tuple[bool, str]:
    """校验任务结构（只校验结构，动作内容在执行时检查）。"""
    if not isinstance(task, dict):
        return False, "任务不是 JSON 对象"
    if "steps" not in task or not isinstance(task["steps"], list):
        return False, "缺少步骤列表（steps）"
    if not task["steps"]:
        return False, "任务还没有步骤"
    has_any = False
    for i, s in enumerate(task["steps"]):
        if not isinstance(s, dict):
            return False, f"第 {i+1} 步不是对象"
        t = s.get("type", "general")
        if t not in STEP_TYPES:
            return False, f"第 {i+1} 步类型未知：{type_label(t)}"
        if has_action(s):
            has_any = True
    # 「保存并下一步」会自动新增空白步骤，留空的步骤运行时直接跳过，不再拦截运行
    if not has_any:
        return False, "所有步骤都没有配置任何动作"
    return True, ""


def save_task(task: dict, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(task, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def load_task(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
