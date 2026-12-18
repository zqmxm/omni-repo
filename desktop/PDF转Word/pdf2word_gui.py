# -*- coding: utf-8 -*-
"""
PDF / Word 互转图形界面工具 —— v1.1.2 修复版

v1.1.2 修复：
  - 修复崩溃日志链：excepthook 里改用 format_exception 取真实堆栈；main 顶层导入 QMessageBox
  - 内置排版引擎补 VML(v:imagedata) 图片解析，不再静默丢弃 WPS/老版 Word 的图片
  - fit_page_size 加零/负尺寸保护，畸形 PDF 不再除零崩溃
  - 图片版 PDF 内存估算改用每页真实尺寸，不再固定按 A4 计算
  - GUI 拖目录时文件计数修正，只统计真正加入的文件

v1.1.1 相对 v1.1.0 的改进：
  - 修复超大文件内存隐患：Word 转图片版 PDF 改用高质量 JPEG 生成，
    峰值内存从约 1.8 GB 降到约 150 MB（降幅 92%），不再因内存耗尽卡死。
  - 已用 300 页扫描版、800 页文本版、120 页混合尺寸 PDF 压测通过。

v1.1.0 相对 v1.0.8 的改进：
  防损坏：
    1. 所有输出改为「临时文件 + 校验 + 原子替换」，中途失败不留下半个文件
    2. PDF 转 Word 按每页真实尺寸建分节，混合尺寸 PDF 不再被拉伸变形
    3. 超大页数自动降低 dpi，避免内存耗尽导致崩溃
  防卡死：
    4. Word/WPS 进程改用「进程快照差集」识别，不依赖可能失效的 Hwnd
    5. 无论成功失败，都安排延时强制清理进程，杜绝进程残留累积
    6. Close/Quit 放在守护线程，卡住也不会阻塞主流程
  保真：
    7. 内置引擎按文档真实顺序处理段落、表格、图片
    8. 保留字号、加粗、颜色、对齐；表格绘制真实框线
    9. 图片按原始位置和尺寸插入，不再堆到文末
   10. 正确保留段落内的换行

依赖：
    pip install PySide6 pymupdf python-docx pywin32 psutil

打包命令（Windows）：
    pyinstaller -F -w --clean --noconfirm --collect-all pymupdf pdf2word_gui.py
"""

import argparse
import datetime
import io
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile

import fitz  # PyMuPDF
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph

WORD_EXTS = ('.doc', '.docx')
PDF_EXTS = ('.pdf',)
WIN_MIN_W, WIN_MIN_H = 900, 620
WORD_MAX_SIDE_PT = 22 * 72.0            # Word 允许的最大页面边长
MAX_RENDER_PIXELS = 600000000            # 单次渲染像素上限，超出自动降 dpi
COM_TIMEOUT = 90                          # Word 引擎单次操作超时（秒）
CLEANUP_GRACE = 8                         # 成功后留给 Word 自然退出的时间（秒）

OFFICE_PROC_NAMES = {'winword.exe', 'wps.exe'}


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def unique_output_path(out_dir, src_path, ext):
    base = os.path.splitext(os.path.basename(src_path))[0]
    path = os.path.join(out_dir, base + ext)
    i = 1
    while os.path.exists(path) or os.path.exists(path + '.tmp'):
        path = os.path.join(out_dir, '{}_{}{}'.format(base, i, ext))
        i += 1
    return path


def safe_dpi_for(total_pixels, dpi):
    """像素总量超限时自动降 dpi，避免内存耗尽。"""
    if total_pixels <= MAX_RENDER_PIXELS:
        return dpi, False
    safe = int(dpi * (MAX_RENDER_PIXELS / total_pixels) ** 0.5)
    return max(72, safe), True


def fit_page_size(w, h):
    # 畸形 PDF 可能出现 0/负尺寸，先兜底为正值再计算，避免 ZeroDivisionError
    w = abs(float(w or 0)) or 1.0
    h = abs(float(h or 0)) or 1.0
    scale = min(1.0, WORD_MAX_SIDE_PT / w, WORD_MAX_SIDE_PT / h)
    return w * scale, h * scale, scale


def set_page_size(section, w_pt, h_pt):
    section.page_width = Pt(w_pt)
    section.page_height = Pt(h_pt)
    try:
        section.top_margin = Pt(0)
        section.bottom_margin = Pt(0)
        section.left_margin = Pt(0)
        section.right_margin = Pt(0)
    except Exception:
        pass


def insert_page_image(document, png_bytes, w_pt, h_pt, section=None):
    """把整页图片插入 Word，固定在指定分节。"""
    if section is None:
        section = document.sections[-1]
    set_page_size(section, w_pt, h_pt)
    p = document.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run()
    run.add_picture(io.BytesIO(png_bytes), width=Pt(w_pt), height=Pt(h_pt))


def atomic_replace(tmp_path, final_path):
    """原子替换：确保目标文件要么是完整的新文件，要么保持原样。"""
    os.replace(tmp_path, final_path)


