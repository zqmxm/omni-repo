from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

APP_NAME = "夸克PDF批量助手强版"
APP_VERSION = "1.0.0"

SUPPORTED_EXTS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff",
}


@dataclass(frozen=True)
class FunctionItem:
    key: str
    name: str
    hint: str
    suffix: str = ".pdf"
    out_mode: str = "file"  # file | folder


FUNCTIONS: tuple[FunctionItem, ...] = (
    FunctionItem("pdf_to_word", "PDF 转 Word", "提取文字与必要页面图片，生成 DOCX", ".docx"),
    FunctionItem("word_to_pdf", "Word 转 PDF", "读取段落与表格生成 PDF", ".pdf"),
    FunctionItem("pdf_to_excel", "PDF 转 Excel", "按文本块整理为 XLSX", ".xlsx"),
    FunctionItem("excel_to_pdf", "Excel 转 PDF", "按工作表和行生成 PDF", ".pdf"),
    FunctionItem("pdf_to_ppt", "PDF 转 PPT", "每页渲染为一张幻灯片", ".pptx"),
    FunctionItem("ppt_to_pdf", "PPT 转 PDF", "提取幻灯片文字与图片生成 PDF", ".pdf"),
    FunctionItem("pdf_to_images", "PDF 转图片", "每页导出为 PNG/JPG", "", "folder"),
    FunctionItem("images_to_pdf", "图片转 PDF", "多张图片合并为一个 PDF", ".pdf"),
    FunctionItem("merge_pdfs", "PDF 合并", "多个 PDF 合并为一个", ".pdf"),
    FunctionItem("split_pdf", "PDF 拆分", "按页或页范围拆成多个 PDF", "", "folder"),
    FunctionItem("compress_pdf", "PDF 压缩", "去重、压缩流、清理无用对象", "_compressed.pdf"),
    FunctionItem("extract_text", "PDF 提取文字", "导出文本层；扫描件可启用 OCR", ".txt"),
    FunctionItem("remove_handwriting", "PDF 去手写", "修复疑似手写细笔画", "_nohandwriting.pdf"),
    FunctionItem("remove_watermark", "PDF 去水印", "按关键字或浅灰像素修复水印", "_nowatermark.pdf"),
    FunctionItem("smart_erase", "PDF 智能消除", "按指定区域修复内容", "_erased.pdf"),
    FunctionItem("encrypt_decrypt", "PDF 加密 / 解密", "AES-256 加密或按密码解密", "_secured.pdf"),
)

FUNCTION_MAP = {item.key: item for item in FUNCTIONS}


def safe_filename(name: str) -> str:
    """把任意文件名清理成 Windows 安全名称。"""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return cleaned or "output"


def discover_inputs(paths: Iterable[str], recursive: bool = True) -> list[Path]:
    """从文件/文件夹列表展开出支持处理的文件。"""
    found: list[Path] = []
    seen: set[str] = set()
    for raw in paths:
        path = Path(raw).expanduser()
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = list(path.rglob("*") if recursive else path.glob("*"))
        else:
            continue
        for item in candidates:
            if not item.is_file() or item.suffix.lower() not in SUPPORTED_EXTS:
                continue
            key = str(item.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(item)
    return sorted(found, key=lambda p: str(p).lower())


def ensure_dir(path: str | Path) -> Path:
    out = Path(path).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    return out


def format_size(size: int) -> str:
    units = ("B", "KB", "MB", "GB")
    value = float(max(0, size))
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def parse_page_range(text: str, page_count: int) -> list[int]:
    """解析 1-3,5,8- 形式的页码，返回 0 基页码。"""
    if page_count <= 0:
        return []
    text = (text or "").strip()
    if not text:
        return list(range(page_count))
    result: set[int] = set()
    for part in re.split(r"[,，;；\s]+", text):
        if not part:
            continue
        if "-" in part:
            left, _, right = part.partition("-")
            start = int(left) if left.strip() else 1
            end = int(right) if right.strip() else page_count
        else:
            start = end = int(part)
        if start > end:
            start, end = end, start
        for num in range(max(1, start), min(page_count, end) + 1):
            result.add(num - 1)
    return sorted(result) or list(range(page_count))


def parse_rect(text: str, page_rect=None) -> tuple[float, float, float, float] | None:
    """解析 x1,y1,x2,y2，单位与 PDF 页面坐标一致。"""
    raw = (text or "").strip()
    if not raw:
        return None
    nums = [float(x) for x in re.split(r"[,，\s]+", raw) if x]
    if len(nums) != 4:
        raise ValueError("消除区域必须是 4 个数字：x1,y1,x2,y2")
    x1, y1, x2, y2 = nums
    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1
    if page_rect is not None:
        x1 = max(page_rect.x0, min(page_rect.x1, x1))
        x2 = max(page_rect.x0, min(page_rect.x1, x2))
        y1 = max(page_rect.y0, min(page_rect.y1, y1))
        y2 = max(page_rect.y0, min(page_rect.y1, y2))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("消除区域面积为空，请重新输入")
    return x1, y1, x2, y2


def output_path_for(input_path: Path, output_dir: Path, suffix: str, extra: str = "") -> Path:
    name = safe_filename(input_path.stem) + extra + suffix
    candidate = output_dir / name
    index = 2
    while candidate.exists():
        candidate = output_dir / f"{safe_filename(input_path.stem)}{extra}_{index}{suffix}"
        index += 1
    return candidate
