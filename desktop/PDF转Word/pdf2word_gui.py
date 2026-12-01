#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PDF / Word 互转图形界面工具。

功能：
- PDF 转 Word：高清图片版，版式 100% 还原，默认 300 dpi
- Word 转 PDF：先排出版式，再统一栅格化成【图片版 PDF】
  —— 每页一张整页图，无文字层，文字不可选中、不可编辑、不可搜索
- 支持拖入 / 添加多个文件，也可把文件直接拖到 EXE 图标上启动
- 默认输出到桌面
- 默认按屏幕可用区域居中开小窗，可自由拖大拖小，小屏笔记本也点得到「开始转换」
"""

import argparse
import io
import os
import queue
import re
import sys
import tempfile
import threading
import traceback
import zipfile
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph
from docx.table import Table


FONT = "Microsoft YaHei UI"  # 运行时会被 pick_font() 覆盖为系统实际存在的字体


def pick_font():
    """选一个本机确实存在的中文字体，避免精简版系统缺字体显示方框。"""
    preferred = [
        "Microsoft YaHei UI", "Microsoft YaHei", "微软雅黑",
        "SimHei", "黑体", "SimSun", "宋体",
        "Microsoft JhengHei UI", "PingFang SC", "WenQuanYi Micro Hei",
        "Arial Unicode MS", "Tahoma",
    ]
    try:
        from PySide6.QtGui import QFontDatabase
        # PySide6 6.x 里 families() 是静态方法，旧版/部分构建需要实例调用，
        # 两条路都试一遍，失败才回退，不再静默吞掉。
        try:
            families = set(QFontDatabase.families())
        except Exception:
            families = set(QFontDatabase().families())
        lower = {f.lower(): f for f in families}
        for name in preferred:
            if name.lower() in lower:
                return lower[name.lower()]
    except Exception:
        pass
    return "Sans Serif"


DROP_STYLE = """
QFrame {
    background: #f3f7ff;
    border: 2px dashed #4a86ff;
    border-radius: 14px;
}
QLabel { background: transparent; color: #4a86ff; }
"""
DROP_HOVER_STYLE = """
QFrame {
    background: #e7f0ff;
    border: 2px dashed #2f5ec7;
    border-radius: 14px;
}
QLabel { background: transparent; color: #2f5ec7; }
"""


# ---- 窗口默认尺寸 ------------------------------------------------------------
# 旧版写死 setGeometry(90, 30, 980, 1020) + setMinimumSize(900, 900)，
# 在 1366x768 / 1280x720 的笔记本上窗口比可用桌面还高，底部「开始转换」
# 被顶到屏幕外点不到，又因为最小尺寸 900 而缩不回来。
# 现在按「屏幕可用区域（已扣掉任务栏）」的 86% 居中，并设很小的下限，
# 用户想拉大就拉大，想缩到小屏里也缩得动。
WIN_MIN_W = 520
WIN_MIN_H = 440
WIN_MAX_W = 900
WIN_MAX_H = 720
WIN_RATIO = 0.86
WIN_EDGE_GAP = 20


def default_window_rect(avail_x, avail_y, avail_w, avail_h):
    """按屏幕可用区域算一个居中的默认小窗，返回 (x, y, w, h)。

    纯函数、不依赖 Qt，方便在无 GUI 环境里用各种分辨率验证。
    保证结果永远落在可用区域内，且不小于 WIN_MIN_W x WIN_MIN_H。
    """
    avail_w = max(1, int(avail_w))
    avail_h = max(1, int(avail_h))
    max_w = max(WIN_MIN_W, avail_w - WIN_EDGE_GAP)
    max_h = max(WIN_MIN_H, avail_h - WIN_EDGE_GAP)
    w = min(WIN_MAX_W, max_w, max(WIN_MIN_W, int(avail_w * WIN_RATIO)))
    h = min(WIN_MAX_H, max_h, max(WIN_MIN_H, int(avail_h * WIN_RATIO)))
    w = min(w, max_w)
    h = min(h, max_h)
    x = int(avail_x) + (avail_w - w) // 2
    y = int(avail_y) + (avail_h - h) // 2
    return x, y, w, h

PDF_EXTS = (".pdf",)
WORD_EXTS = (".doc", ".docx")


def hide_console():
    """控制台模式打包时，启动后立即隐藏黑色控制台窗口。"""
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def desktop_path():
    home = os.path.expanduser("~")
    for candidate in (
        os.path.join(home, "Desktop"),
        os.path.join(home, "OneDrive", "Desktop"),
    ):
        if os.path.isdir(candidate):
            return candidate
    return home


def unique_output_path(out_dir, src_path, ext=".docx"):
    stem = os.path.splitext(os.path.basename(src_path))[0]
    base = os.path.join(out_dir, stem + ext)
    if not os.path.exists(base):
        return base
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = os.path.join(out_dir, "{}_{}{}".format(stem, stamp, ext))
    index = 1
    while os.path.exists(candidate):
        candidate = os.path.join(out_dir, "{}_{}_{}{}".format(stem, stamp, index, ext))
        index += 1
    return candidate


# Word 单页尺寸上限约 22 英寸(1584pt)，超过会被部分版本裁切或拒绝。
MAX_PAGE_PT = 22.0 * 72.0


def fit_page_size(width_pt, height_pt):
    """把页面等比缩放到 Word 允许范围内，返回 (宽, 高, 缩放比例)。"""
    scale = 1.0
    if width_pt > MAX_PAGE_PT or height_pt > MAX_PAGE_PT:
        scale = min(MAX_PAGE_PT / width_pt, MAX_PAGE_PT / height_pt)
    return width_pt * scale, height_pt * scale, scale


def set_page_size(section, width_pt, height_pt, margin_pt=0):
    section.page_width = Pt(width_pt)
    section.page_height = Pt(height_pt)
    section.top_margin = Pt(margin_pt)
    section.bottom_margin = Pt(margin_pt)
    section.left_margin = Pt(margin_pt)
    section.right_margin = Pt(margin_pt)
    section.header_distance = Pt(0)
    section.footer_distance = Pt(0)


def add_image_page(doc, page, dpi, scale=1.0):
    """把一页 PDF 作为“衬于文字下方、相对页面绝对定位(0,0)”的锚定图片插入。

    关键：用 anchor 而不是 inline。inline 图片受段落行高和分页影响，
    当图片接近 22 英寸页面高度时会被 Word/WPS 跨页截断（页面只剩一半）；
    anchor 图片固定在页面坐标，无论段落如何排版都不会被切开。
    """
    rect = page.rect
    # 按“缩放后的目标页面尺寸”渲染，而不是按原始 PDF 尺寸：
    # 超大页面会先被 fit_page_size 缩到 22 英寸内，若仍按原始尺寸渲染会生成
    # 几亿像素的图导致内存爆炸。缩放后渲染既省内存，又和 Word 页面尺寸精确匹配。
    matrix = fitz.Matrix(dpi / 72.0 * scale, dpi / 72.0 * scale)
    pix = page.get_pixmap(matrix=matrix, alpha=False, colorspace=fitz.csRGB)
    image_stream = io.BytesIO(pix.tobytes("png"))

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)

    run = paragraph.add_run()
    inline_shape = run.add_picture(
        image_stream, width=Pt(rect.width * scale), height=Pt(rect.height * scale)
    )
    inline = inline_shape._inline

    anchor = OxmlElement("wp:anchor")
    for attr, val in (
        ("distT", "0"), ("distB", "0"), ("distL", "0"), ("distR", "0"),
        ("simplePos", "0"), ("relativeHeight", "0"), ("behindDoc", "1"),
        ("locked", "0"), ("layoutInCell", "1"), ("allowOverlap", "1"),
    ):
        anchor.set(attr, val)

    simple_pos = OxmlElement("wp:simplePos")
    simple_pos.set("x", "0")
    simple_pos.set("y", "0")
    anchor.append(simple_pos)

    for tag, axis in (("wp:positionH", "wp:posOffset"), ("wp:positionV", "wp:posOffset")):
        pos = OxmlElement(tag)
        pos.set("relativeFrom", "page")
        offset = OxmlElement(axis)
        offset.text = "0"
        pos.append(offset)
        anchor.append(pos)

    for tag in ("wp:extent", "wp:effectExtent", "wp:docPr",
                "wp:cNvGraphicFramePr", "a:graphic"):
        element = inline.find(qn(tag))
        if element is not None:
            anchor.append(element)

    wrap_none = OxmlElement("wp:wrapNone")
    doc_pr = anchor.find(qn("wp:docPr"))
    if doc_pr is not None:
        doc_pr.addprevious(wrap_none)
    else:
        anchor.append(wrap_none)

    drawing = inline.getparent()
    drawing.replace(inline, anchor)

    return paragraph


def convert_one(pdf_path, out_dir, dpi=300, log=None, progress=None):
    """PDF 转 Word（高清图片版）。"""
    log = log or (lambda message: None)
    progress = progress or (lambda current, total, name: None)
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError("找不到文件：{}".format(pdf_path))
    os.makedirs(out_dir, exist_ok=True)

    doc = Document()
    name = os.path.basename(pdf_path)
    log("正在处理：{}".format(name))

    with fitz.open(pdf_path) as pdf:
        if getattr(pdf, "needs_pass", False) and not pdf.authenticate(""):
            raise ValueError("PDF 已加密，请先解密后再转换")
        page_count = pdf.page_count
        if page_count == 0:
            raise ValueError("PDF 没有任何页面")

        first_rect = pdf[0].rect
        first_w, first_h, first_scale = fit_page_size(first_rect.width, first_rect.height)
        section = doc.sections[0]
        set_page_size(section, first_w, first_h, 0)

        if first_scale < 1.0:
            log("  提示：页面超过 Word 上限，已等比缩放到 {:.0f}x{:.0f} pt".format(first_w, first_h))

        # 高 dpi + 多页会占用大量内存，提前提示。按每一页的真实尺寸累加，
        # 不再只用第一页估算整份 PDF（混合页面尺寸时原估算会低估）。
        est_pixels = 0.0
        for index in range(page_count):
            rect = pdf[index].rect
            w_pt, h_pt, _ = fit_page_size(rect.width, rect.height)
            est_pixels += (w_pt / 72.0 * dpi) * (h_pt / 72.0 * dpi)
        if est_pixels > 600_000_000:
            log("  提示：{} 页 × {} dpi 较高，可能占用较多内存，请耐心等待".format(page_count, dpi))

        for index in range(page_count):
            page = pdf[index]
            rect = page.rect
            page_w, page_h, page_scale = fit_page_size(rect.width, rect.height)
            # 每一页都用独立分节(NEW_PAGE)：即使两页尺寸相同也强制换页，
            # 否则锚定图片会全部叠在第一页上（曾导致“页面只剩一半”的假象）。
            if index > 0:
                section = doc.add_section(WD_SECTION.NEW_PAGE)
            set_page_size(section, page_w, page_h, 0)
            add_image_page(doc, page, dpi, scale=page_scale)
            log("  已渲染第 {}/{} 页".format(index + 1, page_count))
            progress(index + 1, page_count, name)

    output_path = unique_output_path(out_dir, pdf_path, ext=".docx")
    doc.save(output_path)

    # 完整性校验：图片数必须等于 PDF 页数，否则不交付损坏文件。
    verify_output_docx(output_path, expected_pages=page_count)
    log("完整性校验通过：{} 页全部写入，无缺页/无裁切".format(page_count))
    log("已生成：{}".format(output_path))
    return output_path


def verify_output_docx(docx_path, expected_pages):
    """校验生成的 Word：锚定页图数量 == 源 PDF 页数。失败则抛异常并删除坏文件。"""
    try:
        document = Document(docx_path)
        with zipfile.ZipFile(docx_path) as archive:
            raw_xml = archive.read("word/document.xml")
            # 用命名空间解析元素，不再用 xml.count("<wp:anchor") 字符串匹配：
            # 前缀写成 wp / ns0 或属性顺序变化时，字符串匹配都会漏数。
            from lxml import etree
            root = etree.fromstring(raw_xml)
            wp_ns = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
            anchors = len(root.findall(".//{%s}anchor" % wp_ns))
            # 只算真实文件条目，排除 zip 里的目录项。
            media = len([
                info for info in archive.infolist()
                if not info.is_dir() and info.filename.startswith("word/media/")
            ])
    except Exception as exc:
        raise ValueError("校验失败，无法读取生成的文件：{}".format(exc))

    # 分节数必须 >= 页数：每个 section(NEW_PAGE) 保证一页图独占一页，
    # 若分节数不足，锚定图片会叠在同一页上（页面看似“被切一半”）。
    sections = len(document.sections)
    if anchors != expected_pages or media != expected_pages or sections < expected_pages:
        try:
            os.remove(docx_path)
        except Exception:
            pass
        raise ValueError(
            "校验失败：源 PDF {} 页，但 Word 中只有 {} 个页面图、{} 张图片、{} 个分节；"
            "已删除该损坏文件，请重试或降低清晰度".format(
                expected_pages, anchors, media, sections
            )
        )


def _image_order_key(name):
    match = re.search(r"(\d+)", os.path.basename(name))
    return int(match.group(1)) if match else 0



# ---- Word 转 PDF：统一栅格化成图片版 -----------------------------------------
# 设计：不管用哪种引擎（本机 Word COM / 内置排版），都先得到「版式 PDF」中间产物，
# 再逐页栅格化成图片写进最终 PDF。这样交付物永远是图片格式，文字不可选中/编辑。
# 优化：中间页若「无文字且恰好一张整页图」（本工具生成的图片版 Word 就是这种），
# 直接把原图字节搬过去，不做二次重采样，画质无损。

IMAGE_DPI_DEFAULT = 300


def render_pdf_as_image_pdf(src_pdf, out_pdf, dpi=IMAGE_DPI_DEFAULT,
                            log=None, progress=None, name=None):
    """把一份版式 PDF 逐页栅格化，输出【图片版 PDF】。

    - 每页保持原页面尺寸，整页铺一张图
    - 成品不含任何文字层（get_text() 为空），不可选中/编辑/搜索
    - 已是「整页单图」的页直接搬原图，不二次压缩
    """
    log = log or (lambda message: None)
    progress = progress or (lambda current, total, name: None)
    name = name or os.path.basename(src_pdf)
    if not os.path.isfile(src_pdf):
        raise FileNotFoundError("找不到中间版式文件：{}".format(src_pdf))
    if dpi <= 0:
        raise ValueError("图片清晰度 dpi 必须为正数")

    with fitz.open(src_pdf) as src:
        total = src.page_count
        if total == 0:
            raise ValueError("版式 PDF 没有任何页面，无法转图片版")

        # 按每页真实尺寸累加估算内存，高 dpi 多页时提前提示
        est_pixels = 0.0
        for page in src:
            est_pixels += (page.rect.width / 72.0 * dpi) * (page.rect.height / 72.0 * dpi)
        if est_pixels > 600_000_000:
            log("  提示：{} 页 × {} dpi 较高，可能占用较多内存，请耐心等待".format(total, dpi))

        matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        with fitz.open() as out:
            for index, page in enumerate(src, 1):
                rect = page.rect
                new_page = out.new_page(width=rect.width, height=rect.height)
                has_text = bool(page.get_text().strip())
                images = page.get_images(full=True)

                if not has_text and len(images) == 1:
                    # 整页单图：原样搬图，避免二次栅格化损失画质
                    try:
                        info = src.extract_image(images[0][0])
                        data = info.get("image")
                        if not data:
                            raise ValueError("空图片")
                        new_page.insert_image(new_page.rect, stream=data,
                                              keep_proportion=False)
                    except Exception:
                        pix = page.get_pixmap(matrix=matrix, alpha=False,
                                              colorspace=fitz.csRGB)
                        new_page.insert_image(new_page.rect,
                                              stream=pix.tobytes("png"),
                                              keep_proportion=False)
                else:
                    # 含文字 / 表格 / 多图的页：整页渲染成一张图
                    pix = page.get_pixmap(matrix=matrix, alpha=False,
                                          colorspace=fitz.csRGB)
                    new_page.insert_image(new_page.rect,
                                          stream=pix.tobytes("png"),
                                          keep_proportion=False)

                log("  已转图片第 {}/{} 页".format(index, total))
                progress(index, total, name)
            out.save(out_pdf)

    verify_image_pdf(out_pdf, expected_pages=total)
    log("图片版校验通过：{} 页全部无文字层、每页含整页图".format(total))
    return out_pdf


def verify_image_pdf(pdf_path, expected_pages):
    """校验成品确实是图片版：页数一致、每页有图、没有任何文字层。

    不合格就删除坏文件，绝不交付「看起来是图片、其实还能选中文字」的半成品。
    """
    try:
        with fitz.open(pdf_path) as doc:
            if doc.page_count != expected_pages:
                raise ValueError("页数 {} != 期望 {}".format(doc.page_count, expected_pages))
            for index, page in enumerate(doc, 1):
                if page.get_text().strip():
                    raise ValueError("第 {} 页仍含文字层（可编辑），不是纯图片版".format(index))
                if len(page.get_images(full=True)) < 1:
                    raise ValueError("第 {} 页没有整页图片".format(index))
    except Exception as exc:
        try:
            os.remove(pdf_path)
        except Exception:
            pass
        raise ValueError("图片版校验失败，已删除不合格文件：{}".format(exc))

def convert_word_to_pdf(word_path, out_dir, log=None, progress=None,
                        image_dpi=IMAGE_DPI_DEFAULT):
    """Word 转【图片版 PDF】。

    流程固定两步，交付物永远是图片格式：
      1) 排出版式 PDF（中间文件）：
         - 优先本机 Word/WPS COM 引擎，版式最准确
         - 没有 Word 时走内置引擎（支持图片版 Word、文字/表格 Word）
      2) 把中间 PDF 逐页栅格化成整页图，写成最终图片版 PDF
    中间文件转换结束立即删除，不留在输出目录。
    """
    log = log or (lambda message: None)
    progress = progress or (lambda current, total, name: None)
    if not os.path.isfile(word_path):
        raise FileNotFoundError("找不到文件：{}".format(word_path))
    ext = os.path.splitext(word_path)[1].lower()
    if ext not in WORD_EXTS:
        raise ValueError("请选择 .doc 或 .docx 文件")

    os.makedirs(out_dir, exist_ok=True)
    output_path = unique_output_path(out_dir, word_path, ext=".pdf")
    name = os.path.basename(word_path)
    log("正在处理：{}（输出为图片版 PDF）".format(name))

    # 中间版式 PDF 放在输出目录的隐藏临时文件，finally 一定清理
    fd, layout_pdf = tempfile.mkstemp(
        prefix=".p2w_layout_", suffix=".pdf", dir=out_dir)
    os.close(fd)

    try:
        # ---- 第一步：排出版式 ----
        try:
            import pythoncom
            import win32com.client as wc

            pythoncom.CoInitialize()
            word = None
            document = None
            try:
                word = wc.DispatchEx("Word.Application")
                word.Visible = False
                word.DisplayAlerts = 0
                document = word.Documents.Open(
                    os.path.abspath(word_path),
                    ReadOnly=True,
                    AddToRecentFiles=False,
                )
                document.ExportAsFixedFormat(
                    OutputFileName=os.path.abspath(layout_pdf),
                    ExportFormat=17,  # wdExportFormatPDF
                )
                log("  已用本机 Word 引擎排出准确版式")
            finally:
                if document is not None:
                    try:
                        document.Close(False)
                    except Exception:
                        pass
                if word is not None:
                    try:
                        word.Quit()
                    except Exception:
                        pass
                pythoncom.CoUninitialize()
        except Exception as exc:
            log("  本机 Word 引擎不可用，使用内置排版：{}".format(exc))
            if os.path.exists(layout_pdf):
                try:
                    os.remove(layout_pdf)
                except Exception:
                    pass
            _convert_docx_to_pdf_builtin(
                word_path, layout_pdf, log=log, progress=progress,
                name=name, final=False,
            )

        if not os.path.isfile(layout_pdf) or os.path.getsize(layout_pdf) == 0:
            raise ValueError("版式排版失败，没有生成中间 PDF")

        # ---- 第二步：统一栅格化成图片版 ----
        log("  正在把版式转成图片版（{} dpi）…".format(image_dpi))
        render_pdf_as_image_pdf(
            layout_pdf, output_path, dpi=image_dpi,
            log=log, progress=progress, name=name,
        )
        log("已生成：{}".format(output_path))
        return output_path
    finally:
        if os.path.exists(layout_pdf):
            try:
                os.remove(layout_pdf)
            except Exception:
                pass



# ---- Word 内嵌图片的通用读取 ------------------------------------------------
# python-docx 的 inline_shapes 只读得到 <wp:inline>，读不到本工具生成的
# <wp:anchor> 锚定页图。下面这组函数直接解析 OOXML，按文档顺序把两类图都取出来，
# 既能让「图片版 Word 被编辑后」不丢页图，也能保住普通 Word 里图片的原位置。

_NS = {
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}


def _cjk_text_width(text, size):
    """内置 china-s 字体把每个字符（含 ASCII）按全角等宽渲染。

    实测：32 个中文 @11pt 渲染宽 352.0，50 个英文字符渲染宽 550.0，
    都精确等于 len(text) * size。而 fitz.Font.text_length() 对 ASCII 只返回
    约一半（239.2），拿它折行会让英文行撑出右边距被裁 —— 这是原版的错误。
    """
    return len(text) * size


def _image_rid_map(document):
    """把 docx 里所有图片关系 id 映射到图片二进制。"""
    out = {}
    try:
        rels = document.part.rels
    except Exception:
        return out
    for rid, rel in rels.items():
        try:
            if "image" in rel.reltype:
                out[rid] = rel.target_part.blob
        except Exception:
            continue
    return out


def _extent_pt(node):
    """从 drawing 节点向上找 wp:extent，EMU -> pt（1pt = 12700 EMU）。"""
    cur = node
    for _ in range(8):
        cur = cur.getparent() if cur is not None else None
        if cur is None:
            break
        for child in cur.iter():
            if child.tag == "{%s}extent" % _NS["wp"]:
                try:
                    return (int(child.get("cx")) / 12700.0,
                            int(child.get("cy")) / 12700.0)
                except Exception:
                    return None
    return None


def _anchor_page_images(document, archive):
    """按文档顺序取出「整页锚定图」，返回 [(rid, bytes, (w_pt, h_pt))]。

    只收 <wp:anchor> 里的图；用户后插入的小图标是 <wp:inline>，不会混进来。
    """
    try:
        from lxml import etree
        root = etree.fromstring(archive.read("word/document.xml"))
    except Exception:
        return []
    rid_map = _image_rid_map(document)
    out = []
    for anchor in root.findall(".//{%s}anchor" % _NS["wp"]):
        blip = anchor.find(".//{%s}blip" % _NS["a"])
        if blip is None:
            continue
        rid = blip.get("{%s}embed" % _NS["r"])
        if not rid or rid not in rid_map:
            continue
        ext = anchor.find("{%s}extent" % _NS["wp"])
        size_pt = None
        if ext is not None:
            try:
                size_pt = (int(ext.get("cx")) / 12700.0,
                           int(ext.get("cy")) / 12700.0)
            except Exception:
                size_pt = None
        out.append((rid, rid_map[rid], size_pt))
    return out


def _layout_content(document, archive, pdf, log, progress, name,
                    skip_rids=frozenset(), page_w=None, page_h=None):
    """按 document.body 的原始顺序，把段落 / 表格 / 内嵌图片写进已打开的 PDF。

    改进点：
    - 顺序保真：原来把所有段落画完、再画所有表格、最后画所有图片，顺序全乱。
    - 折行宽度用 len*size，修掉英文被横向裁切。
    - 图片从 XML 的 a:blip 取，inline 与 anchor 都能画，且能跳过已作为页图输出的部分。
    - 表格按文本行分块，超长单元格自动跨页，不丢字。
    - 延迟建页：没有可画内容时不产生空白页。
    """
    from docx.oxml.ns import qn as _qn_xml

    if page_w is None or page_h is None:
        page_w, page_h = 595.0, 842.0
        try:
            section = document.sections[0]
            page_w, page_h, _ = fit_page_size(
                section.page_width.pt, section.page_height.pt)
        except Exception:
            pass

    margin = 48.0
    usable_w = max(40.0, page_w - 2 * margin)
    usable_h = max(40.0, page_h - 2 * margin)
    font_name = "china-s"
    body_size = 11.0
    line_height = body_size * 1.5
    rid_map = _image_rid_map(document)

    page = None          # 延迟创建，避免输出多余空白页
    y = margin

    def ensure_page():
        nonlocal page, y
        if page is None:
            page = pdf.new_page(width=page_w, height=page_h)
            y = margin

    def new_page_if_needed(needed):
        nonlocal page, y
        ensure_page()
        if y + needed > page_h - margin:
            page = pdf.new_page(width=page_w, height=page_h)
            y = margin

    def wrap_text(text, size, max_width):
        """按真实渲染宽度折行：中文逐字、英文尽量不拆词，永不丢字符。"""
        lines = []
        raw_text = str(text).replace("\r\n", "\n").replace("\r", "\n")
        for raw_line in raw_text.split("\n"):
            if not raw_line:
                lines.append("")
                continue
            current = ""
            for ch in raw_line:
                candidate = current + ch
                if current and _cjk_text_width(candidate, size) > max_width:
                    lines.append(current)
                    if " " in current and not ch.isspace():
                        head, _, tail = current.rpartition(" ")
                        if head and _cjk_text_width(tail + ch, size) <= max_width:
                            lines[-1] = head
                            current = tail + ch
                            continue
                    current = ch
                else:
                    current = candidate
            lines.append(current)
        return lines

    def write_text_block(text, size=body_size, indent=0.0):
        nonlocal y
        step = size * 1.5
        for line in wrap_text(text, size, max(20.0, usable_w - indent)):
            new_page_if_needed(step)
            if line:
                page.insert_text(
                    (margin + indent, y + size), line,
                    fontname=font_name, fontsize=size, color=(0, 0, 0),
                )
            y += step

    def draw_paragraph_images(p_el):
        """画该段落里的图片（inline 与 anchor 一视同仁），保持原始位置顺序。"""
        nonlocal y
        for blip in p_el.findall(".//{%s}blip" % _NS["a"]):
            rid = blip.get("{%s}embed" % _NS["r"])
            if not rid or rid in skip_rids or rid not in rid_map:
                continue
            data = rid_map[rid]
            if not data:
                continue
            size_pt = _extent_pt(blip) or (None, None)
            img_w, img_h = size_pt[0] or usable_w, size_pt[1] or usable_w * 0.66
            if img_w > usable_w:
                ratio = usable_w / img_w
                img_w, img_h = img_w * ratio, img_h * ratio
            if img_h > usable_h:
                ratio = usable_h / img_h
                img_w, img_h = img_w * ratio, img_h * ratio
            new_page_if_needed(img_h + 8)
            rect = fitz.Rect(margin, y, margin + img_w, y + img_h)
            try:
                page.insert_image(rect, stream=data, keep_proportion=False)
            except Exception as exc:
                log("  跳过一张无法解码的图片：{}".format(exc))
                continue
            y += img_h + 8

    def draw_table(table):
        nonlocal y
        cell_size = 9.5
        line_step = cell_size * 1.4
        lines_per_page = max(1, int((usable_h - 10) / line_step))
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if not cells:
                continue
            col_w = usable_w / len(cells)
            wrapped = [wrap_text(c, cell_size, max(20.0, col_w - 12)) for c in cells]
            max_lines = max(len(w) for w in wrapped) or 1
            li = 0
            while li < max_lines:
                count = min(lines_per_page, max_lines - li)
                block_h = count * line_step + 10
                new_page_if_needed(block_h)
                x0, y0 = margin, y
                for k in range(count):
                    ly = y0 + 6 + k * line_step
                    idx = li + k
                    for ci, cell_lines in enumerate(wrapped):
                        if idx < len(cell_lines) and cell_lines[idx]:
                            page.insert_text(
                                (x0 + ci * col_w + 6, ly + cell_size),
                                cell_lines[idx],
                                fontname=font_name, fontsize=cell_size,
                                color=(0, 0, 0),
                            )
                for ci in range(len(cells) + 1):
                    gx = x0 + ci * col_w
                    page.draw_line((gx, y0), (gx, y0 + block_h),
                                   color=(0.7, 0.7, 0.7), width=0.6)
                page.draw_line((x0, y0 + block_h), (x0 + usable_w, y0 + block_h),
                               color=(0.7, 0.7, 0.7), width=0.6)
                y += block_h
                li += count

    body = document.element.body
    for child in body.iterchildren():
        if child.tag == _qn_xml("w:p"):
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if text:
                style = (paragraph.style.name or "").lower()
                if "heading" in style or "标题" in style:
                    write_text_block(text, size=16.0)
                else:
                    write_text_block(text)
            else:
                y += line_height * 0.4
            draw_paragraph_images(child)
        elif child.tag == _qn_xml("w:tbl"):
            draw_table(Table(child, document))

    return pdf

def _convert_docx_to_pdf_builtin(word_path, output_path, log, progress, name,
                                 final=True):
    """纯 Python 把 docx 转成 PDF，无需安装 Word 或任何字体。

    - 锚定图片版 Word（本工具生成）：按页面尺寸把页图逐张写成 PDF 页。
      即使用户在 Word 里后加了文字/批注，页图也不会丢 —— 文字另起一页追加。
    - inline 图片版 Word（第三方工具生成）：按媒体文件逐张成页，兼容旧行为。
    - 普通 Word：按 body 原顺序排版段落、表格、图片。

    final=False 时本函数只产出「版式 PDF」中间文件，由调用方再栅格化成图片版，
    因此不打印「已生成」、不把中间文件当成交付物。
    """
    if os.path.splitext(word_path)[1].lower() != ".docx":
        raise ValueError("没有 Word 引擎时，仅支持 .docx 文件；.doc 请先另存为 .docx")

    document = Document(word_path)

    with zipfile.ZipFile(word_path) as archive:
        media = [
            info.filename for info in archive.infolist()
            if not info.is_dir() and info.filename.startswith("word/media/")
        ]
        media = sorted(media, key=_image_order_key)
        has_text = any(p.text.strip() for p in document.paragraphs)
        has_tables = len(document.tables) > 0
        page_images = _anchor_page_images(document, archive)
        skip_rids = frozenset(rid for rid, _, _ in page_images)

        with fitz.open() as pdf:
            if page_images:
                log("  使用内置引擎导出图片版 PDF（共 {} 页）".format(len(page_images)))
                for index, (rid, data, size_pt) in enumerate(page_images, 1):
                    width_pt, height_pt = _page_size_for_index(document, index)
                    if width_pt is None and size_pt:
                        width_pt, height_pt = size_pt
                    if width_pt is None:
                        try:
                            from PIL import Image
                            image = Image.open(io.BytesIO(data))
                            dpi = image.info.get("dpi", (300, 300))[0] or 300
                            width_pt = image.width / float(dpi) * 72.0
                            height_pt = image.height / float(dpi) * 72.0
                        except Exception:
                            width_pt, height_pt = 595.0, 842.0
                    page = pdf.new_page(width=width_pt, height=height_pt)
                    page.insert_image(page.rect, stream=data, keep_proportion=False)
                    log("  已导出第 {}/{} 页".format(index, len(page_images)))
                    progress(index, len(page_images), name)
            elif media and not has_text and not has_tables:
                # 兼容第三方工具生成的 inline 整页图 Word
                log("  使用内置引擎导出图片版 PDF")
                for index, media_name in enumerate(media, 1):
                    data = archive.read(media_name)
                    width_pt, height_pt = _page_size_for_index(document, index)
                    if width_pt is None:
                        try:
                            from PIL import Image
                            image = Image.open(io.BytesIO(data))
                            dpi = image.info.get("dpi", (300, 300))[0] or 300
                            width_pt = image.width / float(dpi) * 72.0
                            height_pt = image.height / float(dpi) * 72.0
                        except Exception:
                            width_pt, height_pt = 595.0, 842.0
                    page = pdf.new_page(width=width_pt, height=height_pt)
                    page.insert_image(page.rect, stream=data, keep_proportion=False)
                    log("  已导出第 {}/{} 页".format(index, len(media)))
                    progress(index, len(media), name)

            # 文字 / 表格 / 非页图图片：延迟建页，没内容就不产生空白页
            _layout_content(
                document, archive, pdf, log, progress, name,
                skip_rids=skip_rids,
            )
            if pdf.page_count == 0:
                raise ValueError("文档里没有可导出的内容（既无文字、表格，也无图片）")
            pdf.save(output_path)

    if final:
        log("已生成：{}".format(output_path))
    return output_path


def _page_size_for_index(document, index):
    """取第 index 页的页面尺寸（从 docx 的分节信息推断）。

    图片数多于分节数时返回 (None, None)，让调用方按图片自身 DPI 推断，
    不再复用最后一节尺寸（混合页面尺寸时原实现会把后面的页拉变形）。
    """
    try:
        sections = document.sections
        if not sections:
            return None, None
        idx = index - 1
        if idx < 0 or idx >= len(sections):
            return None, None
        section = sections[idx]
        return section.page_width.pt, section.page_height.pt
    except Exception:
        return None, None





class App(QMainWindow):
    FONT_FAMILY = FONT

    def _font(self, size, bold=False):
        weight = QFont.Weight.Bold if bold else QFont.Weight.Normal
        return QFont(self.FONT_FAMILY, size, weight)

    def __init__(self, initial_files=None):
        super().__init__()
        self.files = []
        self.file_keys = set()
        self.queue = queue.Queue()
        self.busy = False

        self.setWindowTitle("PDF 转 Word")
        # 默认按「屏幕可用区域」居中开一个小窗，不写死尺寸：
        # 笔记本上旧版的 980x1020 会顶出屏幕，底部按钮点不到。
        try:
            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else None
        except Exception:
            avail = None
        if avail is not None and avail.width() > 0 and avail.height() > 0:
            x, y, w, h = default_window_rect(
                avail.x(), avail.y(), avail.width(), avail.height())
        else:
            x, y, w, h = 80, 60, 860, 620
        self.setGeometry(x, y, w, h)
        # 下限设得很小：窗口可自由拖大拖小，小屏也能缩进去。
        self.setMinimumSize(WIN_MIN_W, WIN_MIN_H)
        self.setAcceptDrops(True)

        # PyInstaller onefile 模式下 __file__ 指向临时解压目录，
        # _MEIPASS 才是资源根目录；两个都试，避免打包后图标丢失。
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_dir, "app.ico")
        if not os.path.isfile(icon_path):
            icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self._build_ui()

        # 让所有拖放事件统一交给主窗口处理，避免拖到输入框/列表/日志区时被吞掉。
        for widget in self.findChildren(QWidget):
            widget.setAcceptDrops(False)

        self._on_func_changed()
        if initial_files:
            first = initial_files[0].lower()
            if first.endswith(WORD_EXTS):
                self.func_combo.setCurrentIndex(1)
            self._add_paths(initial_files)

        self._log("等待开始…")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._process_queue)
        self.timer.start(100)

    def _build_ui(self):
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #f2f2f2; }
            QGroupBox {
                border: 1px solid #c8c8c8;
                border-radius: 4px;
                margin-top: 6px;
                background: #f2f2f2;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QPushButton {
                background: #e6e6e6;
                border: 1px solid #bcbcbc;
                border-radius: 4px;
                padding: 4px 10px;
            }
            QPushButton:hover { background: #dcdcdc; }
            QPushButton:disabled { background: #cccccc; color: #777777; }
            QPushButton#startButton {
                background: #3b6fe0;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 13pt;
                font-weight: bold;
                min-height: 42px;
            }
            QPushButton#startButton:hover { background: #2f5ec7; }
            QPushButton#startButton:disabled { background: #7f9be0; color: #eaf0ff; }
            QLineEdit, QComboBox, QListWidget, QTextEdit {
                background: white;
                border: 1px solid #bcbcbc;
                border-radius: 2px;
                padding: 2px 4px;
            }
            QComboBox::drop-down { border: none; }
            QProgressBar {
                border: 1px solid #bcbcbc;
                border-radius: 4px;
                background: white;
                text-align: center;
                font-size: 9pt;
            }
            QProgressBar::chunk { background: #3b6fe0; border-radius: 3px; }
            """
        )

        # 整体留白与间距收紧，让小窗口也能一次性显示到「开始转换」。
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(4)

        title = QLabel("PDF 转 Word")
        title.setFont(self._font(20, bold=True))
        root.addWidget(title)

        subtitle = QLabel("选文件 → 选方向 → 点「开始转换」")
        subtitle.setStyleSheet("color: #888888;")
        subtitle.setFont(self._font(10))
        root.addWidget(subtitle)

        func_row = QHBoxLayout()
        func_row.addWidget(QLabel("转换方向："))
        self.func_combo = QComboBox()
        self.func_combo.addItems(["PDF 转 Word", "Word 转 PDF"])
        self.func_combo.setFixedWidth(160)
        self.func_combo.currentIndexChanged.connect(self._on_func_changed)
        func_row.addWidget(self.func_combo)
        func_row.addStretch(1)
        root.addLayout(func_row)
        root.addSpacing(4)

        # 拖放区（高度压到 64，小屏也放得下）
        self.drop_zone = QFrame()
        self.drop_zone.setFixedHeight(64)
        self.drop_zone.setStyleSheet(DROP_STYLE)
        drop_layout = QVBoxLayout(self.drop_zone)
        drop_layout.setContentsMargins(0, 0, 0, 0)
        drop_layout.setSpacing(0)

        arrow = QLabel("↓")
        arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        arrow.setFont(self._font(16, bold=True))
        self.drop_label = QLabel("把 PDF 文件拖到这里，即可加入列表")
        self.drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_label.setFont(self._font(11))
        drop_layout.addWidget(arrow)
        drop_layout.addWidget(self.drop_label)
        root.addWidget(self.drop_zone)
        root.addSpacing(4)

        # 文件列表（可随窗口拉伸，下限 96 而不是写死 170）
        self.file_label = QLabel("PDF 文件（可多选，也可直接拖入）")
        root.addWidget(self.file_label)
        list_area = QHBoxLayout()
        self.file_list = QListWidget()
        self.file_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_list.setMinimumHeight(96)
        list_area.addWidget(self.file_list, 1)

        button_column = QVBoxLayout()
        add_button = QPushButton("添加…")
        add_button.clicked.connect(self._add_files)
        remove_button = QPushButton("移除选中")
        remove_button.clicked.connect(self._remove_selected)
        clear_button = QPushButton("清空")
        clear_button.clicked.connect(self._clear_files)
        for button in (add_button, remove_button, clear_button):
            button.setFixedWidth(96)
            button_column.addWidget(button)
        button_column.addStretch(1)
        list_area.addLayout(button_column)
        root.addLayout(list_area, 1)

        # 输出目录
        root.addSpacing(4)
        root.addWidget(QLabel("输出文件夹"))
        out_row = QHBoxLayout()
        self.out_edit = QLineEdit(desktop_path())
        browse_button = QPushButton("浏览…")
        browse_button.setFixedWidth(96)
        browse_button.clicked.connect(self._choose_output)
        out_row.addWidget(self.out_edit, 1)
        out_row.addWidget(browse_button)
        root.addLayout(out_row)

        # PDF 转 Word 选项
        self.pdf_options = QGroupBox(" PDF 转 Word 选项 ")
        pdf_layout = QVBoxLayout(self.pdf_options)
        info = QLabel("高清图片版 —— 版式 100% 还原，逐页锚定不裁切，文字不可编辑")
        info.setWordWrap(True)
        pdf_layout.addWidget(info)
        dpi_row = QHBoxLayout()
        dpi_row.addSpacing(2)
        dpi_row.addWidget(QLabel("图片版清晰度："))
        self.dpi_combo = QComboBox()
        self.dpi_combo.addItems(["150 dpi", "200 dpi", "300 dpi", "400 dpi"])
        self.dpi_combo.setCurrentText("300 dpi")
        self.dpi_combo.setFixedWidth(100)
        dpi_row.addWidget(self.dpi_combo)
        dpi_row.addStretch(1)
        pdf_layout.addLayout(dpi_row)
        root.addWidget(self.pdf_options)

        # Word 转 PDF 说明（成品固定为图片版）
        self.word_hint = QGroupBox(" Word 转 PDF 选项 ")
        word_layout = QVBoxLayout(self.word_hint)
        hint = QLabel(
            "成品是【图片版 PDF】：每页一张整页图，文字不可选中、不可编辑。\n"
            "先排出准确版式（优先本机 Word，没装 Word 用内置引擎），再统一转成图片。"
        )
        hint.setWordWrap(True)
        word_layout.addWidget(hint)
        word_dpi_row = QHBoxLayout()
        word_dpi_row.addSpacing(2)
        word_dpi_row.addWidget(QLabel("图片清晰度："))
        self.word_dpi_combo = QComboBox()
        self.word_dpi_combo.addItems(["150 dpi", "200 dpi", "300 dpi", "400 dpi"])
        self.word_dpi_combo.setCurrentText("300 dpi")
        self.word_dpi_combo.setFixedWidth(100)
        word_dpi_row.addWidget(self.word_dpi_combo)
        word_dpi_row.addStretch(1)
        word_layout.addLayout(word_dpi_row)
        self.word_hint.setVisible(False)
        root.addWidget(self.word_hint)

        # 日志区：可伸缩，给一个小下限，窗口缩小时优先压缩这里，
        # 从而保证下面的进度条和「开始转换」始终留在可视区。
        root.addSpacing(4)
        log_box = QGroupBox(" ")
        log_layout = QVBoxLayout(log_box)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(56)
        log_layout.addWidget(self.log_text)
        root.addWidget(log_box, 1)

        # 进度条
        self.progress = QProgressBar()
        self.progress.setFixedHeight(18)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        # 开始按钮：显式最小高度，永远不会被挤没
        self.start_button = QPushButton("开始转换")
        self.start_button.setObjectName("startButton")
        self.start_button.setMinimumHeight(42)
        self.start_button.clicked.connect(self._start_conversion)
        root.addWidget(self.start_button)

    def _to_pdf(self):
        return self.func_combo.currentIndex() == 1

    def _on_func_changed(self, index=None):
        to_pdf = self._to_pdf()
        if self.files:
            self.files.clear()
            self.file_keys.clear()
            self._refresh_list()
            self._log("已切换转换方向，文件列表已清空")
        self.setWindowTitle("Word 转 PDF" if to_pdf else "PDF 转 Word")
        self.file_label.setText(
            "Word 文件（.doc/.docx，可多选，也可直接拖入）"
            if to_pdf
            else "PDF 文件（可多选，也可直接拖入）"
        )
        self.drop_label.setText(
            "把 Word 文件拖到这里，即可加入列表"
            if to_pdf
            else "把 PDF 文件拖到这里，即可加入列表"
        )
        self.pdf_options.setVisible(not to_pdf)
        self.word_hint.setVisible(to_pdf)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drop_zone.setStyleSheet(DROP_HOVER_STYLE)
        else:
            super().dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self.drop_zone.setStyleSheet(DROP_STYLE)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.drop_zone.setStyleSheet(DROP_STYLE)
        paths = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if path:
                    paths.append(path)
        if paths:
            self._add_paths(paths)
        event.acceptProposedAction()

    def _log(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append("[{}] {}".format(timestamp, message))
        self.log_text.moveCursor(QTextCursor.MoveOperation.End)

    def _process_queue(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "progress":
                    current, total, name = payload
                    self.progress.setMaximum(total)
                    self.progress.setValue(current)
                    self.progress.setFormat("{}：{}/{} 页".format(name, current, total))
                elif kind == "done":
                    self._on_done(payload)
        except queue.Empty:
            pass

    def _wanted_exts(self):
        return WORD_EXTS if self._to_pdf() else PDF_EXTS

    def _refresh_list(self):
        self.file_list.clear()
        self.file_list.addItems(self.files)

    def _append_path(self, path, added):
        path = os.path.abspath(os.path.normpath(path))
        key = os.path.normcase(path)
        if key in self.file_keys:
            return
        self.file_keys.add(key)
        self.files.append(path)
        added.append(path)

    def _add_paths(self, paths):
        wanted = self._wanted_exts()
        added = []
        for raw in paths:
            path = os.path.normpath(str(raw).strip().strip('"'))
            if os.path.isdir(path):
                for folder, _, names in os.walk(path):
                    for name in names:
                        if name.lower().endswith(wanted):
                            self._append_path(os.path.join(folder, name), added)
            elif os.path.isfile(path):
                if path.lower().endswith(wanted):
                    self._append_path(path, added)
                else:
                    self._log("跳过不匹配的文件：{}".format(os.path.basename(path)))
            else:
                self._log("路径不存在：{}".format(path))
        if added:
            self._refresh_list()
            self._log("已加入 {} 个文件".format(len(added)))

    def _add_files(self):
        if self._to_pdf():
            file_filter = "Word 文件 (*.doc *.docx);;所有文件 (*.*)"
        else:
            file_filter = "PDF 文件 (*.pdf);;所有文件 (*.*)"
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择文件", desktop_path(), file_filter
        )
        if paths:
            self._add_paths(paths)

    def _remove_selected(self):
        # QListWidgetItem 没有 row() 方法，必须用列表的 row(item)。
        selected = sorted(
            [self.file_list.row(item) for item in self.file_list.selectedItems()],
            reverse=True,
        )
        if not selected:
            QMessageBox.information(self, "移除选中", "请先在列表中选中要移除的文件。")
            return
        for index in selected:
            path = self.files.pop(index)
            self.file_keys.discard(os.path.normcase(os.path.abspath(path)))
        self._refresh_list()
        self._log("已移除 {} 个文件".format(len(selected)))

    def _clear_files(self):
        if not self.files:
            return
        count = len(self.files)
        self.files.clear()
        self.file_keys.clear()
        self._refresh_list()
        self._log("已清空 {} 个文件".format(count))

    def _choose_output(self):
        folder = QFileDialog.getExistingDirectory(
            self, "选择输出文件夹", self.out_edit.text() or desktop_path()
        )
        if folder:
            self.out_edit.setText(os.path.normpath(folder))

    def _start_conversion(self):
        if self.busy:
            return
        files = list(self.files)
        if not files:
            QMessageBox.warning(self, "还没有文件", "请先添加或拖入文件。")
            return
        out_dir = self.out_edit.text().strip()
        if not out_dir:
            QMessageBox.warning(self, "输出文件夹", "请选择输出文件夹。")
            return
        try:
            os.makedirs(out_dir, exist_ok=True)
        except Exception as exc:
            QMessageBox.critical(self, "输出文件夹", "无法创建输出文件夹：\n{}".format(exc))
            return

        to_pdf = self._to_pdf()
        dpi = int(self.dpi_combo.currentText().split()[0])
        image_dpi = int(self.word_dpi_combo.currentText().split()[0])

        self.busy = True
        self.start_button.setEnabled(False)
        self.start_button.setText("转换中…")
        self.func_combo.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setMaximum(1)
        self.progress.setValue(0)
        self.progress.setFormat("准备中…")
        self._log(
            "开始转换，共 {} 个文件，方向：{}".format(
                len(files), "Word 转 PDF（图片版）" if to_pdf else "PDF 转 Word"
            )
        )

        worker = threading.Thread(
            target=self._worker,
            args=(files, out_dir, to_pdf, dpi, image_dpi),
            daemon=True,
        )
        worker.start()

    def _worker(self, files, out_dir, to_pdf, dpi, image_dpi):
        success = 0
        failed = 0
        outputs = []
        for path in files:
            try:
                common = dict(
                    log=lambda message: self.queue.put(("log", message)),
                    progress=lambda current, total, name: self.queue.put(
                        ("progress", (current, total, name))
                    ),
                )
                if to_pdf:
                    output = convert_word_to_pdf(
                        path, out_dir, image_dpi=image_dpi, **common)
                else:
                    output = convert_one(path, out_dir, dpi=dpi, **common)
                success += 1
                outputs.append(output)
                self.queue.put(("log", "[完成] {}".format(os.path.basename(output))))
            except Exception as exc:
                failed += 1
                self.queue.put(("log", "[失败] {}：{}".format(os.path.basename(path), exc)))
                self.queue.put(("log", traceback.format_exc(limit=4)))
        self.queue.put(("done", (success, failed, outputs)))

    def _on_done(self, payload):
        success, failed, outputs = payload
        self.busy = False
        self.start_button.setEnabled(True)
        self.start_button.setText("开始转换")
        self.func_combo.setEnabled(True)
        self.progress.setValue(self.progress.maximum())
        self.progress.setFormat("完成：成功 {} 个，失败 {} 个".format(success, failed))
        if success:
            self._log("转换完成：成功 {} 个，失败 {} 个。".format(success, failed))
            if failed == 0:
                QMessageBox.information(
                    self,
                    "转换完成",
                    "成功转换 {} 个文件。\n\n输出文件夹：\n{}".format(
                        success, self.out_edit.text()
                    ),
                )
            else:
                QMessageBox.warning(
                    self,
                    "部分文件转换失败",
                    "成功 {} 个，失败 {} 个。\n请查看日志了解详情。".format(success, failed),
                )
        else:
            self._log("转换失败：共 {} 个文件未成功。".format(failed))
            QMessageBox.critical(self, "转换失败", "没有文件转换成功，请查看日志了解详情。")


def cli_main(argv):
    parser = argparse.ArgumentParser(description="PDF / Word 互转命令行模式")
    parser.add_argument("files", nargs="+", help="PDF 或 Word 文件路径")
    parser.add_argument("--to-pdf", action="store_true",
                        help="强制按 Word 转 PDF 处理（默认按文件后缀自动判断）")
    parser.add_argument("--dpi", type=int, default=300,
                        help="PDF 转 Word 渲染清晰度")
    parser.add_argument("--image-dpi", type=int, default=IMAGE_DPI_DEFAULT,
                        help="Word 转 PDF 图片版清晰度（默认 300）")
    parser.add_argument("--out", default=desktop_path())
    args = parser.parse_args(argv)

    ok = 0
    for path in args.files:
        ext = os.path.splitext(path)[1].lower()
        if ext not in PDF_EXTS + WORD_EXTS:
            print("跳过不支持的文件：{}".format(path))
            continue
        # 按后缀自动判断方向，混合拖入时不再只看第一个文件。
        to_pdf = ext in WORD_EXTS
        if args.to_pdf:
            if ext not in WORD_EXTS:
                print("跳过：--to-pdf 只接受 .doc/.docx，当前是 {}".format(path))
                continue
            to_pdf = True
        try:
            if to_pdf:
                output = convert_word_to_pdf(
                    path, args.out, image_dpi=args.image_dpi,
                    log=lambda message: print(message))
            else:
                output = convert_one(
                    path, args.out, dpi=args.dpi,
                    log=lambda message: print(message))
            print(output)
            ok += 1
        except Exception as exc:
            print("[失败] {}：{}".format(os.path.basename(path), exc))
    return 0 if ok else 1


def _write_crash_log(exc_info=None):
    """程序异常时把堆栈写到桌面，方便换电脑出问题时排查。"""
    try:
        import traceback as _tb
        path = os.path.join(desktop_path(), "PDF转Word_错误日志.txt")
        if exc_info and exc_info[0] is not None:
            text = "".join(_tb.format_exception(*exc_info))
        else:
            text = _tb.format_exc()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("PDF 转 Word 工具崩溃日志\n")
            handle.write("=" * 40 + "\n")
            handle.write(text)
        return path
    except Exception:
        return None


def main():
    enable_dpi_awareness()
    argv = sys.argv[1:]

    # 命令行参数直接可用，不再强制要求 --cli 前缀；
    # 拖到 EXE 图标上的文件路径不以 - 开头，不会被误判。
    cli_flags = ("--to-pdf", "--dpi", "--image-dpi", "--out", "-h", "--help")
    looks_cli = bool(argv) and (
        argv[0] == "--cli"
        or any(a in cli_flags or a.startswith(
            ("--dpi=", "--image-dpi=", "--out=")) for a in argv)
    )
    if looks_cli:
        rest = argv[1:] if argv[0] == "--cli" else argv
        return cli_main(rest)

    # 控制台模式打包时隐藏黑框（windowed 打包下无控制台，调用是安全的空操作）。
    hide_console()

    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    font_family = pick_font()
    app.setFont(QFont(font_family, 10))
    App.FONT_FAMILY = font_family

    # 全局异常兜底：崩溃时写日志到桌面，而不是无声退出。
    def excepthook(exc_type, exc_value, exc_tb):
        path = _write_crash_log((exc_type, exc_value, exc_tb))
        try:
            QMessageBox.critical(
                None, "程序出错",
                "发生错误，详情已保存到桌面：\n{}\n\n{}".format(path, exc_value),
            )
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = excepthook

    # 支持把 PDF / Word 直接拖到 EXE 图标上打开。
    initial_files = [
        arg
        for arg in sys.argv[1:]
        if os.path.isfile(arg)
        and os.path.splitext(arg)[1].lower() in PDF_EXTS + WORD_EXTS
    ]

    window = App(initial_files=initial_files)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