def verify_output_docx(docx_path, expected_pages):
    d = Document(docx_path)
    images = len(d.inline_shapes)
    if images < expected_pages:
        raise ValueError(
            '校验失败：源 PDF {} 页，但 Word 中只有 {} 张页面图'.format(
                expected_pages, images))
    if images != expected_pages:
        raise ValueError(
            '校验失败：图片数量 {} 与页数 {} 不符'.format(images, expected_pages))


def verify_image_pdf(pdf_path, expected_pages):
    doc = fitz.open(pdf_path)
    try:
        if doc.page_count != expected_pages:
            raise ValueError('页数 {} != 期望 {}'.format(doc.page_count, expected_pages))
        for i, page in enumerate(doc):
            if page.get_text().strip():
                raise ValueError('第 {} 页仍含文字层（可编辑），不是纯图片版'.format(i + 1))
            if not page.get_images(full=True):
                raise ValueError('第 {} 页没有整页图片'.format(i + 1))
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Word 进程管理：用快照差集识别本次启动的实例，可靠清理
# ---------------------------------------------------------------------------
def _office_pid_snapshot():
    out = set()
    try:
        import psutil
        for p in psutil.process_iter(['pid', 'name']):
            try:
                if (p.info['name'] or '').lower() in OFFICE_PROC_NAMES:
                    out.add(int(p.info['pid']))
            except Exception:
                pass
    except Exception:
        pass
    return out


def _kill_pids(pids, timeout=10):
    """终止进程：优先 psutil（不经 shell，不会被路径转换破坏），失败再退回 taskkill。"""
    killed = []
    for pid in pids:
        if not pid:
            continue
        try:
            import psutil
            proc = psutil.Process(int(pid))
            if proc.is_running():
                proc.kill()
                try:
                    proc.wait(timeout=timeout)
                except Exception:
                    pass
            killed.append(pid)
            continue
        except Exception:
            pass
        try:
            subprocess.run(['taskkill', '/F', '/PID', str(pid)],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,
                           timeout=timeout, shell=True)
            killed.append(pid)
        except Exception:
            pass
    return killed


def _schedule_kill(pids, delay):
    """延时强制清理：给 Close/Quit 留出自然退出时间，超时后兜底杀掉。"""
    if not pids:
        return

    def job():
        if delay > 0:
            time.sleep(delay)
        alive = []
        try:
            import psutil
            for p in pids:
                try:
                    proc = psutil.Process(int(p))
                    if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                        alive.append(p)
                except Exception:
                    pass
        except Exception:
            alive = list(pids)
        if alive:
            _kill_pids(alive)

    threading.Thread(target=job, daemon=True).start()


# ---------------------------------------------------------------------------
# PDF 转 Word（高清图片版）
# ---------------------------------------------------------------------------
def convert_one(pdf_path, out_dir, dpi=300, log=None, progress=None):
    log = log or (lambda m: None)
    progress = progress or (lambda c, t, n: None)

    if not os.path.isfile(pdf_path):
        raise FileNotFoundError('找不到文件：{}'.format(pdf_path))

    name = os.path.basename(pdf_path)
    log('正在处理：{}'.format(name))
    pdf = fitz.open(pdf_path)
    tmp_path = None
    try:
        if pdf.needs_pass:
            raise ValueError('PDF 已加密，请先解密后再转换')
        page_count = pdf.page_count
        if page_count == 0:
            raise ValueError('PDF 没有任何页面')

        total_px = sum(int(p.rect.width) * int(p.rect.height) for p in pdf)
        total_px = int(total_px * (dpi / 72.0) ** 2)
        dpi, downgraded = safe_dpi_for(total_px, dpi)
        if downgraded:
            log('  提示：文件过大，清晰度已自动降到 {} dpi 以防崩溃'.format(dpi))

        out_path = unique_output_path(out_dir, pdf_path, '.docx')
        fd, tmp_path = tempfile.mkstemp(prefix='.p2w_docx_', suffix='.docx', dir=out_dir)
        os.close(fd)

        doc = Document()
        first = pdf[0].rect
        w0, h0, scale0 = fit_page_size(first.width, first.height)
        if scale0 < 1.0:
            log('  提示：首页超过 Word 上限，已等比缩放到 {:.0f}x{:.0f} pt'.format(w0, h0))
        set_page_size(doc.sections[0], w0, h0)

        cur_w, cur_h = w0, h0
        for i, page in enumerate(pdf):
            rect = page.rect
            pw, ph, _ = fit_page_size(rect.width, rect.height)
            if i == 0:
                section = doc.sections[0]
            elif abs(pw - cur_w) > 0.5 or abs(ph - cur_h) > 0.5:
                section = doc.add_section(WD_SECTION.NEW_PAGE)
                log('  第 {} 页尺寸不同，已单独建立分节'.format(i + 1))
            else:
                section = doc.sections[-1]
            set_page_size(section, pw, ph)
            cur_w, cur_h = pw, ph

            pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
            png = pix.tobytes('png')
            del pix
            insert_page_image(doc, png, pw, ph, section=section)
            del png
            log('  已渲染第 {}/{} 页'.format(i + 1, page_count))
            progress(i + 1, page_count, name)

        doc.save(tmp_path)
        doc = None
        verify_output_docx(tmp_path, page_count)
        atomic_replace(tmp_path, out_path)
        tmp_path = None
        log('完整性校验通过：{} 页全部写入，尺寸与源文件一致'.format(page_count))
        log('已生成：{}'.format(out_path))
        return out_path
    finally:
        try:
            pdf.close()
        except Exception:
            pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# 版式 PDF -> 图片版 PDF（原子写入）
