"""OCR 文字识别：基于 rapidocr_onnxruntime，纯本地、无需联网、中文支持好。

用于教学时对框选区域做文字识别，并在整张截图上找文字位置。
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from PIL import Image

_engine = None
_engine_lock = threading.Lock()


def get_engine():
    """惰性加载 OCR 引擎（首次调用稍慢）。"""
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                from rapidocr_onnxruntime import RapidOCR
                _engine = RapidOCR()
    return _engine


def _to_array(image) -> np.ndarray:
    if isinstance(image, (str, Path)):
        img = Image.open(image).convert("RGB")
    elif isinstance(image, Image.Image):
        img = image.convert("RGB")
    else:
        img = Image.fromarray(image).convert("RGB")
    return np.array(img)


def recognize(image, detail: bool = False) -> list:
    """识别图片中的文字。

    返回 [{text, box, confidence}, ...]，box 为四点坐标。
    detail=False 时仅返回文字列表。
    """
    arr = _to_array(image)
    engine = get_engine()
    result, _ = engine(arr)
    if not result:
        return []
    items = []
    for box, text, score in result:
        items.append({
            "text": str(text).strip(),
            "box": box,
            "confidence": float(score),
        })
    if detail:
        return items
    return [i["text"] for i in items if i["text"]]


def recognize_region(image, x1: int, y1: int, x2: int, y2: int) -> str:
    """识别框选区域内的文字，返回合并后的文本。"""
    if isinstance(image, (str, Path)):
        img = Image.open(image).convert("RGB")
    elif isinstance(image, Image.Image):
        img = image.convert("RGB")
    else:
        img = Image.fromarray(image).convert("RGB")
    # 裁剪并确保区域有效
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(img.width, int(x2)), min(img.height, int(y2))
    if x2 <= x1 or y2 <= y1:
        return ""
    crop = img.crop((x1, y1, x2, y2))
    texts = recognize(crop)
    return " ".join(t for t in texts if t)


def box_center(box) -> tuple[float, float]:
    """计算 OCR 识别框的中心点。"""
    xs = [p[0] for p in box]
    ys = [p[1] for p in box]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def find_text(image, keyword: str) -> tuple[float, float] | None:
    """在图片中查找包含 keyword 的文字，返回其中心像素坐标。"""
    items = recognize(image, detail=True)
    keyword = keyword.strip()
    for item in items:
        if keyword and keyword in item["text"]:
            return box_center(item["box"])
    # 退而求其次：模糊包含
    for item in items:
        if keyword and any(ch in item["text"] for ch in keyword[:3]):
            return box_center(item["box"])
    return None
