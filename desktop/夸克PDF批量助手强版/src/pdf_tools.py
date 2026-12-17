from __future__ import annotations

import io
from pathlib import Path
from typing import Callable, Iterable

from core import parse_page_range, parse_rect

try:
    import fitz  # PyMuPDF
except ImportError:  # 按需报错，不影响 GUI 启动
    fitz = None

try:
    from PIL import Image
except ImportError:
    Image = None


Progress = Callable[[int, int, str], None]


def _notify(cb: Progress | None, current: int, total: int, message: str) -> None:
    if cb:
        cb(current, total, message)


def _require(module, install_name: str) -> None:
    if module is None:
        raise RuntimeError(f"缺少依赖：{install_name}。请先执行 python -m pip install -r requirements.txt")


def _fitz_doc(path: str | Path):
    _require(fitz, "PyMuPDF")
    return fitz.open(str(path))


def render_page(page, dpi: int = 150):
    _require(Image, "Pillow")
    scale = max(36, int(dpi)) / 72.0
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _save_images_as_pdf(images: Iterable, output: str | Path, dpi: int = 150) -> None:
    _require(Image, "Pillow")
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    first = True
    for image in images:
        img = image.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PDF", resolution=float(dpi))
        sub = fitz.open(stream=buf.getvalue(), filetype="pdf")
        if first:
            sub.save(str(out))
            first = False
        else:
            base = fitz.open(str(out))
            base.insert_pdf(sub)
            base.saveIncr()
            base.close()
        sub.close()
    if first:
        raise RuntimeError("没有可写入的图片")


def _text_page_count(lines: list[str], per_page: int = 46) -> list[list[str]]:
    return [lines[i:i + per_page] for i in range(0, len(lines), per_page)] or [["（无文字内容）"]]


def _write_text_pdf(lines: list[str], output: str | Path, font_size: float = 10.5) -> None:
    doc = fitz.open()
    for chunk in _text_page_count(lines):
        page = doc.new_page()
        y = 54.0
        for line in chunk:
            rect = fitz.Rect(48, y, page.rect.width - 48, y + 18)
            try:
                used = page.insert_textbox(rect, str(line), fontname="china-s", fontsize=font_size)
            except Exception:
                used = page.insert_textbox(rect, str(line), fontsize=font_size)
            if used < 0:
                page = doc.new_page()
                y = 54.0
                rect = fitz.Rect(48, y, page.rect.width - 48, y + 18)
                try:
                    page.insert_textbox(rect, str(line), fontname="china-s", fontsize=font_size)
                except Exception:
                    page.insert_textbox(rect, str(line), fontsize=font_size)
            y += 20.0
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    doc.close()


def _ocr_page(page, lang: str = "chi_sim+eng") -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("OCR 需要 pytesseract，请先安装依赖") from exc
    image = render_page(page)
    return pytesseract.image_to_string(image, lang=lang)


def pdf_to_word(input_path: str | Path, output_path: str | Path, *, dpi: int = 150,
                ocr: bool = False, progress: Progress | None = None) -> None:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("PDF 转 Word 需要 python-docx") from exc
    doc = _fitz_doc(input_path)
    out = Document()
    total = len(doc)
    for index, page in enumerate(doc, 1):
        text = page.get_text("text").strip()
        if ocr and len(text) < 8:
            try:
                text = _ocr_page(page).strip()
            except RuntimeError:
                pass
        if text:
            for line in text.splitlines():
                if line.strip():
                    out.add_paragraph(line.strip())
        else:
            image = render_page(page, dpi)
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            out.add_picture(buf, width=out.sections[-1].page_width - out.sections[-1].left_margin
                            - out.sections[-1].right_margin)
        _notify(progress, index, total, f"正在转换第 {index}/{total} 页")
    out.save(str(output_path))
    doc.close()


def word_to_pdf(input_path: str | Path, output_path: str | Path,
                progress: Progress | None = None) -> None:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("Word 转 PDF 需要 python-docx") from exc
    doc = Document(str(input_path))
    lines: list[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            lines.append(para.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            lines.append(" | ".join(cells))
    _notify(progress, 1, 2, "正在写入 PDF")
    _write_text_pdf(lines, output_path)
    _notify(progress, 2, 2, "完成")


def pdf_to_excel(input_path: str | Path, output_path: str | Path,
                 progress: Progress | None = None) -> None:
    try:
        from openpyxl import Workbook
    except ImportError as exc:
        raise RuntimeError("PDF 转 Excel 需要 openpyxl") from exc
    doc = _fitz_doc(input_path)
    wb = Workbook()
    ws = wb.active
    ws.title = "PDF内容"
    row = 1
    total = len(doc)
    for index, page in enumerate(doc, 1):
        blocks = page.get_text("blocks") or []
        for block in blocks:
            text = str(block[4]).strip() if len(block) > 4 else ""
            if text:
                ws.cell(row=row, column=1, value=text)
                row += 1
        _notify(progress, index, total, f"正在提取第 {index}/{total} 页")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out))
    doc.close()