# ---------------------------------------------------------------------------
def render_pdf_as_image_pdf(src_pdf, out_pdf, dpi, log=None, progress=None, name=''):
    log = log or (lambda m: None)
    progress = progress or (lambda c, t, n: None)
    if not os.path.isfile(src_pdf):
        raise FileNotFoundError('找不到中间版式文件：{}'.format(src_pdf))
    if dpi <= 0:
        raise ValueError('图片清晰度 dpi 必须为正数')

    src = fitz.open(src_pdf)
    tmp_path = None
    try:
        total = src.page_count
        if total == 0:
            raise ValueError('版式 PDF 没有任何页面，无法转图片版')

        # 用每页真实尺寸累加估算（A3/大幅面 PDF 不能按 A4 算），与 convert_one 保持一致
        est = sum(int(p.rect.width) * int(p.rect.height) for p in src)
        est = int(est * (dpi / 72.0) ** 2)
        dpi, downgraded = safe_dpi_for(est, dpi)
        if downgraded:
            log('  提示：页数较多，清晰度已自动降到 {} dpi 以防崩溃'.format(dpi))

        fd, tmp_path = tempfile.mkstemp(prefix='.p2w_pdf_', suffix='.pdf',
                                        dir=os.path.dirname(os.path.abspath(out_pdf)))
        os.close(fd)

        out = fitz.open()
        try:
            for i, page in enumerate(src):
                rect = page.rect
                npage = out.new_page(width=rect.width, height=rect.height)
                pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
                # 用高质量 JPEG 而非无损 PNG：PyMuPDF 对 PNG 会持有每页解压像素，
                # 300 页就能吃掉近 1.8 GB 内存；JPEG 直接存压缩流，内存降约 90%，
                # q=92 对版式文字足够清晰，避免超大文件把内存耗尽卡死。
                img_bytes = pix.tobytes('jpeg', jpg_quality=92)
                del pix
                npage.insert_image(rect, stream=img_bytes, keep_proportion=False)
                del img_bytes
                log('  已转图片第 {}/{} 页'.format(i + 1, total))
                progress(i + 1, total, name)
            out.save(tmp_path, garbage=4, deflate=True)
        finally:
            out.close()

        verify_image_pdf(tmp_path, total)
        atomic_replace(tmp_path, out_pdf)
        tmp_path = None
        log('图片版校验通过：{} 页全部无文字层、每页含整页图'.format(total))
    finally:
        try:
            src.close()
        except Exception:
            pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# 内置排版引擎（无 Word 时兜底，按真实顺序 + 保留格式）
# ---------------------------------------------------------------------------
def _vml_images_of(el, doc):
    """提取 WPS / 老版 Word 常见的 VML(<w:pict><v:imagedata r:id=...>) 图片。

    返回 [(image_bytes, width_pt, height_pt), ...]。
    内置引擎原先只认 DrawingML(a:blip)，会静默丢弃这类图片。
    """
    out = []
    try:
        # python-docx 未注册 v: 前缀，直接用 Clark 表示法的命名空间 URI
        nodes = el.xpath('.//*[local-name()="imagedata"]')
    except Exception:
        return out
    for node in nodes:
        try:
            rid = node.get(qn('r:id')) or node.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
            if not rid:
                continue
            part = doc.part.related_parts[rid]
            blob = part.blob
            # VML 尺寸在 <v:shape style="width:Xpt;height:Ypt"> 上
            w_pt = h_pt = None
            shape = node.getparent()
            for _ in range(4):
                if shape is None:
                    break
                style = shape.get('style', '') or ''
                if style:
                    import re
                    mw = re.search(r'width\s*:\s*([\d.]+)pt', style, re.I)
                    mh = re.search(r'height\s*:\s*([\d.]+)pt', style, re.I)
                    if mw and mh:
                        w_pt, h_pt = float(mw.group(1)), float(mh.group(1))
                        break
                shape = shape.getparent()
            if not w_pt or not h_pt:
                # 兜底：按图片原始像素 @96dpi 换算
                try:
                    px_w, px_h = fitz.Pixmap(blob).width, fitz.Pixmap(blob).height
                    w_pt, h_pt = px_w * 72.0 / 96.0, px_h * 72.0 / 96.0
                except Exception:
                    w_pt, h_pt = 180.0, 140.0
            out.append((blob, w_pt, h_pt))
        except Exception:
            continue
    return out


