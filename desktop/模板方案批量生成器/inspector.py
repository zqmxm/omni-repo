"""模板原文体检：扫描模板里的可替换文字，给出候选原文清单。

候选来源包括 Word/Excel（OOXML 与旧版 OLE）、PDF 文本层/属性、以及文件名中的片段。
对数值单元格会同时给出「显示值」与「底层值」，提醒浮点尾差与日期序列号。
"""
from __future__ import annotations

import html
import re
import struct
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

import doc_engine
from generator import SKIP_NAMES, SUPPORTED_EXTS, TemplateItem

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

SPLIT_RE = re.compile(r"[，,。；;：:、（）()【】\[\]「」『』<>《》\"'`\-_/\\| \t\r\n]+")
TOKEN_RE = re.compile(
    r"\d{4}年\d{1,2}月(?:\d{1,2}日)?|\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d+\.\d+|\d{4,}|[A-Za-z][A-Za-z0-9_-]{2,}"
)
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_UNIT = 60
MAX_FILES = 300
MAX_CANDIDATES = 400


@dataclass
class TextCandidate:
    text: str
    count: int = 0
    files: list[str] = field(default_factory=list)
    raw: str = ""
    note: str = ""


def _add_unit(units: list[tuple[str, str, str]], text: str,
              raw: str = "", note: str = "") -> None:
    text = html.unescape(str(text or "")).strip()
    if not text or CONTROL_RE.search(text) or len(text) > 400:
        return
    units.append((text, raw, note))


def _docx_units(zf: zipfile.ZipFile) -> list[tuple[str, str, str]]:
    units: list[tuple[str, str, str]] = []
    names = [n for n in zf.namelist()
             if n.startswith("word/") and n.endswith(".xml")
             and any(k in n for k in ("document", "header", "footer", "footnote", "endnote", "comment"))]
    for name in names[:30]:
        try:
            root = ET.fromstring(zf.read(name))
        except Exception:
            continue
        for para in root.iter(W_NS + "p"):
            runs = [t.text or "" for t in para.iter(W_NS + "t")]
            whole = "".join(runs)
            _add_unit(units, whole)
            for run in runs:
                _add_unit(units, run)
    return units


def _xlsx_units(zf: zipfile.ZipFile) -> list[tuple[str, str, str]]:
    units: list[tuple[str, str, str]] = []
    try:
        styles = zf.read("xl/styles.xml").decode("utf-8", errors="replace")
        date_styles = doc_engine._excel_date_formats(styles)
    except Exception:
        date_styles = {}
    try:
        wb_xml = zf.read("xl/workbook.xml").decode("utf-8", errors="replace")
        date1904 = 'date1904="1"' in wb_xml or "date1904='1'" in wb_xml
    except Exception:
        date1904 = False

    shared: list[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        try:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(S_NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(S_NS + "t")))
        except Exception:
            pass

    for name in zf.namelist():
        if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name):
            continue
        try:
            root = ET.fromstring(zf.read(name))
        except Exception:
            continue
        for c in root.iter(S_NS + "c"):
            ctype = c.get("t") or ""
            raw = ""
            note = ""
            if ctype == "s":
                v = c.find(S_NS + "v")
                if v is None or not v.text:
                    continue
                try:
                    text = shared[int(v.text)]
                except (ValueError, IndexError):
                    continue
            elif ctype == "inlineStr":
                is_el = c.find(S_NS + "is")
                if is_el is None:
                    continue
                text = "".join(t.text or "" for t in is_el.iter(S_NS + "t"))
            else:
                v = c.find(S_NS + "v")
                if v is None or not v.text:
                    continue
                raw = v.text.strip()
                sid = c.get("s")
                sid_n = int(sid) if sid and sid.isdigit() else None
                if sid_n in date_styles:
                    dt = doc_engine._serial_to_datetime(raw, date1904)
                    shown = doc_engine._format_excel_date(dt, date_styles[sid_n]) if dt else None
                    if shown:
                        text = shown
                        note = "日期单元格"
                        raw = raw
                    else:
                        text = raw
                else:
                    sig = doc_engine._num_sig(raw)
                    text = sig or raw
                    if sig and sig != raw:
                        note = "浮点尾差"
            _add_unit(units, text, raw, note)
    return units


def _pdf_units(path: Path) -> list[tuple[str, str, str]]:
    units: list[tuple[str, str, str]] = []
    try:
        import pymupdf
        with pymupdf.open(str(path)) as doc:
            for page in doc:
                for line in page.get_text("text").splitlines():
                    _add_unit(units, line)
                meta = doc.metadata or {}
                for key in ("title", "author", "subject", "keywords", "creator"):
                    val = meta.get(key)
                    if val:
                        _add_unit(units, val, note="PDF 属性")
    except Exception:
        pass
    return units