def excel_to_pdf(input_path: str | Path, output_path: str | Path,
                 progress: Progress | None = None) -> None:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("Excel 转 PDF 需要 openpyxl") from exc
    wb = load_workbook(str(input_path), read_only=True, data_only=True)
    lines: list[str] = []
    sheets = list(wb.worksheets)
    for idx, ws in enumerate(sheets, 1):
        lines.append(f"工作表：{ws.title}")
        for row in ws.iter_rows(values_only=True):
            values = ["" if value is None else str(value) for value in row]
            line = " | ".join(values).rstrip(" |")
            if line.strip():
                lines.append(line)
        _notify(progress, idx, len(sheets), f"正在读取工作表 {ws.title}")
    _write_text_pdf(lines, output_path)
    wb.close()


def pdf_to_ppt(input_path: str | Path, output_path: str | Path, *, dpi: int = 120,
               progress: Progress | None = None) -> None:
    try:
        from pptx import Presentation
        from pptx.util import Inches
    except ImportError as exc:
        raise RuntimeError("PDF 转 PPT 需要 python-pptx") from exc
    doc = _fitz_doc(input_path)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    total = len(doc)
    for index, page in enumerate(doc, 1):
        image = render_page(page, dpi)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        slide = prs.slides.add_slide(blank)
        slide.shapes.add_picture(buf, 0, 0, width=prs.slide_width, height=prs.slide_height)
        _notify(progress, index, total, f"正在生成第 {index}/{total} 张幻灯片")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    doc.close()


def ppt_to_pdf(input_path: str | Path, output_path: str | Path,
               progress: Progress | None = None) -> None:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise RuntimeError("PPT 转 PDF 需要 python-pptx") from exc
    prs = Presentation(str(input_path))
    lines: list[str] = []
    total = len(prs.slides)
    for index, slide in enumerate(prs.slides, 1):
        lines.append(f"第 {index} 页")
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                text = shape.text_frame.text.strip()
                if text:
                    lines.extend(text.splitlines())
        _notify(progress, index, total, f"正在读取第 {index}/{total} 页")
    _write_text_pdf(lines, output_path)


def pdf_to_images(input_path: str | Path, output_dir: str | Path, *, fmt: str = "png",
                  dpi: int = 150, progress: Progress | None = None) -> None:
    doc = _fitz_doc(input_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "jpg" if fmt.lower() in {"jpg", "jpeg"} else "png"
    total = len(doc)
    stem = Path(input_path).stem
    for index, page in enumerate(doc, 1):
        image = render_page(page, dpi)
        target = out_dir / f"{stem}_第{index:03d}页.{ext}"
        if ext == "jpg":
            image.save(target, quality=92)
        else:
            image.save(target)
        _notify(progress, index, total, f"正在导出第 {index}/{total} 页")
    doc.close()


def images_to_pdf(input_paths: list[str | Path], output_path: str | Path, *, dpi: int = 150,
                  progress: Progress | None = None) -> None:
    _require(Image, "Pillow")
    images = []
    total = len(input_paths)
    for index, path in enumerate(input_paths, 1):
        img = Image.open(str(path))
        if img.mode == "RGBA":
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.getchannel("A"))
            img = bg
        images.append(img)
        _notify(progress, index, total, f"正在读取第 {index}/{total} 张图片")
    _save_images_as_pdf(images, output_path, dpi=dpi)


def merge_pdfs(input_paths: list[str | Path], output_path: str | Path,
               progress: Progress | None = None) -> None:
    merged = fitz.open()
    total = len(input_paths)
    for index, path in enumerate(input_paths, 1):
        sub = _fitz_doc(path)
        merged.insert_pdf(sub)
        sub.close()
        _notify(progress, index, total, f"正在合并 {Path(path).name}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    merged.save(str(out))
    merged.close()


def split_pdf(input_path: str | Path, output_dir: str | Path, *, page_range: str = "",
              progress: Progress | None = None) -> None:
    doc = _fitz_doc(input_path)
    pages = parse_page_range(page_range, len(doc))
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(input_path).stem
    total = len(pages)
    for seq, page_index in enumerate(pages, 1):
        sub = fitz.open()
        sub.insert_pdf(doc, from_page=page_index, to_page=page_index)
        target = out_dir / f"{stem}_第{page_index + 1:03d}页.pdf"
        sub.save(str(target))
        sub.close()
        _notify(progress, seq, total, f"正在拆分第 {page_index + 1} 页")
    doc.close()


def compress_pdf(input_path: str | Path, output_path: str | Path,
                 progress: Progress | None = None) -> None:
    doc = _fitz_doc(input_path)
    _notify(progress, 1, 2, "正在压缩对象与图片流")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out), garbage=4, deflate=True, deflate_images=True,
             deflate_fonts=True, clean=True)
    _notify(progress, 2, 2, "完成")
    doc.close()