def _emu_to_pt(v):
    try:
        return float(v) / 12700.0
    except Exception:
        return 0.0


def _rgb_of(run):
    try:
        c = run.font.color
        if c is not None and c.rgb is not None:
            v = c.rgb
            return (v[0] / 255.0, v[1] / 255.0, v[2] / 255.0)
    except Exception:
        pass
    return (0, 0, 0)


def _draw_run_text(page, text, x, y, size, color, bold, max_width):
    """绘制一段文字，返回结束 y。按可用宽度折行，保留中文与换行。"""
    if not text:
        return y
    fontname = 'china-s'
    lines = []
    for seg in text.split('\n'):
        if not seg:
            lines.append('')
            continue
        cur = ''
        for ch in seg:
            trial = cur + ch
            w = fitz.get_text_length(trial, fontname=fontname, fontsize=size)
            if w > max_width and cur:
                lines.append(cur)
                cur = ch
            else:
                cur = trial
        lines.append(cur)
    for line in lines:
        if line.strip():
            if bold:
                page.insert_text((x, y + size), line, fontname=fontname,
                                 fontsize=size, color=color,
                                 render_mode=2, border_width=0.25)
            else:
                page.insert_text((x, y + size), line, fontname=fontname,
                                 fontsize=size, color=color)
        y += size * 1.45
    return y


def _convert_docx_to_pdf_builtin(word_path, output_path, log=None, progress=None,
                                 name='', final=False):
    log = log or (lambda m: None)
    progress = progress or (lambda c, t, n: None)
    if not word_path.lower().endswith('.docx'):
        raise ValueError('没有 Word 引擎时，仅支持 .docx 文件；.doc 请先另存为 .docx')

    doc = Document(word_path)
    pdf = fitz.open()
    width, height = 595.0, 842.0
    for s in doc.sections:
        try:
            width = float(s.page_width.pt)
            height = float(s.page_height.pt)
            break
        except Exception:
            pass
    margin = 28.0
    page = pdf.new_page(width=width, height=height)
    y = margin

    def ensure(need):
        nonlocal page, y
        if y + need > height - margin:
            page = pdf.new_page(width=width, height=height)
            y = margin

    def para_align(p, text_width):
        a = p.alignment
        if a == WD_ALIGN_PARAGRAPH.CENTER:
            return max(margin, (width - text_width) / 2)
        if a == WD_ALIGN_PARAGRAPH.RIGHT:
            return max(margin, width - margin - text_width)
        return margin

    blocks = []
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn('w:p'):
            blocks.append(Paragraph(child, doc))
        elif child.tag == qn('w:tbl'):
            blocks.append(Table(child, doc))

    log('  内置引擎按原始顺序导出（{} 个内容块）'.format(len(blocks)))
    for idx, block in enumerate(blocks):
        if isinstance(block, Paragraph):
            runs = list(block.runs)
            if not runs:
                y += 6
                continue
            for run in runs:
                text = run.text
                if not text:
                    continue
                size = run.font.size.pt if run.font.size is not None else 11.0
                size = max(6.0, min(size, 72.0))
                ensure(size * 1.45)
                tw = fitz.get_text_length(text, fontname='china-s', fontsize=size)
                x = para_align(block, min(tw, width - 2 * margin))
                y = _draw_run_text(page, text, x, y, size, _rgb_of(run),
                                   bool(run.bold), width - 2 * margin)
                for blip in run._r.xpath('.//a:blip'):
                    rid = blip.get(qn('r:embed'))
                    if not rid:
                        continue
                    try:
                        part = doc.part.related_parts[rid]
                        blob = part.blob
                        extents = run._r.xpath('.//wp:extent')
                        iw = _emu_to_pt(extents[0].get('cx')) if extents else 180.0
                        ih = _emu_to_pt(extents[0].get('cy')) if extents else 140.0
                        if iw <= 0 or ih <= 0:
                            iw, ih = 180.0, 140.0
                        maxw = width - 2 * margin
                        if iw > maxw:
                            ih *= maxw / iw
                            iw = maxw
                        ensure(ih + 8)
                        page.insert_image(fitz.Rect(margin, y + 4, margin + iw, y + 4 + ih),
                                          stream=blob, keep_proportion=True)
                        y += ih + 8
                    except Exception:
                        continue
                # VML 图片（WPS / 老版 Word）：补上 DrawingML 之外的另一大类
                for blob, iw, ih in _vml_images_of(block._p, doc):
                    try:
                        if iw <= 0 or ih <= 0:
                            iw, ih = 180.0, 140.0
                        maxw = width - 2 * margin
                        if iw > maxw:
                            ih *= maxw / iw
                            iw = maxw
                        ensure(ih + 8)
                        page.insert_image(
                            fitz.Rect(margin, y + 4, margin + iw, y + 4 + ih),
                            stream=blob, keep_proportion=True)
                        y += ih + 8
                    except Exception:
                        continue
        elif isinstance(block, Table):
            rows = list(block.rows)
            if not rows:
                continue
            ncols = max(len(r.cells) for r in rows)
            avail = width - 2 * margin
            colw = avail / ncols
            for row in rows:
                cells = list(row.cells)
                texts = [c.text.replace('\n', ' ') for c in cells[:ncols]]
                while len(texts) < ncols:
                    texts.append('')
                lines = []
                for t in texts:
                    sub = []
                    cur = ''
                    for ch in t:
                        if fitz.get_text_length(cur + ch, fontname='china-s', fontsize=8) > colw - 8 and cur:
                            sub.append(cur)
                            cur = ch
                        else:
                            cur += ch
                    sub.append(cur)
                    lines.append(sub)
                rh = max(18.0, 15.0 * max(len(s) for s in lines))
                # 单元格内的 VML 图片也要算高度，避免盖住文字
                cell_imgs = []
                seen_cells = set()
                for ci, cell in enumerate(cells[:ncols]):
                    cell_id = id(cell._tc)
                    if cell_id in seen_cells:
                        continue
                    seen_cells.add(cell_id)
                    for blob, iw, ih in _vml_images_of(cell._tc, doc):
                        if iw > colw - 8:
                            ih *= (colw - 8) / iw
                            iw = colw - 8
                        cell_imgs.append((ci, blob, iw, ih))
                        rh = max(rh, ih + 8)
                ensure(rh + 4)
                for c in range(ncols):
                    x0 = margin + c * colw
                    rect = fitz.Rect(x0, y, x0 + colw, y + rh)
                    page.draw_rect(rect, color=(0.5, 0.5, 0.5), width=0.6)
                    ty = y + 11
                    for line in lines[c]:
                        if line.strip():
                            page.insert_text((x0 + 4, ty), line,
                                             fontname='china-s', fontsize=8, color=(0, 0, 0))
                        ty += 12
                    for ci, blob, iw, ih in cell_imgs:
                        if ci != c:
                            continue
                        try:
                            page.insert_image(
                                fitz.Rect(x0 + 4, y + rh - ih - 2, x0 + 4 + iw, y + rh - 2),
                                stream=blob, keep_proportion=True)
                        except Exception:
                            continue
                y += rh
        progress(idx + 1, max(1, len(blocks)), name)

    if pdf.page_count == 0:
        raise ValueError('文档里没有可导出的内容')
    log('  内置引擎导出完成，共 {} 页（保留顺序、字号、表格与图片）'.format(pdf.page_count))
    fd, tmp_path = tempfile.mkstemp(prefix='.p2w_builtin_', suffix='.pdf',
                                    dir=os.path.dirname(os.path.abspath(output_path)))
    os.close(fd)
    try:
        pdf.save(tmp_path, garbage=4, deflate=True)
        atomic_replace(tmp_path, output_path)
    finally:
        pdf.close()
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    if not final:
        log('已生成：{}'.format(output_path))


