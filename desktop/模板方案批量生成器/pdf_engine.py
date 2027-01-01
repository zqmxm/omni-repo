"""PDF 可编辑文本与元数据的批量替换（基于 PyMuPDF）。

说明：仅处理 PDF 中可编辑的文本层，扫描件/图片中的文字不属于可编辑文本。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

try:
    import pymupdf
except ImportError:  # 兼容旧版本导入名
    import fitz as pymupdf  # type: ignore

CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _font_for(text: str, base_font: str = "") -> str:
    """按内容选择 PDF 内置字体；中文用 china-s，避免乱码/缺字。"""
    if CJK_RE.search(text):
        return "china-s"
    low = (base_font or "").lower()
    if "courier" in low or "mono" in low:
        return "cour"
    if "times" in low or "serif" in low or "song" in low:
        return "tiro"
    if "bold" in low:
        return "hebo"
    return "helv"


def _span_style(page, rect, page_dict=None):
    """取与矩形重叠最多的文本 span 的字号与颜色。"""
    if page_dict is None:
        page_dict = page.get_text("dict")
    best = None
    best_area = 0.0
    for block in page_dict.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                srect = pymupdf.Rect(span["bbox"])
                inter = srect & rect
                area = inter.get_area() if not inter.is_empty else 0.0
                if area > best_area:
                    best_area = area
                    best = span
    if best is None:
        return 11.0, (0, 0, 0), "helv"
    size = max(4.0, min(72.0, float(best.get("size", 11.0))))
    color_int = int(best.get("color", 0))
    color = ((color_int >> 16) & 255, (color_int >> 8) & 255, color_int & 255)
    return size, color, str(best.get("font", ""))


def _rect_text(page, rect) -> str:
    try:
        return page.get_textbox(rect + (-1, -1, 1, 1)).strip()
    except Exception:
        return ""


def _rect_matches(needle: str, text: str) -> bool:
    """校验命中矩形内是否确为原文；兼容 PDF 抽取时的空白/换行差异。"""
    if needle in text:
        return True
    return re.sub(r"\s+", "", needle) in re.sub(r"\s+", "", text)


def replace_pdf(src: str | Path, dst: str | Path, rules: list[tuple[str, str]],
                case_sensitive: bool = True, replace_metadata: bool = True) -> int:
    """按顺序执行多条替换规则，返回实际替换次数。"""
    src, dst = Path(src), Path(dst)
    if not rules:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve() != dst.resolve():
            dst.write_bytes(src.read_bytes())
        return 0

    doc = pymupdf.open(str(src))
    try:
        if doc.needs_pass:
            raise RuntimeError("PDF 已加密，需要密码才能替换内容")
        total = 0
        for old, new in rules:
            if not old:
                continue
            needle = old if case_sensitive else old.lower()
            for page in doc:
                rects = page.search_for(old)
                if not rects:
                    continue
                if case_sensitive:
                    # MuPDF 搜索默认忽略英文大小写，这里按原文精确核对
                    rects = [r for r in rects
                             if _rect_matches(needle, _rect_text(page, r))]
                if not rects:
                    continue
                page_dict = page.get_text("dict")
                styles = [(_span_style(page, r, page_dict), r) for r in rects]
                # 只擦除命中的文字矩形，不动图片和线稿
                for r in rects:
                    page.add_redact_annot(r, fill=None)
                page.apply_redactions(
                    images=pymupdf.PDF_REDACT_IMAGE_NONE,
                    graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                    text=pymupdf.PDF_REDACT_TEXT_REMOVE,
                )
                for (size, color, base_font), r in styles:
                    fontname = _font_for(new, base_font)
                    x0 = max(0, r.x0 - 1)
                    y0 = max(0, r.y0 - 2)
                    x1 = min(page.rect.x1 - 2, r.x1 + max(24, len(new) * size * 0.75))
                    y1 = min(page.rect.y1 - 2, r.y1 + 4)
                    box = pymupdf.Rect(x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))
                    # 字号自适应，尽量完整放入替换后的文字
                    fitted = False
                    cur_size = size
                    while cur_size >= 4.0:
                        rc = page.insert_textbox(
                            box, new, fontname=fontname, fontsize=cur_size,
                            color=color, overlay=True,
                        )
                        if rc >= 0:
                            fitted = True
                            break
                        cur_size -= 1.0
                    if not fitted:
                        page.insert_text(
                            (box.x0, box.y1 - 3), new, fontname=fontname,
                            fontsize=4.0, color=color, overlay=True,
                        )
                    total += 1

            if replace_metadata:
                meta = doc.metadata or {}
                changed = False
                new_meta = {}
                for key, val in meta.items():
                    if isinstance(val, str) and val and (old if case_sensitive else old.lower()) in (
                            val if case_sensitive else val.lower()):
                        if case_sensitive:
                            new_meta[key] = val.replace(old, new)
                        else:
                            new_meta[key] = re.sub(re.escape(old), lambda _m: new, val, flags=re.I)
                        changed = True
                    else:
                        new_meta[key] = val
                if changed:
                    doc.set_metadata(new_meta)
                    total += 1

        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = str(dst) + ".tmp"
        doc.save(tmp, garbage=3, deflate=True)
        os.replace(tmp, dst)
        return total
    finally:
        doc.close()