def _doc_units(path: Path) -> list[tuple[str, str, str]]:
    """从旧版 .doc 的 WordDocument 流提取正文。"""
    units: list[tuple[str, str, str]] = []
    try:
        import olefile
        if not olefile.isOleFile(str(path)):
            return units
        with olefile.OleFileIO(str(path)) as ole:
            word = ole.openstream("WordDocument").read()
            fc_clx, lcb_clx, table_name, ccp_text = doc_engine._doc_parse_fib(word)
            clx = ole.openstream(table_name).read()[fc_clx:fc_clx + lcb_clx]
            pieces = doc_engine._doc_parse_clx(clx)
            chunks = []
            for cp0, cp1, fc, compressed, _prm in pieces:
                if cp0 >= ccp_text:
                    break
                count = min(cp1, ccp_text) - cp0
                if count <= 0:
                    continue
                byte_len = count if compressed else count * 2
                chunks.append(doc_engine._doc_decode_piece(word[fc:fc + byte_len], compressed))
            text = "".join(chunks)
            for line in re.split(r"[\r\n\x07]+", text):
                _add_unit(units, line)
    except Exception:
        pass
    return units


def _xls_units(path: Path) -> list[tuple[str, str, str]]:
    units: list[tuple[str, str, str]] = []
    try:
        import xlrd
        book = xlrd.open_workbook(str(path), formatting_info=False)
        for sheet in book.sheets():
            for row in range(sheet.nrows):
                for col in range(sheet.ncols):
                    cell = sheet.cell(row, col)
                    if cell.ctype == xlrd.XL_CELL_TEXT:
                        _add_unit(units, cell.value)
                    elif cell.ctype == xlrd.XL_CELL_NUMBER:
                        sig = doc_engine._num_sig(str(cell.value))
                        text = sig or str(cell.value)
                        raw = str(cell.value) if sig and sig != str(cell.value) else ""
                        _add_unit(units, text, raw, "浮点尾差" if raw else "")
                    elif cell.ctype == xlrd.XL_CELL_DATE:
                        try:
                            dt = xlrd.xldate_as_datetime(cell.value, book.datemode)
                            _add_unit(units, dt.strftime("%Y-%m-%d"), note="日期单元格")
                        except Exception:
                            pass
    except Exception:
        pass
    return units


def _file_units(path: Path) -> list[tuple[str, str, str]]:
    ext = path.suffix.lower()
    try:
        if ext in (".docx", ".xlsx"):
            with zipfile.ZipFile(path) as zf:
                return _docx_units(zf) if ext == ".docx" else _xlsx_units(zf)
        if ext == ".pdf":
            return _pdf_units(path)
        if ext == ".doc":
            return _doc_units(path)
        if ext == ".xls":
            return _xls_units(path)
    except Exception:
        pass
    return []


def _candidate_pieces(text: str) -> list[str]:
    """把一个文本单元拆成适合作为「原内容」的候选片段。"""
    out: list[str] = []
    t = re.sub(r"\s+", " ", text).strip()
    if 2 <= len(t) <= MAX_UNIT:
        out.append(t)
    for seg in SPLIT_RE.split(t):
        seg = seg.strip()
        if 2 <= len(seg) <= MAX_UNIT:
            out.append(seg)
    for m in TOKEN_RE.finditer(t):
        s = m.group(0)
        if 2 <= len(s) <= MAX_UNIT:
            out.append(s)
    return list(dict.fromkeys(out))


def scan_templates(templates: list[TemplateItem]) -> list[TextCandidate]:
    """扫描所有模板，返回按出现次数排序的候选原文。"""
    files: list[Path] = []
    for item in templates:
        if item.is_dir:
            for p in sorted(item.path.rglob("*")):
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS \
                        and not any(p.name.startswith(s) for s in SKIP_NAMES):
                    files.append(p)
                    if len(files) >= MAX_FILES:
                        break
        elif item.path.suffix.lower() in SUPPORTED_EXTS:
            files.append(item.path)
        if len(files) >= MAX_FILES:
            break

    counts: dict[str, int] = defaultdict(int)
    sources: dict[str, list[str]] = defaultdict(list)
    metas: dict[str, tuple[str, str]] = {}

    for path in files:
        seen_in_file: dict[str, int] = defaultdict(int)
        units = _file_units(path)
        # 文件名片段也是常见替换目标（如 AAAA-竣工技术资料.docx 中的 AAAA）
        stem = path.stem
        for piece in _candidate_pieces(stem):
            units.append((piece, "", "文件名"))
        for text, raw, note in units:
            for piece in _candidate_pieces(text):
                if seen_in_file[piece] >= 3:
                    continue
                seen_in_file[piece] += 1
                counts[piece] += 1
                if path.name not in sources[piece] and len(sources[piece]) < 4:
                    sources[piece].append(path.name)
                if (raw or note) and piece not in metas:
                    metas[piece] = (raw if raw != piece else "", note)

    result: list[TextCandidate] = []
    for text, count in counts.items():
        if len(text) > MAX_UNIT:
            continue
        if re.fullmatch(r"[\d\s.]+", text) and len(text) < 4:
            continue
        if text.startswith("<") or text.startswith("http"):
            continue
        raw, note = metas.get(text, ("", ""))
        result.append(TextCandidate(text=text, count=count,
                                    files=list(sources[text]), raw=raw, note=note))
    result.sort(key=lambda c: (-c.count, -len(c.text), c.text))
    return result[:MAX_CANDIDATES]