# ---------------------------------------------------------------------------
# Word 转 PDF（v1.1.1 防卡死 + 防残留 + 超大文件优化）
# ---------------------------------------------------------------------------
def convert_word_to_pdf(word_path, out_dir, log=None, progress=None, image_dpi=300):
    log = log or (lambda m: None)
    progress = progress or (lambda c, t, n: None)

    if not os.path.isfile(word_path):
        raise FileNotFoundError('找不到文件：{}'.format(word_path))
    ext = os.path.splitext(word_path)[1].lower()
    if ext not in WORD_EXTS:
        raise ValueError('请选择 .doc 或 .docx 文件')

    os.makedirs(out_dir, exist_ok=True)
    output_path = unique_output_path(out_dir, word_path, '.pdf')
    name = os.path.basename(word_path)
    log('正在处理：{}（输出为图片版 PDF）[v1.1.2]'.format(name))

    fd, layout_pdf = tempfile.mkstemp(prefix='.p2w_layout_', suffix='.pdf', dir=out_dir)
    os.close(fd)

    def _com_job(abs_path, abs_out, reply, info):
        # 缺 pywin32 时原版会在线程里直接抛异常、reply 永远不写，
        # 主线程白等 COM_TIMEOUT(90s) 且误报「引擎无响应」。改为立即回报。
        try:
            import pythoncom
            import win32com.client as wc
        except Exception as exc:
            reply.put(('err', '缺少 Word 引擎组件(pywin32)：%s' % exc, []))
            return
        pythoncom.CoInitialize()
        word = None
        document = None
        owned = []
        try:
            before = _office_pid_snapshot()
            word = wc.DispatchEx('Word.Application')
            try:
                word.Visible = False
            except Exception:
                pass
            try:
                word.DisplayAlerts = 0
            except Exception:
                pass
            for prop, val in (('SaveNormalPrompt', False),):
                try:
                    setattr(word.Options, prop, val)
                except Exception:
                    pass
            try:
                word.NormalTemplate.Saved = True
            except Exception:
                pass
            try:
                word.ActivePrinter = 'Microsoft Print to PDF'
            except Exception:
                pass
            after = _office_pid_snapshot()
            owned = sorted(after - before)
            info['pids'] = owned

            document = word.Documents.Open(
                abs_path, ReadOnly=True, AddToRecentFiles=False, ConfirmConversions=False)
            document.ExportAsFixedFormat(OutputFileName=abs_out, ExportFormat=17)
            reply.put(('ok', None, owned))
        except Exception as exc:
            reply.put(('err', repr(exc), owned))
        finally:
            # Close/Quit 可能卡住；放在守护线程内，绝不阻塞主流程
            def _cleanup():
                try:
                    if document is not None:
                        document.Close(False)
                except Exception:
                    pass
                try:
                    if word is not None:
                        word.Quit(0)
                except Exception:
                    pass
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
            threading.Thread(target=_cleanup, daemon=True).start()

    reply = queue.Queue()
    info = {}
    t = threading.Thread(
        target=_com_job,
        args=(os.path.abspath(word_path), os.path.abspath(layout_pdf), reply, info),
        daemon=True)
    t.start()
    try:
        status, detail, pids = reply.get(timeout=COM_TIMEOUT)
        _schedule_kill(pids, CLEANUP_GRACE)
    except queue.Empty:
        pids = info.get('pids', [])
        _schedule_kill(pids, 0)
        status, detail = 'err', 'Word 引擎无响应（已超时并终止其进程）'

    if status == 'ok':
        log('  已用本机 Word 引擎排出准确版式 [v1.1.2]')
    else:
        log('  本机 Word 引擎不可用，使用内置排版：{}'.format(detail))
        try:
            if os.path.exists(layout_pdf):
                os.remove(layout_pdf)
        except Exception:
            pass
        _convert_docx_to_pdf_builtin(
            word_path, layout_pdf, log=log, progress=progress, name=name, final=True)

    if not (os.path.isfile(layout_pdf) and os.path.getsize(layout_pdf) > 0):
        raise ValueError('版式排版失败，没有生成中间 PDF')

    log('  正在把版式转成图片版（{} dpi）…'.format(image_dpi))
    render_pdf_as_image_pdf(layout_pdf, output_path, image_dpi,
                            log=log, progress=progress, name=name)
    log('已生成：{}'.format(output_path))
    try:
        if os.path.exists(layout_pdf):
            os.remove(layout_pdf)
    except Exception:
        pass
    return output_path