def extract_text(input_path: str | Path, output_path: str | Path, *, ocr: bool = False,
                 progress: Progress | None = None) -> None:
    doc = _fitz_doc(input_path)
    chunks: list[str] = []
    total = len(doc)
    for index, page in enumerate(doc, 1):
        text = page.get_text("text").strip()
        if ocr and len(text) < 8:
            try:
                text = _ocr_page(page).strip()
            except RuntimeError:
                text = ""
        chunks.append(f"===== 第 {index} 页 =====\n{text}")
        _notify(progress, index, total, f"正在提取第 {index}/{total} 页")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n\n".join(chunks), encoding="utf-8")
    doc.close()


def encrypt_decrypt(input_path: str | Path, output_path: str | Path, *,
                    mode: str = "encrypt", password: str = "",
                    progress: Progress | None = None) -> None:
    if not password:
        raise RuntimeError("加密/解密必须填写密码")
    doc = _fitz_doc(input_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if mode == "decrypt":
        if doc.needs_pass and not doc.authenticate(password):
            doc.close()
            raise RuntimeError("密码错误，无法解密")
        _notify(progress, 1, 2, "正在保存未加密副本")
        doc.save(str(out), encryption=fitz.PDF_ENCRYPT_NONE)
    else:
        if doc.needs_pass and not doc.authenticate(password):
            doc.close()
            raise RuntimeError("源 PDF 已加密，请先填写原密码")
        _notify(progress, 1, 2, "正在写入 AES-256 加密")
        doc.save(str(out), encryption=fitz.PDF_ENCRYPT_AES_256,
                 owner_pw=password, user_pw=password)
    _notify(progress, 2, 2, "完成")
    doc.close()


def _load_cv2():
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("图像修复功能需要 opencv-python-headless 和 numpy") from exc
    return cv2, np


def remove_handwriting(input_path: str | Path, output_path: str | Path, *, dpi: int = 150,
                       progress: Progress | None = None) -> None:
    cv2, np = _load_cv2()
    doc = _fitz_doc(input_path)
    pages = []
    total = len(doc)
    for index, page in enumerate(doc, 1):
        image = render_page(page, dpi)
        arr = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(arr, cv2.COLOR_BGR2HSV)
        dark = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([179, 70, 145]))
        blue = cv2.inRange(hsv, np.array([90, 55, 35]), np.array([140, 255, 255]))
        mask = cv2.bitwise_or(dark, blue)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        thin = cv2.subtract(mask, cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel))
        thin = cv2.dilate(thin, kernel, iterations=1)
        repaired = cv2.inpaint(arr, thin, 3, cv2.INPAINT_TELEA)
        pages.append(Image.fromarray(cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)))
        _notify(progress, index, total, f"正在修复第 {index}/{total} 页")
    _save_images_as_pdf(pages, output_path, dpi=dpi)
    doc.close()


def remove_watermark(input_path: str | Path, output_path: str | Path, *, keyword: str = "",
                     dpi: int = 150, progress: Progress | None = None) -> None:
    doc = _fitz_doc(input_path)
    hit = 0
    if keyword:
        for page in doc:
            rects = page.search_for(keyword)
            for rect in rects:
                page.add_redact_annot(rect, fill=(1, 1, 1))
                hit += 1
            page.apply_redactions()
    if hit == 0:
        cv2, np = _load_cv2()
        pages = []
        total = len(doc)
        for index, page in enumerate(doc, 1):
            image = render_page(page, dpi)
            arr = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
            mask = cv2.inRange(gray, 175, 235)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
                                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
            repaired = cv2.inpaint(arr, mask, 3, cv2.INPAINT_TELEA)
            pages.append(Image.fromarray(cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB)))
            _notify(progress, index, total, f"正在修复第 {index}/{total} 页")
        _save_images_as_pdf(pages, output_path, dpi=dpi)
    else:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out))
        _notify(progress, 1, 1, "已按关键字清除文字水印")
    doc.close()


def smart_erase(input_path: str | Path, output_path: str | Path, *, rect_text: str = "",
                page_range: str = "", dpi: int = 150,
                progress: Progress | None = None) -> None:
    cv2, np = _load_cv2()
    doc = _fitz_doc(input_path)
    index0 = parse_page_range(page_range, len(doc))
    pages_to_erase = set(index0) if page_range.strip() else set(range(len(doc)))
    scale = dpi / 72.0
    images = []
    total = len(doc)
    for index, page in enumerate(doc):
        rect = parse_rect(rect_text, page.rect) if rect_text.strip() else None
        image = render_page(page, dpi)
        if index in pages_to_erase and rect:
            arr = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            x1, y1, x2, y2 = [int(round(v * scale)) for v in rect]
            mask = np.zeros(arr.shape[:2], dtype=np.uint8)
            cv2.rectangle(mask, (x1, y1), (x2, y2), 255, thickness=-1)
            repaired = cv2.inpaint(arr, mask, 5, cv2.INPAINT_TELEA)
            image = Image.fromarray(cv2.cvtColor(repaired, cv2.COLOR_BGR2RGB))
        images.append(image)
        _notify(progress, index + 1, total, f"正在处理第 {index + 1}/{total} 页")
    _save_images_as_pdf(images, output_path, dpi=dpi)
    doc.close()