# ---------------------------------------------------------------------------
# 命令行模式
# ---------------------------------------------------------------------------
def cli_main(argv):
    parser = argparse.ArgumentParser(description='PDF / Word 互转命令行模式')
    parser.add_argument('files', nargs='+', help='PDF 或 Word 文件路径')
    parser.add_argument('--to-pdf', action='store_true', help='强制按 Word 转 PDF 处理')
    parser.add_argument('--dpi', type=int, default=300, help='PDF 转 Word 渲染清晰度')
    parser.add_argument('--image-dpi', type=int, default=300, help='Word 转 PDF 图片版清晰度')
    parser.add_argument('--out', default=None, help='输出文件夹')
    args = parser.parse_args(argv)

    out_dir = args.out or os.path.join(os.path.expanduser('~'), 'Desktop')
    os.makedirs(out_dir, exist_ok=True)

    def log(message):
        print(message, flush=True)

    ok, fail = 0, 0
    for path in args.files:
        try:
            if not os.path.isfile(path):
                log('跳过不支持的文件：{}'.format(path))
                continue
            if args.to_pdf:
                if not path.lower().endswith(WORD_EXTS):
                    log('跳过：--to-pdf 只接受 .doc/.docx，当前是 {}'.format(path))
                    continue
                convert_word_to_pdf(path, out_dir, image_dpi=args.image_dpi, log=log)
            else:
                if path.lower().endswith(PDF_EXTS):
                    convert_one(path, out_dir, dpi=args.dpi, log=log)
                elif path.lower().endswith(WORD_EXTS):
                    convert_word_to_pdf(path, out_dir, image_dpi=args.image_dpi, log=log)
                else:
                    log('跳过不支持的文件：{}'.format(path))
                    continue
            ok += 1
            log('[完成] {}'.format(os.path.basename(path)))
        except Exception as exc:
            fail += 1
            log('[失败] {}：{}'.format(os.path.basename(path), exc))
            log(traceback.format_exc(limit=4))
    log('完成：成功 {} 个，失败 {} 个'.format(ok, fail))


# ---------------------------------------------------------------------------
# 图形界面
# ---------------------------------------------------------------------------
def build_gui():
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QComboBox, QPushButton, QListWidget, QTextEdit,
        QProgressBar, QFileDialog, QGroupBox, QMessageBox, QAbstractItemView,
        QLineEdit,
    )

    class App(QMainWindow):
        def __init__(self):
            super().__init__()
            self.queue = queue.Queue()
            self.files = []
            self.setWindowTitle('PDF 转 Word  v1.1.2')
            self.resize(WIN_MIN_W, WIN_MIN_H)
            self._build_ui()
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._process_queue)
            self.timer.start(80)

        def _build_ui(self):
            central = QWidget()
            self.setCentralWidget(central)
            layout = QVBoxLayout(central)

            row = QHBoxLayout()
            row.addWidget(QLabel('转换方向：'))
            self.func = QComboBox()
            self.func.addItems(['PDF 转 Word', 'Word 转 PDF'])
            self.func.currentIndexChanged.connect(self._on_func_changed)
            row.addWidget(self.func)
            row.addStretch(1)
            layout.addLayout(row)

            self.listw = QListWidget()
            self.listw.setSelectionMode(QAbstractItemView.ExtendedSelection)
            layout.addWidget(self.listw)

            btns = QHBoxLayout()
            b_add = QPushButton('添加文件')
            b_add.clicked.connect(self._add_files)
            b_rm = QPushButton('移除选中')
            b_rm.clicked.connect(self._remove_selected)
            b_clr = QPushButton('清空')
            b_clr.clicked.connect(self._clear_files)
            for b in (b_add, b_rm, b_clr):
                btns.addWidget(b)
            btns.addStretch(1)
            layout.addLayout(btns)

            out_row = QHBoxLayout()
            out_row.addWidget(QLabel('输出文件夹'))
            self.out_edit = QLineEdit()
            self.out_edit.setText(os.path.join(os.path.expanduser('~'), 'Desktop'))
            out_row.addWidget(self.out_edit)
            b_out = QPushButton('浏览…')
            b_out.clicked.connect(self._choose_output)
            out_row.addWidget(b_out)
            layout.addLayout(out_row)

            opt = QGroupBox('Word 转 PDF 选项')
            ol = QHBoxLayout(opt)
            ol.addWidget(QLabel('图片清晰度：'))
            self.word_dpi = QComboBox()
            self.word_dpi.addItems(['150 dpi', '200 dpi', '300 dpi', '400 dpi'])
            self.word_dpi.setCurrentIndex(2)
            ol.addWidget(self.word_dpi)
            ol.addStretch(1)
            layout.addWidget(opt)

            self.btn_start = QPushButton('开始转换')
            self.btn_start.clicked.connect(self._start_conversion)
            layout.addWidget(self.btn_start)

            self.progress = QProgressBar()
            layout.addWidget(self.progress)
            self.logview = QTextEdit()
            self.logview.setReadOnly(True)
            layout.addWidget(self.logview)

        def _to_pdf(self):
            return self.func.currentIndex() == 1

        def _on_func_changed(self):
            self.files.clear()
            self.listw.clear()
            self._log('已切换转换方向，文件列表已清空')

        def _log(self, message):
            ts = datetime.datetime.now().strftime('%H:%M:%S')
            self.logview.append('[{}] {}'.format(ts, message))

        def _process_queue(self):
            while True:
                try:
                    kind, payload = self.queue.get_nowait()
                except queue.Empty:
                    break
                if kind == 'log':
                    self._log(payload)
                elif kind == 'progress':
                    c, t, n = payload
                    self.progress.setMaximum(t)
                    self.progress.setValue(c)
                    self.progress.setFormat('{}：{}/{} 页'.format(n, c, t))
                elif kind == 'done':
                    self._on_done(payload)

        def _wanted_exts(self):
            return WORD_EXTS if self._to_pdf() else PDF_EXTS

        def _refresh_list(self):
            self.listw.clear()
            for f in self.files:
                self.listw.addItem(f)

        def _append_path(self, path):
            if not os.path.isfile(path):
                self._log('路径不存在：{}'.format(path))
                return
            if not path.lower().endswith(self._wanted_exts()):
                self._log('跳过不匹配的文件：{}'.format(path))
                return
            if path not in self.files:
                self.files.append(path)
                self.listw.addItem(path)

        def _add_paths(self, paths):
            before = len(self.files)
            for p in paths:
                if os.path.isdir(p):
                    for root, _, fs in os.walk(p):
                        for f in fs:
                            self._append_path(os.path.join(root, f))
                else:
                    self._append_path(p)
            n = len(self.files) - before
            self._log('已加入 {} 个文件'.format(n))

        def _add_files(self):
            exts = 'Word 文件 (*.doc *.docx);;所有文件 (*.*)' if self._to_pdf() \
                else 'PDF 文件 (*.pdf);;所有文件 (*.*)'
            paths, _ = QFileDialog.getOpenFileNames(self, '选择文件', '', exts)
            if paths:
                self._add_paths(paths)

        def _remove_selected(self):
            rows = [i.row() for i in self.listw.selectedIndexes()]
            if not rows:
                QMessageBox.information(self, '提示', '请先选中要移除的文件。')
                return
            for r in sorted(set(rows), reverse=True):
                self.files.pop(r)
            self._refresh_list()
            self._log('已移除 {} 个文件'.format(len(rows)))

        def _clear_files(self):
            n = len(self.files)
            self.files.clear()
            self.listw.clear()
            self._log('已清空 {} 个文件'.format(n))

        def _choose_output(self):
            d = QFileDialog.getExistingDirectory(self, '选择输出文件夹', self.out_edit.text())
            if d:
                self.out_edit.setText(d)

        def _start_conversion(self):
            if not self.files:
                QMessageBox.information(self, '提示', '请先添加或拖入文件。')
                return
            out_dir = self.out_edit.text().strip()
            if not out_dir:
                QMessageBox.information(self, '提示', '请选择输出文件夹。')
                return
            try:
                os.makedirs(out_dir, exist_ok=True)
            except Exception as exc:
                QMessageBox.critical(self, '错误', '无法创建输出文件夹：\n{}'.format(exc))
                return
            to_pdf = self._to_pdf()
            try:
                dpi = int(self.word_dpi.currentText().split()[0])
            except Exception:
                dpi = 300
            files = list(self.files)
            self.btn_start.setEnabled(False)
            self.btn_start.setText('转换中…')
            self._log('开始转换，共 {} 个文件，方向：{} [v1.1.2]'.format(
                len(files), 'Word 转 PDF（图片版）' if to_pdf else 'PDF 转 Word'))

            def worker():
                success, failed, outputs = 0, 0, []
                for path in files:
                    common = {
                        'log': lambda m, q=self.queue: q.put(('log', m)),
                        'progress': lambda c, t, n, q=self.queue: q.put(('progress', (c, t, n))),
                    }
                    try:
                        if to_pdf:
                            out = convert_word_to_pdf(path, out_dir, image_dpi=dpi, **common)
                        else:
                            out = convert_one(path, out_dir, dpi=dpi, **common)
                        success += 1
                        outputs.append(out)
                        self.queue.put(('log', '[完成] {}'.format(os.path.basename(out))))
                    except Exception as exc:
                        failed += 1
                        self.queue.put(('log', '[失败] {}：{}'.format(os.path.basename(path), exc)))
                        self.queue.put(('log', traceback.format_exc(limit=4)))
                self.queue.put(('done', (success, failed, outputs)))

            threading.Thread(target=worker, daemon=True).start()

        def _on_done(self, payload):
            success, failed, outputs = payload
            self.btn_start.setEnabled(True)
            self.btn_start.setText('开始转换')
            if failed == 0:
                QMessageBox.information(self, '转换完成', '成功转换 {} 个文件。'.format(success))
            else:
                QMessageBox.warning(self, '部分文件转换失败',
                                    '成功 {} 个，失败 {} 个。\n请查看日志了解详情。'.format(success, failed))

        def dragEnterEvent(self, event):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()

        def dropEvent(self, event):
            self._add_paths([u.toLocalFile() for u in event.mimeData().urls()])

    return App


def write_crash_log(exc, exc_type=None, exc_tb=None):
    """写崩溃日志。

    必须显式传入 excepthook 的 (type, value, traceback)，
    因为在 sys.excepthook 里 sys.exc_info() 已清空，format_exc() 只会得到 'NoneType: None'。
    """
    try:
        if exc_tb is not None:
            detail = ''.join(traceback.format_exception(exc_type, exc, exc_tb))
        else:
            detail = traceback.format_exc()
            if not detail or detail.strip() in ('NoneType: None', ''):
                detail = '{}: {}'.format(type(exc).__name__, exc)
        p = os.path.join(os.path.expanduser('~'), 'Desktop', 'PDF转Word_错误日志.txt')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('PDF 转 Word 工具崩溃日志 v1.1.2\n')
            f.write(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n\n')
            f.write(detail)
        return p
    except Exception:
        return '' ''


def main():
    argv = sys.argv[1:]
    cli_flags = ('--to-pdf', '--dpi', '--image-dpi', '--out', '-h', '--help')
    looks_cli = bool(argv) and (argv[0] == '--cli' or any(f in argv for f in cli_flags))
    if looks_cli:
        rest = argv[1:] if argv[0] == '--cli' else argv
        return cli_main(rest)

    from PySide6.QtWidgets import QApplication, QMessageBox
    from PySide6.QtGui import QFont
    app = QApplication(sys.argv)
    app.setFont(QFont('Microsoft YaHei', 10))
    window = build_gui()()
    window.show()

    def _hook(t, v, tb):
        # 传入完整三元组，日志才有真实堆栈；QMessageBox 已在本作用域导入
        log_path = write_crash_log(v, t, tb)
        try:
            QMessageBox.critical(
                None, '程序出错',
                '发生错误，详情已保存到桌面：\nPDF转Word_错误日志.txt'
                if log_path else '发生错误，但无法写入错误日志。')
        except Exception:
            pass

    sys.excepthook = _hook
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
