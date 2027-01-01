"""文档批量替换核心（源自本仓库「文档批量替换工具/core.py」，按本软件需要沿用）。

不启动、不依赖 Microsoft Office / WPS：
  - docx/docm/xlsx/xlsm 等 OOXML：直接读写 zip + xml 内部件，保留原有格式
  - 旧版 doc/xls：直接扫描 OLE 复合文档内的文本字节并原地等长替换，保留文件结构
"""
from __future__ import annotations

import codecs
import datetime
import html
import json
import os
import pathlib
import re
import shutil
import struct
import tempfile
import zipfile
from dataclasses import dataclass
import xml.etree.ElementTree as ET

SUPPORTED = {'.docx', '.docm', '.dotx', '.dotm', '.xlsx', '.xlsm', '.xltx', '.xltm'}
LEGACY = {'.doc', '.xls'}

PH_OPEN = '\ue000'          # 兼容旧格式（仅导出用，新占位符不再含数字）
PH_CLOSE = '\ue001'
# 新占位符 = 单个私用区字符，不含 ASCII 数字/字母；
# 旧格式 \ue000<idx>\ue001 也兼容还原，避免残留数据无法恢复。
PH_RE = re.compile('\ue000(\\d+)\ue001|[\ue000-\ue0ff\U000f0000-\U000ffffd]')
PH_BMP_BASE = 0xE000
PH_SPUA_BASE = 0xF0000


def _ph(idx: int) -> str:
    """规则序号 -> 单个私用区字符（不含可被普通规则命中的字符）。"""
    return chr(PH_BMP_BASE + idx) if idx < 0xFF else chr(PH_SPUA_BASE + idx)


def _ph_idx(s: str) -> int:
    ch = s[0]
    cp = ord(ch)
    if PH_BMP_BASE <= cp < PH_BMP_BASE + 0xFF:
        return cp - PH_BMP_BASE
    return cp - PH_SPUA_BASE


TEXT_TAGS = {'t', 'w:t', 'w:instrText', 'w:delText', 'a:t', 'v:textpath',
             # 文档属性 / 自定义 XML 里的可见文字
             'dc:title', 'dc:subject', 'dc:creator', 'dc:description',
             'cp:keywords', 'cp:lastModifiedBy', 'vt:lpstr', 'vt:lpwstr'}
# 允许改的“显示名”属性（工作表名、批注作者提示、可选文字等），不含任何引用型属性
TEXT_ATTRS = ('name', 'title', 'descr', 'caption', 'tooltip', 'alt')
TEXT_ATTR_RE = re.compile(
    r'(?P<pre>\b(?:' + '|'.join(TEXT_ATTRS) + r')=")(?P<val>[^"]*)(?P<post>")')
P_BLOCK_RE = re.compile(r'<w:p(?:\s[^>]*)?>.*?</w:p>', re.S)   # 仅保留兼容，实际改用栈式配对
SI_BLOCK_RE = re.compile(r'<(?:si|is)(?:\s[^>]*)?>.*?</(?:si|is)>', re.S)
TEXT_NODE_RE = re.compile(
    r'(?P<open><(?P<tag>[A-Za-z_][\w.\-:]*)(?P<attrs>\s[^>]*?)?>)(?P<inner>[^<]*)(?P<close></(?P=tag)\s*>)')

# 部件判定：除显式黑名单外，所有 .xml 文本部件都参与替换，避免漏掉
# workbook / customXml / table / commentsExtended / docProps 等。
_PART_SKIP_RE = re.compile(
    r'(?:^|/)(?:styles\d*|theme\d*|fontTable|webSettings|settings|'
    r'Content_Types|connections|queryTable\d*|pivotCache\w+|'
    r'itemProps\d*|vbaProject|printerSettings)\.xml$'
    r'|/_rels/|(?:^|/)\.rels$|/(?:media|embeddings|theme)/',
    re.I)


def _should_process_part(name: str) -> bool:
    if not name.lower().endswith('.xml'):
        return False
    if _PART_SKIP_RE.search('/' + name):
        return False
    return True


INVALID_NAME_RE = re.compile(r'[*?"<>|:\x00-\x1f]')
RESERVED_NAMES = {'CON', 'PRN', 'AUX', 'NUL',
                  *(f'COM{i}' for i in range(1, 10)),
                  *(f'LPT{i}' for i in range(1, 10))}


@dataclass
class Rule:
    old: str
    new: str


def _variants(text: str):
    """大小写自动适配：原文写成小写时，同时匹配全大写 / 首字母大写等常见形态。"""
    out = [text]
    if text:
        out.extend([text.lower(), text.upper(), text[:1].upper() + text[1:].lower(),
                    text[:1].lower() + text[1:].upper()])
    seen, result = set(), []
    for v in out:
        if v and v not in seen:
            seen.add(v)
            result.append(v)
    return sorted(result, key=len, reverse=True)


NUMERIC_RE = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')


def _num_sig(text: str):
    """把数值归一到 Excel 的 15 位有效数字，消除 27.858371000000002 这类浮点尾差。"""
    s = str(text).strip()
    if not NUMERIC_RE.fullmatch(s):
        return None
    try:
        return '%.15g' % float(s)
    except (ValueError, OverflowError):
        return None


class Context:
    def __init__(self, rules, case_sensitive: bool = False):
        self.rules = [(r[0], r[1]) for r in rules if r and r[0]]
        self.case_sensitive = case_sensitive
        self.patterns = []
        self.numeric_rules = []
        for idx, (old, _new) in enumerate(self.rules):
            variants = [old] if case_sensitive else _variants(old)
            for v in variants:
                self.patterns.append((re.compile(re.escape(v)), idx))
            sig = _num_sig(old)
            if sig is not None:
                self.numeric_rules.append((sig, idx))
        self.patterns.sort(key=lambda p: len(p[0].pattern), reverse=True)
        self.total = 0
        self.notes = []
        self.final_path = None   # Word 保格式替换时若目标被占用，记录实际写入路径

    def apply(self, text: str):
        """把命中内容换成占位符，避免多条规则之间发生连锁 / 二次替换。"""
        if not text or not self.patterns:
            return text, 0
        n = 0
        for pat, idx in self.patterns:
            def repl(_m, k=idx):
                nonlocal n
                n += 1
                self.total += 1
                return _ph(k)
            text = pat.sub(repl, text)
        return text, n

    def apply_exact(self, text: str):
        """整串精确匹配，专用于数值 / 日期显示值。

        数值单元格必须整串相等才替换：规则 1111->9999 不能把 11110 改成 99990，
        也不能把 1111.5 改成 9999.5。文本节点仍用 apply() 做子串匹配。
        """
        if not text or not self.patterns:
            return text, 0
        for pat, idx in self.patterns:
            if pat.fullmatch(text):
                self.total += 1
                return _ph(idx), 1
        # 浮点尾差兜底：Excel 常把 27.858371 存成 27.858371000000002
        sig = _num_sig(text)
        if sig is not None:
            for nsig, idx in self.numeric_rules:
                if nsig == sig:
                    self.total += 1
                    return _ph(idx), 1
        return text, 0

    def apply_slots(self, slots):
        """跨 run 替换：slots 为 [(节点序号, 文字), ...]，保持每个 run 的位置。"""
        n = 0
        for pat, idx in self.patterns:
            current = ''.join(s for _, s in slots)
            matches = list(pat.finditer(current))
            if not matches:
                continue
            for m in reversed(matches):
                start, end = m.span()
                for i in range(start, end):
                    owner = slots[i][0]
                    slots[i] = (owner, '')
                slots[start] = (slots[start][0], _ph(idx))
                n += 1
                self.total += 1
        return n

    def restore(self, xml_text: str, escape: bool = True):
        """占位符 -> 新内容（写入 XML 时必须转义，否则 & < > 会破坏文件）。"""
        if not PH_RE.search(xml_text):
            return xml_text

        def rep(m):
            try:
                idx = int(m.group(1)) if m.group(1) is not None else _ph_idx(m.group(0))
                new = self.rules[idx][1]
            except (ValueError, IndexError, TypeError):
                return m.group(0)
            return html.escape(new, quote=False) if escape else new

        return PH_RE.sub(rep, xml_text)


def _tag_of(open_tag: str) -> str:
    m = re.match(r'<([^\s>/]+)', open_tag)
    return m.group(1) if m else ''


def _escape_ph_text(s: str) -> str:
    """把解码后的文本重新转成合法 XML 文本，占位符原样保留。

    原文 `合同 &amp; 附件` 解码后是 `合同 & 附件`，命中规则后若直接写回，
    裸 `&` 会让整份 XML 解析失败 -> 整篇放弃替换。此处按占位符切段，
    只对普通片段做 html.escape，占位符保持可还原。
    """
    parts, last = [], 0
    for m in PH_RE.finditer(s):
        parts.append(html.escape(s[last:m.start()], quote=False))
        parts.append(m.group(0))
        last = m.end()
    parts.append(html.escape(s[last:], quote=False))
    return ''.join(parts)


def _strip_decl_encoding(text: str) -> str:
    """去掉 XML 声明里的 encoding，避免 ET.fromstring(str) 在部分版本报错。"""
    return re.sub(r'(<\?xml[^>]*?\s)encoding=(["\'])[^"\']*\2',
                  r'\1', text, count=1)


def _fix_decl_encoding(text: str, enc: str) -> str:
    """写回前把 encoding 声明改成实际编码，避免声明 GBK 而内容是 UTF-8 的乱码。"""
    actual = 'utf-16' if enc == 'utf-16' else ('utf-32' if enc == 'utf-32' else 'utf-8')
    if re.search(r'<\?xml[^>]*?\sencoding=', text):
        return re.sub(r'(<\?xml[^>]*?\sencoding=)(["\'])[^"\']*\2',
                      lambda m: m.group(1) + m.group(2) + actual + m.group(2),
                      text, count=1)
    return text


def _p_block_spans(text: str):
    """栈式配对 <w:p ...> / </w:p>，只返回最外层完整段落区间。

    正则 `.*?` 会在文本框内部的第一个 </w:p> 处截断，把正文和框内文字
    错误地聚到一起；这里用配对保证结构边界不被跨越。
    """
    opens = [(m.start(), m.end()) for m in re.finditer(r'<w:p(?:\s[^>]*)?>', text)]
    closes = [m.start() for m in re.finditer(r'</w:p\s*>', text)]
    tokens = [(p, 0, e) for p, e in opens] + [(p, 1, p) for p in closes]
    tokens.sort(key=lambda t: (t[0], t[1]))
    stack, spans = [], []
    for pos, kind, _e in tokens:
        if kind == 0:
            stack.append(pos)
        elif stack:
            start = stack.pop()
            if not stack:
                spans.append((start, pos + len('</w:p>')))
    # 部分 WPS 文档存在未闭合的 <w:p>，栈到文末仍未清空；
    # 按「下一个未闭合 <w:p> 起点 / 文末」补齐，避免后半段失去跨 run 替换能力。
    rest = sorted(stack)
    for i, start in enumerate(rest):
        end = rest[i + 1] if i + 1 < len(rest) else len(text)
        if end > start:
            spans.append((start, end))
    return spans


def _regex_spans(text: str, pattern):
    return [(m.start(), m.end()) for m in pattern.finditer(text)]


def _apply_spans(text: str, spans, fn) -> str:
    for a, b in reversed(spans):
        text = text[:a] + fn(text[a:b]) + text[b:]
    return text


def _process_text_attrs(xml_text: str, ctx: Context) -> str:
    """替换白名单属性里的显示文字（如 Excel 工作表名）。"""
    def one(m):
        val = html.unescape(m.group('val'))
        new, _n = ctx.apply(val)
        if new == val:
            return m.group(0)
        return m.group('pre') + _escape_ph_text(new) + m.group('post')
    return TEXT_ATTR_RE.sub(one, xml_text)


def _needs_xml_space(text: str, ctx: Context) -> bool:
    """替换结果以空格开头/结尾时，Word 需要 xml:space="preserve" 才不会吞掉空格。"""
    plain = ctx.restore(text, escape=False)
    return bool(plain) and (plain[:1].isspace() or plain[-1:].isspace())


def _process_text_nodes(xml_text: str, ctx: Context, block_spans=None,
                        block_kind: str = ""):
    """处理文本节点；block_spans 给出结构区间，在区间内合并跨 run 文本。

    block_kind="p"/"si" 时在 first_pass 之后重新计算区间：单节点替换可能插入
    xml:space="preserve" 或把 "&" 转义成 "&amp;"，使文本长度变化，继续沿用
    替换前的偏移会导致后续段落错位、跨 run 原文漏替换。
    """
    count = 0

    def one_node(m):
        nonlocal count
        tag = _tag_of(m.group('open'))
        if tag not in TEXT_TAGS:
            return m.group(0)
        inner = m.group('inner')
        if not inner:
            return m.group(0)
        decoded = html.unescape(inner)
        new, n = ctx.apply(decoded)
        count += n
        if not n:
            return m.group(0)
        open_tag = m.group('open')
        if decoded[:1].isspace() or decoded[-1:].isspace() or _needs_xml_space(new, ctx):
            if 'xml:space' not in open_tag:
                open_tag = open_tag[:-1] + ' xml:space="preserve">'
        return open_tag + _escape_ph_text(new) + m.group('close')

    first_pass = TEXT_NODE_RE.sub(one_node, xml_text)

    # 跨 run：在块内把多个文本节点拼起来统一匹配，再把结果写回各自的节点
    def block_sub(block):
        nonlocal count
        nodes = list(TEXT_NODE_RE.finditer(block))
        usable = [n for n in nodes if _tag_of(n.group('open')) in TEXT_TAGS]
        if len(usable) < 2:
            return block
        decoded = [html.unescape(n.group('inner')) for n in usable]
        slots = []
        for i, d in enumerate(decoded):
            slots.extend((i, ch) for ch in d)
        if not slots:
            return block
        n = ctx.apply_slots(slots)
        if not n:
            return block
        count += n
        rebuilt = {}
        for idx in range(len(usable)):
            rebuilt[idx] = ''.join(s for owner, s in slots if owner == idx)
        out, last = [], 0
        for i, nd in enumerate(usable):
            out.append(block[last:nd.start()])
            text = rebuilt[i]
            open_tag = nd.group('open')
            if text[:1].isspace() or text[-1:].isspace() or _needs_xml_space(text, ctx):
                if 'xml:space' not in open_tag:
                    open_tag = open_tag[:-1] + ' xml:space="preserve">'
            out.append(open_tag + _escape_ph_text(text) + nd.group('close'))
            last = nd.end()
        out.append(block[last:])
        return ''.join(out)

    if not block_spans and block_kind == "p":
        block_spans = _p_block_spans(first_pass)
    elif not block_spans and block_kind == "si":
        block_spans = _regex_spans(first_pass, SI_BLOCK_RE)
    if not block_spans:
        return first_pass
    return _apply_spans(first_pass, block_spans, block_sub)


def process_xml(data: bytes, ctx: Context):
    """处理单个 xml 部件；任何失败都回滚计数、保持原样，绝不输出坏文件。"""
    if not data or b'<' not in data:
        return data, 0
    bom = b''
    raw = data
    enc = 'utf-8'
    if data.startswith(codecs.BOM_UTF8):
        bom, raw, enc = codecs.BOM_UTF8, data[len(codecs.BOM_UTF8):], 'utf-8'
    elif data.startswith(codecs.BOM_UTF16_LE):
        bom, raw, enc = codecs.BOM_UTF16_LE, data[len(codecs.BOM_UTF16_LE):], 'utf-16'
    elif data.startswith(codecs.BOM_UTF16_BE):
        bom, raw, enc = codecs.BOM_UTF16_BE, data[len(codecs.BOM_UTF16_BE):], 'utf-16'
    elif data[:4] in (b'\xff\xfe\x00\x00', b'\x00\x00\xfe\xff'):
        enc = 'utf-32'
    try:
        text = raw.decode(enc)
    except (UnicodeDecodeError, LookupError):
        return data, 0

    before = ctx.total
    try:
        # 1) 文本节点（先单节点，再按结构区间做跨 run 合并；
        #    区间在 first_pass 之后计算，避免 XML 转义/属性插入引起偏移错位）
        new_text = _process_text_nodes(text, ctx, block_kind="p")
        new_text = _process_text_nodes(new_text, ctx, block_kind="si")
        # 2) 白名单属性里的显示文字
        new_text = _process_text_attrs(new_text, ctx)
        # 3) 占位符 -> 新内容（XML 文本需转义）
        new_text = ctx.restore(new_text, escape=True)
        if new_text == text:
            ctx.total = before          # 没有任何实际改动（如 A->A），计数不得虚报
            return data, 0
        # 4) 合法性校验：去掉声明里的 encoding 再喂给解析器
        try:
            ET.fromstring(_strip_decl_encoding(new_text))
        except (ET.ParseError, ValueError):
            ctx.total = before
            return data, 0
        new_text = _fix_decl_encoding(new_text, enc)
        try:
            return bom + new_text.encode(enc), ctx.total - before
        except UnicodeEncodeError:
            ctx.total = before
            return data, 0
    except Exception:
        ctx.total = before              # 兜底：任何异常都不留下半截计数
        return data, 0


# --------------------------- Excel 数值 / 日期单元格 ---------------------------

# 单元格：<c r="D6" s="64" t="s"><v>13</v></c>  /  <c r="B5" s="16"><v>120.78</v></c>
# 分两种：自闭合 <c .../ >，或有内容 <c ...>...</c>；严格区分避免跨单元格误匹配
CELL_RE = re.compile(
    r'<c\b(?P<attrs>[^>]*?)/>|<c\b(?P<attrs2>[^>]*)>(?P<body>.*?)</c>', re.S)
V_RE = re.compile(r'<v>\s*(.*?)\s*</v>', re.S)
# 内置日期时间格式号（Excel built-in numFmtId）
BUILTIN_DATE_FMT = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | {50, 51, 52, 53, 54, 55, 56, 57, 58}


def _excel_date_formats(styles_xml: str):
    """返回 {样式索引: 格式串}，只保留日期/时间类格式。"""
    result = {}
    if not styles_xml:
        return result
    custom = {}
    for m in re.finditer(r'<numFmt\b([^>]*)/>', styles_xml):
        attrs = m.group(1)
        fid = re.search(r'numFmtId="(\d+)"', attrs)
        code = re.search(r'formatCode="([^"]*)"', attrs)
        if fid and code:
            custom[int(fid.group(1))] = html.unescape(code.group(1))
    cellxfs = re.search(r'<cellXfs\b[^>]*>(.*?)</cellXfs>', styles_xml, re.S)
    if not cellxfs:
        return result
    for i, m in enumerate(re.finditer(r'<xf\b([^>]*)/?>', cellxfs.group(1))):
        fidm = re.search(r'numFmtId="(\d+)"', m.group(1))
        if not fidm:
            continue
        fid = int(fidm.group(1))
        code = custom.get(fid, '')
        if fid in BUILTIN_DATE_FMT or _looks_like_date_format(code):
            result[i] = code or _builtin_date_code(fid)
    return result


def _excel_num_formats(styles_xml: str):
    """返回 {样式索引: 格式串}，用于按单元格显示的数字文本匹配（如 0.00 显示 27.86）。"""
    result = {}
    if not styles_xml:
        return result
    custom = {}
    for m in re.finditer(r'<numFmt\b([^>]*)/>', styles_xml):
        attrs = m.group(1)
        fid = re.search(r'numFmtId="(\d+)"', attrs)
        code = re.search(r'formatCode="([^"]*)"', attrs)
        if fid and code:
            custom[int(fid.group(1))] = html.unescape(code.group(1))
    cellxfs = re.search(r'<cellXfs\b[^>]*>(.*?)</cellXfs>', styles_xml, re.S)
    if not cellxfs:
        return result
    for i, m in enumerate(re.finditer(r'<xf\b([^>]*)/?>', cellxfs.group(1))):
        fidm = re.search(r'numFmtId="(\d+)"', m.group(1))
        if not fidm:
            continue
        fid = int(fidm.group(1))
        code = custom.get(fid, '')
        if code and not _looks_like_date_format(code):
            result[i] = code
    return result


def _format_excel_number(raw: str, code: str):
    """按常见 Excel 数字格式渲染显示文本；无法可靠渲染时返回 None。"""
    if not code:
        return None
    c = re.sub(r'_.', '', code)
    c = re.sub(r'\[[^\]]*\]', '', c)
    c = c.split(';')[0]
    if any(ch in c.lower() for ch in ('y', 'm', 'd', 'h', 's', 'e+', 'e-')):
        return None
    c = re.sub(r'"[^"]*"', '', c)
    c = re.sub(r'\\.', '', c)
    if '%' in c:
        return None
    m = re.fullmatch(r'([#0,]*)(?:\.([0#]+))?', c)
    if not m:
        return None
    frac = len(m.group(2) or '')
    try:
        val = float(raw)
    except ValueError:
        return None
    text = f'{val:.{frac}f}'
    if ',' in m.group(1):
        intpart, dec = text.split('.') if frac else (text, '')
        intpart = re.sub(r'\B(?=(\d{3})+(?!\d))', ',', intpart)
        text = intpart + ('.' + dec if frac else '')
    return text


def _looks_like_date_format(code: str) -> bool:
    """判断自定义格式是否含年月日时分秒标记（忽略引号内的字面量）。"""
    if not code:
        return False
    literal = re.sub(r'"[^"]*"', '', code)
    return bool(re.search(r'[ymdhs]', literal, re.I))


def _builtin_date_code(fid: int) -> str:
    codes = {14: 'm/d/yyyy', 15: 'd-mmm-yy', 16: 'd-mmm', 17: 'mmm-yy',
             18: 'h:mm AM/PM', 19: 'h:mm:ss AM/PM', 20: 'h:mm', 21: 'h:mm:ss',
             22: 'm/d/yyyy h:mm'}
    return codes.get(fid, '')


def _serial_to_datetime(value, date1904: bool = False):
    """Excel 日期序列号 -> datetime；兼容 1900 / 1904 两套日期系统。

    1900 系统里 Excel 虚构了 1900-02-29（序列号 60），1~59 的基准是 1899-12-31，
    61 及以后是 1899-12-30；原实现一律用 1899-12-30，导致 1900 年初整体差一天。
    """
    try:
        num = float(value)
    except (ValueError, TypeError):
        return None
    if num < 0 or num > 2958465 or (not date1904 and num < 1):
        return None
    try:
        if date1904:
            base = datetime.datetime(1904, 1, 1)
            return base + datetime.timedelta(days=num)
        if num == 60:
            # Excel 虚构的 1900-02-29 不是真实日历日，datetime 无法表示；
            # 宁可跳过该单元格，也不渲染出一个错误的日期。
            return None
        base = (datetime.datetime(1899, 12, 31) if num < 60
                else datetime.datetime(1899, 12, 30))
        return base + datetime.timedelta(days=num)
    except (OverflowError, ValueError):
        return None


def _format_excel_date(dt, code: str):
    """按 Excel 格式串把日期渲染成用户看到的文本（含中文年月日）。

    修正点：
      - `h:mm` 里的 mm 是「分钟」，不是月份（原实现一律当月份，14:37 会显示 14:08）
      - `AM/PM` 整体识别，否则 A / M / P 会被当成日期占位符，输出 `A8/P8`
      - m 紧跟在 h/hh 段之后才视为分钟，其余为月份（mmm 输出英文缩写）
    """
    if not code:
        return dt.strftime('%Y-%m-%d')
    c = re.sub(r'_.', '', code)                 # 去掉下划线对齐
    c = re.sub(r'\[[^\]]*\]', '', c)          # 去掉颜色/条件/区域前缀
    c = c.split(';')[0]                        # 只取正数段
    ap = 'AM' if dt.hour < 12 else 'PM'
    hour12 = dt.hour % 12 or 12
    month_abbr = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
    out = []
    i = 0
    after_hour = False
    while i < len(c):
        ch = c[i]
        if ch == '"':                            # 引号内是字面量（中文字面量）
            j = c.find('"', i + 1)
            if j < 0:
                break
            out.append(c[i + 1:j]); i = j + 1
            continue
        if ch == '\\' and i + 1 < len(c):
            out.append(c[i + 1]); i += 2
            continue
        if c[i:i + 5].upper() == 'AM/PM':
            out.append(ap); i += 5; continue
        if c[i:i + 2].upper() == 'A/P':
            out.append(ap[0]); i += 2; continue
        m = re.match(r'([ymdhs])\1*', c[i:], re.I)
        if m:
            tok = m.group(0); cnt = len(tok); key = tok[0].lower()
            if key == 'y':
                out.append(dt.strftime('%Y') if cnt >= 4 else dt.strftime('%y'))
            elif key == 'm':
                if after_hour:                   # 分钟
                    out.append('%02d' % dt.minute if cnt >= 2 else str(dt.minute))
                elif cnt >= 3:
                    out.append(month_abbr[dt.month - 1])
                else:
                    out.append(dt.strftime('%m') if cnt >= 2 else str(dt.month))
            elif key == 'd':
                out.append(dt.strftime('%d') if cnt >= 2 else str(dt.day))
            elif key == 'h':
                out.append(('%02d' % hour12 if cnt >= 2 else str(hour12))
                           if 'AM/PM' in c.upper() or 'A/P' in c.upper()
                           else (dt.strftime('%H') if cnt >= 2 else str(dt.hour)))
                after_hour = True
            elif key == 's':
                out.append(dt.strftime('%S') if cnt >= 2 else str(dt.second))
            i += cnt
            continue
        if ch not in ':':
            after_hour = False                   # 出现其它分隔符后，m 重新表示月份
        out.append(ch)
        i += 1
    return ''.join(out).strip()


def _process_xlsx_numbers(xml_text: str, ctx: Context, date_styles: dict,
                         date1904: bool = False, num_styles: dict = None):
    """扫描 worksheet 的数值单元格 <v>，对数值本身及日期显示文本应用替换。

    替换计数统一由 ctx.total 承担（调用方用 before/after 差值统计）。
    """
    def one_cell(m):
        if m.group('body') is None:
            return m.group(0)  # 自闭合单元格无值，跳过
        attrs = m.group('attrs2') or ''
        body = m.group('body')
        # 共享字符串索引、布尔、错误、内联字符串交由文本逻辑处理，这里跳过
        if re.search(r'\bt="(s|b|e|inlineStr|str)"', attrs):
            return m.group(0)
        vm = V_RE.search(body)
        if not vm:
            return m.group(0)
        raw = vm.group(1)
        if not raw or not re.fullmatch(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', raw):
            return m.group(0)

        sm = re.search(r'\bs="(\d+)"', attrs)
        sid = int(sm.group(1)) if sm else None
        new_raw = raw
        matched = False
        # 1) 显示的数字文本【整串精确】匹配（含 15 位有效数字浮点尾差兜底，
        #    如规则 27.858371 命中底层 27.858371000000002）
        replaced, n = ctx.apply_exact(raw)
        if n:
            new_raw = replaced
            matched = True

        # 2) 按单元格数字格式渲染显示文本后再匹配（如 0.00 显示 27.86）
        if not matched and num_styles and sid in num_styles:
            shown = _format_excel_number(raw, num_styles[sid])
            if shown and shown != raw:
                rep_shown, n1 = ctx.apply_exact(shown)
                if n1:
                    new_raw = rep_shown
                    matched = True

        # 3) 日期序列号：按格式渲染成显示文本后再匹配（如 2026年9月1日）
        if not matched and sid in date_styles:
            dt = _serial_to_datetime(raw, date1904)
            if dt:
                shown = _format_excel_date(dt, date_styles[sid])
                rep_shown, n2 = ctx.apply_exact(shown)
                if n2:
                    new_raw = rep_shown
                    matched = True

        if not matched:
            return m.group(0)

        # 占位符还原为真实值（不转义）用于判断结果类型；占位符本身仍写回，
        # 由调用方的 ctx.restore 统一转成最终文本
        plain = ctx.restore(new_raw, escape=False)
        new_body = body[:vm.start(1)] + new_raw + body[vm.end(1):]
        new_attrs = attrs
        # 替换结果不是纯数字 / 超过 15 位有效数字（Excel 会丢精度）/ 原单元格是日期格式
        # -> 写成标准内联字符串，避免 Excel/WPS 显示科学计数法或错位日期
        digits = re.sub(r'[-.]', '', plain)
        force_str = (not re.fullmatch(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', plain)
                     or len(digits) >= 15 or sid in date_styles)
        if force_str:
            # t="str" 在 OOXML 中专属「公式字符串结果」，用于普通单元格可能被 Excel
            # 判定为文件格式异常；t="inlineStr" + <is><t> 才是标准写法。
            body_no_v = re.sub(r'<v\b[^>]*>.*?</v>', '', body, count=1, flags=re.S)
            new_body = body_no_v + '<is><t>' + html.escape(plain, quote=False) + '</t></is>'
            if re.search(r'\bt="', new_attrs):
                new_attrs = re.sub(r'\bt="[^"]*"', 't="inlineStr"', new_attrs)
            else:
                new_attrs = new_attrs.rstrip() + ' t="inlineStr"'
        return '<c' + new_attrs + '>' + new_body + '</c>'

    return CELL_RE.sub(one_cell, xml_text)


def _is_ooxml(path: str) -> bool:
    try:
        with open(path, 'rb') as f:
            return f.read(4)[:2] == b'PK'
    except OSError:
        return False


def process_ooxml(src: str, dst: str, ctx: Context):
    """复制 zip，只替换其中的 xml 文本部件（含 Excel 数值/日期单元格）。"""
    changed = 0
    tmp = dst + '.tmp'
    try:
        with zipfile.ZipFile(src, 'r') as zin, zipfile.ZipFile(tmp, 'w') as zout:
            # styles.xml 的日期/数字格式 + workbook.xml 的 1904 日期系统
            date_styles, num_styles, date1904 = {}, {}, False
            for name in zin.namelist():
                low = name.lower()
                if low.endswith('xl/styles.xml'):
                    try:
                        styles_text = zin.read(name).decode('utf-8', errors='replace')
                        date_styles = _excel_date_formats(styles_text)
                        num_styles = _excel_num_formats(styles_text)
                    except Exception:
                        date_styles, num_styles = {}, {}
                elif low.endswith('xl/workbook.xml'):
                    try:
                        wb = zin.read(name).decode('utf-8', errors='replace')
                        date1904 = bool(re.search(
                            r'<workbookPr\b[^>]*\bdate1904=["\'](?:1|true)["\']', wb, re.I))
                    except Exception:
                        date1904 = False
            for info in zin.infolist():
                data = zin.read(info.filename)
                if _should_process_part(info.filename):
                    before = ctx.total
                    data, _n = process_xml(data, ctx)
                    # worksheet 额外处理 <v> 数值 / 日期单元格；
                    # 仅当部件确为 UTF-8 文本时执行，避免把 UTF-16 部件解码写坏
                    if (re.search(r'xl/worksheets/sheet\d+\.xml$', info.filename)
                            and not data.startswith((codecs.BOM_UTF16_LE,
                                                    codecs.BOM_UTF16_BE))):
                        before2 = ctx.total
                        text = data.decode('utf-8', errors='replace')
                        text = _process_xlsx_numbers(text, ctx, date_styles, date1904, num_styles)
                        text = ctx.restore(text, escape=True)
                        try:
                            ET.fromstring(_strip_decl_encoding(text))
                            data = _fix_decl_encoding(text, 'utf-8').encode('utf-8')
                        except (ET.ParseError, ValueError):
                            ctx.total = before2   # 放弃这次数值替换，计数不得虚报
                    changed += ctx.total - before
                zout.writestr(info, data)
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return changed


# ------------------------------ 旧版 doc / xls ------------------------------

def _encoded_variants(text: str, encoding: str):
    out = []
    for v in ([text] if encoding == 'raw' else _variants(text)):
        try:
            out.append(v.encode(encoding))
        except (UnicodeEncodeError, LookupError):
            continue
    return out


def _looks_like_text(buf: bytes, pos: int, length: int, enc: str) -> bool:
    """命中点附近是否像文本；避免短规则在图片/压缩数据里随机命中并改坏文件。"""
    lo, hi = max(0, pos - 16), min(len(buf), pos + length + 16)
    win = buf[lo:hi]
    if not win:
        return False
    if enc == 'utf-16le':
        # 命中串本身必须能按 UTF-16LE 解码为可读字符（兼容中文+ASCII 混排）
        needle = buf[pos:pos + length]
        try:
            chars = needle.decode('utf-16le')
        except UnicodeDecodeError:
            return False
        if sum(1 for ch in chars if ch.isprintable() or ch in '\t\r\n') / max(1, len(chars)) < 0.85:
            return False
        # 再看紧邻的小窗口，避免在随机二进制流里误命中短串
        lo = max(0, pos - 6 - ((pos - 6) % 2))
        hi = min(len(buf), pos + length + 6)
        win = buf[lo:hi]
        cps = [win[i] | (win[i + 1] << 8) for i in range(0, len(win) - 1, 2)]
        good = sum(1 for cp in cps
                   if 0x20 <= cp < 0x7f or 0x4e00 <= cp <= 0x9fff
                   or 0x3000 <= cp <= 0x303f or 0xff00 <= cp <= 0xffef
                   or cp in (9, 10, 13))
        return good / max(1, len(cps)) > 0.5
    # 真实文本（中文 / 英文 / UTF-16 交错）在局部窗口里字节种类很少；
    # 图片、压缩数据、0..255 这类二进制流几乎每个字节都不同。
    if len(set(win)) > max(24, len(win) // 3):
        return False
    if enc == 'latin-1':
        good = sum(1 for b in win if 0x20 <= b < 0x7f or b in (9, 10, 13))
        return good / len(win) > 0.85
    good = sum(1 for b in win
               if 0x20 <= b < 0x7f or b in (9, 10, 13) or b >= 0x80)
    return good / len(win) > 0.80


def patch_binary(data: bytes, ctx: Context):
    """在原始字节流中查找文本并等长替换（不足处补空格），不改动任何文件结构。"""
    if not data or not ctx.rules:
        return data, 0, 0
    out = bytearray(data)
    occupied = []
    done, skipped = 0, 0
    for idx, (old, new) in enumerate(ctx.rules):
        for enc in ('utf-16le', 'gbk', 'utf-8', 'latin-1'):
            olds = _encoded_variants(old, enc)
            if not olds:
                continue
            news = _encoded_variants(new, enc) or [b'']
            new_bytes = news[0]
            for ob in olds:
                if not ob:
                    continue
                start = 0
                while True:
                    pos = out.find(ob, start)
                    if pos < 0:
                        break
                    end = pos + len(ob)
                    if any(pos < e and s < end for s, e in occupied):
                        start = end
                        continue
                    if len(new_bytes) > len(ob):
                        skipped += 1
                        start = end
                        continue
                    if not _looks_like_text(out, pos, len(ob), enc):
                        start = end
                        continue
                    pad_unit = b' \x00' if enc == 'utf-16le' else (b'\x00 ' if enc == 'utf-16be' else b' ')
                    pad = (pad_unit * ((len(ob) - len(new_bytes)) // len(pad_unit) + 1))[:len(ob) - len(new_bytes)]
                    patch = new_bytes + pad
                    out[pos:end] = patch
                    occupied.append((pos, end))
                    done += 1
                    start = end
    return bytes(out), done, skipped


def _doc_parse_fib(word: bytes):
    """解析 WordDocument 流的 FIB，返回 (fcClx, lcbClx, table_name, ccpText)。"""
    flags = struct.unpack_from('<H', word, 0x0a)[0]
    table_name = '1Table' if (flags >> 9) & 1 else '0Table'
    csw = struct.unpack_from('<H', word, 0x20)[0]
    pos = 0x22 + csw * 2
    cslw = struct.unpack_from('<H', word, pos)[0]
    pos += 2 + cslw * 4
    cb_rg = struct.unpack_from('<H', word, pos)[0]
    pos += 2
    fc_clx, lcb_clx = struct.unpack_from('<II', word, pos + 33 * 8)
    ccp_text = struct.unpack_from('<I', word, 0x4c)[0]
    return fc_clx, lcb_clx, table_name, ccp_text


def _doc_parse_clx(clx: bytes):
    """解析 CLX -> PlcPcd，返回 [(cp_start, cp_end, fc, compressed, prm), ...]。"""
    i = 0
    while i < len(clx) and clx[i] == 1:           # 跳过 RgPrc
        cb = struct.unpack_from('<H', clx, i + 1)[0]
        i += 3 + cb
    if i >= len(clx) or clx[i] != 2:
        return []
    lcb = struct.unpack_from('<I', clx, i + 1)[0]
    i += 5
    plc = clx[i:i + lcb]
    if len(plc) < 12:
        return []
    n = (len(plc) - 4) // 12
    cps = [struct.unpack_from('<I', plc, j * 4)[0] for j in range(n + 1)]
    pieces = []
    for k in range(n):
        off = (n + 1) * 4 + k * 8
        _flags, fc, prm = struct.unpack_from('<HIH', plc, off)
        compressed = bool(fc & 0x40000000)
        real_fc = fc & 0x3fffffff
        pieces.append((cps[k], cps[k + 1], real_fc, compressed, prm))
    return pieces


def _doc_build_clx(pieces):
    """由 piece 列表构造 CLX（只含一个 Pcdt，无 RgPrc）。"""
    n = len(pieces)
    plc = bytearray()
    for cp in [p[0] for p in pieces] + [pieces[-1][1]]:
        plc += struct.pack('<I', cp)
    for cp0, cp1, fc, compressed, prm in pieces:
        fc_val = fc | (0x40000000 if compressed else 0)
        plc += struct.pack('<HIH', 0, fc_val, prm)
    clx = bytearray()
    clx += b'\x02' + struct.pack('<I', len(plc)) + plc
    return bytes(clx)


def _doc_decode_piece(raw: bytes, compressed: bool):
    if compressed:
        return raw.decode('gbk', errors='replace')
    return raw.decode('utf-16le', errors='replace')


def _doc_encode_piece(text: str, compressed: bool):
    if compressed:
        return text.encode('gbk', errors='replace')
    return text.encode('utf-16le', errors='replace')


def _rtf_escape(text: str) -> str:
    """把文本转成 RTF 内容：GBK 可编码的字符直接写，其余用 \\uNNNN? 表示。"""
    out = []
    for ch in text:
        if ch == '\\':
            out.append('\\\\')
        elif ch == '{':
            out.append('\\{')
        elif ch == '}':
            out.append('\\}')
        elif ch == '\r' or ch == '\n':
            out.append('\n')
        elif ch == '\x07':                     # Word 里的单元格/制表分隔
            out.append('\\tab ')
        elif ord(ch) < 128:
            out.append(ch)
        else:
            try:
                ch.encode('gbk')
                out.append(ch)
            except UnicodeEncodeError:
                cp = ord(ch)
                if cp >= 0x8000:
                    cp -= 0x10000
                out.append('\\u%d?' % cp)
    return ''.join(out)


def _build_rtf(text: str) -> bytes:
    """由纯文本构造 RTF（段落用 \\par，中文用 GBK 代码页）。"""
    paras = []
    for line in re.split(r'[\r\n]+', text):
        paras.append(_rtf_escape(line) + '\\par\n')
    body = ''.join(paras)
    rtf = ('{\\rtf1\\ansi\\ansicpg936\\deff0'
           '{\\fonttbl{\\f0\\fnil\\fcharset134 SimSun;}}'
           '\\f0\\fs24 ' + body + '}')
    return rtf.encode('gbk', errors='replace')


def _patch_doc_piece_table(path: str, ctx: Context):
    """处理旧版 .doc：
      - 新内容不长于原文：在 piece table 里原地等长替换，完整保留格式；
      - 有变长：提取全文替换后写出 RTF（仍用 .doc 扩展名，Word/WPS 可直接打开，
        但会丢失表格/图片等复杂格式），并在提示信息中说明。
    返回 (替换数, 提示信息)。
    """
    try:
        import olefile
    except ImportError as exc:
        return 0, '缺少组件：%s' % exc
    if not olefile.isOleFile(path):
        return 0, '不是有效的复合文档'
    ole = olefile.OleFileIO(path)
    try:
        if 'WordDocument' not in [s[0] for s in ole.listdir()]:
            return 0, '缺少 WordDocument 流'
        word = bytearray(ole.openstream('WordDocument').read())
        fc_clx, lcb_clx, table_name, _ccp = _doc_parse_fib(bytes(word))
        names = [s[0] for s in ole.listdir()]
        if table_name not in names:
            return 0, '缺少 %s 流' % table_name
        table = ole.openstream(table_name).read()
    finally:
        ole.close()

    pieces = _doc_parse_clx(table[fc_clx:fc_clx + lcb_clx])
    if not pieces:
        return 0, '无法解析 piece table'

    total = 0
    need_word = False
    new_texts = []
    # 先探测是否所有替换都能严格等长完成；任何长度变化都交给 Word 保格式处理
    for (cp0, cp1, fc, compressed, prm) in pieces:
        nchars = cp1 - cp0
        unit = 1 if compressed else 2
        raw = bytes(word[fc:fc + nchars * unit])
        text = _doc_decode_piece(raw, compressed)
        new_text, n = ctx.apply(text)
        if n:
            new_text = ctx.restore(new_text, escape=False)
            total += n
            if len(_doc_encode_piece(new_text, compressed)) != len(raw):
                need_word = True   # 变长或变短都不能原地写回
        new_texts.append((text, new_text, raw, compressed, fc))

    if not total:
        return 0, ''

    if need_word:
        # 长度变化（变长/变短）：用本机 Word 保格式替换，完整保留表格与排版
        try:
            import worddoc
            if worddoc.is_available():
                # 探测阶段未写盘，path 仍是原件，交给 Word 处理
                n, actual = worddoc.replace_in_doc(path, ctx.rules, ctx.case_sensitive)
                if actual and os.path.abspath(actual) != os.path.abspath(path):
                    ctx.final_path = actual
                    ctx.notes.append('目标文件被占用，已另存为 %s' % os.path.basename(actual))
                # 新版 worddoc 会在 WPS「假成功」时自动降级并写入 last_note，
                # 必须采纳它，否则界面会错报「已用 Word 保格式完成」。
                note = getattr(worddoc, 'last_note', '') or \
                    '替换内容长度有变化，已用 Word 保格式完成，表格与排版完整保留'
                return n or total, note
        except Exception as exc:
            note_word = 'Word 保格式替换失败：%s；' % exc
        else:
            note_word = '未检测到可用的 Word；'
        note_word = locals().get('note_word', '')
        # 兜底：整篇按 RTF 输出（仅在无 Word 时）
        full = ''.join(nt for _old, nt, _raw, _c, _fc in new_texts)
        with open(path, 'wb') as f:
            f.write(_build_rtf(full))
        return total, (note_word if 'note_word' in locals() else '') + \
            '替换内容长度有变化，已转为RTF格式(仍为.doc扩展名，表格图片等复杂格式可能丢失)'

    # 全部等长：原地写回，完整保留原格式
    for old, new, raw, compressed, fc in new_texts:
        if old == new:
            continue
        enc = _doc_encode_piece(new, compressed)
        pad_unit = b' ' if compressed else b' \x00'
        pad = (pad_unit * ((len(raw) - len(enc)) // len(pad_unit) + 1))[:len(raw) - len(enc)]
        word[fc:fc + len(raw)] = enc + pad
    ole = olefile.OleFileIO(path, write_mode=True)
    try:
        ole.write_stream('WordDocument', bytes(word))
    finally:
        ole.close()
    return total, ''


def _patch_ole_streams(path: str, ctx: Context):
    """扫描 OLE 复合文档的各个流，返回 (是否改动, 替换数, 跳过数, 错误)。"""
    try:
        import olefile
    except ImportError:
        return False, 0, 0, '缺少 olefile 组件'
    if not olefile.isOleFile(path):
        return False, 0, 0, '不是有效的复合文档'
    changed_all, total, skipped = False, 0, 0
    ole = olefile.OleFileIO(path, write_mode=True)
    try:
        for stream in ole.listdir():
            name = '\\'.join(stream)
            low = name.lower()
            # Data 流常含嵌入图片/压缩对象，等长字节替换极易误伤，默认跳过
            if not any(k in low for k in ('worddocument', '1table', '0table',
                                          'workbook', 'book')):
                continue
            try:
                data = ole.openstream(stream).read()
            except Exception:
                continue
            patched, n, sk = patch_binary(data, ctx)
            if n:
                ole.write_stream(stream, patched)
                changed_all = True
                total += n
                ctx.total += n
                skipped += sk
    except Exception as exc:
        return changed_all, total, skipped, str(exc)
    finally:
        ole.close()
    return changed_all, total, skipped, ''


def _patch_rtf(path: str, ctx: Context):
    """RTF 文件按原始字节替换（常见于改名为 .doc 的 RTF）。"""
    with open(path, 'rb') as f:
        data = f.read()
    patched, n, sk = patch_binary(data, ctx)
    if n:
        with open(path, 'wb') as f:
            f.write(patched)
    return n, sk


def process_legacy(src: str, dst: str, ctx: Context):
    """处理旧版 doc/xls；优先原字节等长替换，xls 超长时回退为重建。"""
    if _is_ooxml(src):
        return process_ooxml(src, dst, ctx)
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    with open(dst, 'rb') as f:
        head = f.read(8)
    if head.startswith(b'{\\rtf'):
        n, skipped = _patch_rtf(dst, ctx)
        return n
    ext = os.path.splitext(src)[1].lower()
    if ext == '.doc':
        # .doc 用 piece table 替换，支持新内容比原文长
        total, note = _patch_doc_piece_table(dst, ctx)
        if note:
            ctx.notes.append(note)
        return total
    changed, total, skipped, err = _patch_ole_streams(dst, ctx)
    if err and not changed:
        raise RuntimeError(err)
    if skipped and os.path.splitext(src)[1].lower() == '.xls':
        # _patch_ole_streams 已经把 n 累加进 ctx.total，_rebuild_xls 内部
        # ctx.apply 还会再加一次。重建成功后强制以「重建实际替换数」为准，
        # 否则界面会出现「替换数翻倍」的虚报。
        base_total = ctx.total - total
        try:
            rebuilt = _rebuild_xls(src, dst, ctx)
            ctx.total = base_total + rebuilt
            total = rebuilt
            skipped = 0
        except Exception:
            ctx.total = base_total + total   # 重建失败，保留原等长替换结果
    return total


def _rebuild_xls(src: str, dst: str, ctx: Context):
    """当新内容比原文长、无法原地替换时，用 xlrd/xlwt 重建 xls。"""
    import xlrd
    import xlwt
    book = xlrd.open_workbook(src, formatting_info=False)
    out = xlwt.Workbook(encoding='utf-8')
    total = 0
    for sheet in book.sheets():
        ws = out.add_sheet(sheet.name)
        for r in range(sheet.nrows):
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                value = cell.value
                if cell.ctype in (xlrd.XL_CELL_TEXT, xlrd.XL_CELL_FORMULA):
                    new, n = ctx.apply(str(value))
                    new = ctx.restore(new, escape=False)
                    total += n
                    value = new
                if cell.ctype == xlrd.XL_CELL_FORMULA:
                    try:
                        ws.write_formula(r, c, value)
                    except Exception:
                        ws.write(r, c, value)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        ws.write(r, c, xlrd.xldate_as_datetime(value, book.datemode))
                    except Exception:
                        ws.write(r, c, value)
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    ws.write(r, c, bool(value))
                elif cell.ctype == xlrd.XL_CELL_EMPTY:
                    continue
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    ws.write(r, c, str(value))
                else:
                    ws.write(r, c, value)
    out.save(dst)
    return total


def _is_locked(path: str) -> bool:
    """目标文件是否被其它程序占用（如 Word/WPS 正打开着）。"""
    if not os.path.exists(path):
        return False
    try:
        with open(path, 'r+b'):
            return False
    except OSError:
        return True


def resolve_output_path(folder: str, stem: str, ext: str, exclude: str | None = None):
    """按用户输入的名字生成输出路径；名字里带 / 或 \\ 时按子文件夹生成，重名或被占用加 (1)。"""
    parts = [p.strip() for p in re.split(r'[\\/]+', stem) if p.strip()]
    leaf = parts[-1] if parts else (stem.strip() or '未命名')
    target_dir = os.path.join(folder, *parts[:-1]) if len(parts) > 1 else folder
    os.makedirs(target_dir, exist_ok=True)
    skip = os.path.abspath(exclude) if exclude else ''
    candidate = os.path.join(target_dir, leaf + ext)
    k = 0
    # 已存在（且非源文件本身）或被其它程序占用时，换下一个序号，避免 Permission denied
    while (os.path.exists(candidate) and os.path.abspath(candidate) != skip) or _is_locked(candidate):
        k += 1
        candidate = os.path.join(target_dir, '%s(%d)%s' % (leaf, k, ext))
    return candidate


def apply_to_name(stem: str, ctx: Context):
    text, n = ctx.apply(stem)
    text = ctx.restore(text, escape=False)
    # 保留路径分隔符（用户可用它指定子文件夹），只去掉 Windows 文件名非法字符
    parts = []
    for p in re.split(r'[\\/]+', text):
        p = INVALID_NAME_RE.sub('_', p).strip().rstrip('. ')
        if p.upper() in RESERVED_NAMES:
            p = '_' + p
        if p:
            parts.append(p)
    text = '/'.join(parts)
    return (text or stem), n


def process_file(path: str, rules, save_as: bool = False, rename: bool = False,
                 output_dir: str | None = None, rel_path: str | None = None,
                 case_sensitive: bool = False):
    """处理单个文件，返回 (替换数, 输出路径, 提示信息)。

    rel_path: 文件相对拖入文件夹根目录的路径（含根目录名）；另存时按此层级原样生成文件夹。
    case_sensitive: True 时英文严格区分大小写；False 时大小写形态自动适配。
    """
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED and ext not in LEGACY:
        raise ValueError('不支持的文件类型：%s' % (ext or '无扩展名'))
    ctx = Context(rules, case_sensitive)
    before = ctx.total

    # 拆分来源文件夹层级与文件名：拖入文件夹时 rel_path 形如 "根目录/子文件夹/文件.docx"
    rel_norm = (rel_path or '').replace('\\', '/').strip('/')
    rel_parts = [p for p in rel_norm.split('/') if p and p not in ('.', '..')]
    leaf = rel_parts[-1] if rel_parts else os.path.basename(path)
    keep_dirs = rel_parts[:-1] if rel_parts else []
    stem, stem_ext = os.path.splitext(leaf)
    if stem_ext:
        ext = stem_ext.lower()

    name_note = ''
    extra_dirs = []
    if rename:
        new_stem, rn = apply_to_name(stem, ctx)
        if rn:
            parts = [p for p in new_stem.replace('\\', '/').split('/') if p]
            stem = parts[-1]
            extra_dirs = parts[:-1]
            name_note = '文件名已替换'

    if save_as:
        base = os.path.abspath(output_dir) if output_dir else os.path.dirname(os.path.abspath(path))
        folder = os.path.join(base, *keep_dirs, *extra_dirs)
    else:
        # 直接改原文件：只应用替换规则里指定的子文件夹，不重复叠加来源层级
        folder = os.path.join(os.path.dirname(os.path.abspath(path)), *extra_dirs)

    os.makedirs(folder, exist_ok=True)
    if save_as:
        dst = resolve_output_path(folder, stem, ext)
        work_path = dst
    else:
        work_path = path
        dst = resolve_output_path(folder, stem, ext, exclude=path) if (rename or extra_dirs) else path

    if ext in SUPPORTED or _is_ooxml(path):
        n = process_ooxml(path, work_path, ctx)
    else:
        n = process_legacy(path, work_path, ctx)

    if os.path.abspath(dst) != os.path.abspath(work_path):
        os.replace(work_path, dst)
    if ctx.notes:
        name_note = '；'.join([x for x in [name_note] + ctx.notes if x])
    return ctx.total - before, ctx.final_path or dst, name_note



# ------------------------------- 撤销 ---------------------------------------
# 设计要点：
#   * 每个文件在【处理前】就流式备份到磁盘（不占内存），因此即使处理中途异常、
#     原地替换写坏、或 Word COM 回退成 RTF，都能完整还原。
#   * 一次运行 = 一条记录；最多保留 UNDO_MAX 条，可连续点「撤销」逐步回退。
#   * manifest 落在用户目录，关闭软件再打开仍能撤销上一次。
#   * 另存模式：只删除【本次明确生成】的文件，绝不碰原文件，也不递归删目录。
#   * 某文件被 WPS 占用导致还原失败时：不弹错、不中断，保留该条记录，
#     提示用户关掉 WPS 再点一次撤销即可。

UNDO_BASE = os.path.join(os.path.expanduser('~'), '.docbatch_undo')
UNDO_MANIFEST = os.path.join(UNDO_BASE, 'undo.json')
UNDO_MAX = 10


def _undo_load():
    try:
        with open(UNDO_MANIFEST, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _undo_save(records):
    os.makedirs(UNDO_BASE, exist_ok=True)
    tmp = UNDO_MANIFEST + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    os.replace(tmp, UNDO_MANIFEST)


def has_undo() -> bool:
    """是否还有可撤销的运行（供界面决定按钮可用性）。"""
    return bool(_undo_load())


def undo_depth() -> int:
    return len(_undo_load())


def undo_summary() -> str:
    """最近一次运行的可读描述，用于确认框。"""
    recs = _undo_load()
    if not recs:
        return ''
    r = recs[-1]
    return '%s · %d 个文件 · %s' % (
        r.get('time', '上一次'), len(r.get('entries', [])),
        '另存' if r.get('mode') == 'saveas' else '原地替换')


class UndoSession:
    """一次替换运行的备份会话。用 with 或手动 commit/abort 均可。"""

    def __init__(self, mode: str = 'inplace', rule_count: int = 0):
        os.makedirs(UNDO_BASE, exist_ok=True)
        self.dir = tempfile.mkdtemp(prefix='run_', dir=UNDO_BASE)
        self.mode = mode
        self.rule_count = rule_count
        self.time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.entries = []
        self._committed = False

    def backup(self, path: str) -> str:
        """处理前复制原始字节；文件名带序号避免同名覆盖。"""
        safe = INVALID_NAME_RE.sub('_', os.path.basename(path))[:80]
        dst = os.path.join(self.dir, '%04d_%s' % (len(self.entries), safe))
        shutil.copy2(path, dst)
        return dst

    def add(self, src: str, backup: str, produced, mode: str):
        self.entries.append({
            'src': os.path.abspath(src),
            'backup': os.path.abspath(backup),
            'produced': [os.path.abspath(x) for x in produced if x],
            'mode': mode,
        })

    def commit(self):
        """写入 manifest；裁掉超出的旧记录并清理其备份目录。"""
        if self._committed:
            return
        if not self.entries:
            self.abort()
            return
        records = _undo_load()
        records.append({
            'time': self.time,
            'mode': self.mode,
            'rule_count': self.rule_count,
            'dir': self.dir,
            'entries': self.entries,
        })
        dropped = records[:-UNDO_MAX] if len(records) > UNDO_MAX else []
        records = records[-UNDO_MAX:]
        _undo_save(records)
        for old in dropped:
            shutil.rmtree(old.get('dir', ''), ignore_errors=True)
        self._committed = True

    def abort(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def _safe_remove(path: str) -> bool:
    """只删普通文件；目录、软链接、缺失一律跳过，绝不递归。"""
    try:
        if os.path.isfile(path) and not os.path.islink(path):
            os.remove(path)
            return True
    except OSError:
        return False
    return False


def undo_last():
    """撤销最近一次运行，返回 (成功数, 失败数, 消息列表)。

    全部成功才弹出该条记录；有失败则保留记录，允许用户处理后重试。
    """
    records = _undo_load()
    if not records:
        return 0, 0, ['没有可撤销的操作。']
    rec = records[-1]
    entries = rec.get('entries', [])
    ok = fail = 0
    msgs = []
    for e in entries:
        src, backup = e.get('src', ''), e.get('backup', '')
        produced = e.get('produced', [])
        mode = e.get('mode', 'inplace')
        name = os.path.basename(src) or src
        try:
            if mode == 'inplace':
                # 先删掉本次改名/占用另存生成的新文件，再把备份写回原路径
                for q in produced:
                    if os.path.abspath(q) != os.path.abspath(src):
                        _safe_remove(q)
                if not os.path.isfile(backup):
                    raise OSError('备份文件已丢失：%s' % backup)
                shutil.copy2(backup, src)
                msgs.append('✔ 已还原 %s' % name)
            else:
                # 另存：原文件本来就一个字节没动，只清理本次产物
                for q in produced:
                    _safe_remove(q)
                msgs.append('✔ 已移除另存产物 %s' % name)
            ok += 1
        except Exception as exc:
            fail += 1
            msgs.append('✘ %s 还原失败：%s（文件可能被 WPS/Excel 占用，关掉后重试）'
                        % (name, exc))
    if fail == 0:
        records.pop()
        _undo_save(records)
        shutil.rmtree(rec.get('dir', ''), ignore_errors=True)
        msgs.append('已撤销 %s 的操作，共 %d 个文件。' % (rec.get('time', '上一次'), ok))
        if records:
            msgs.append('还有 %d 次更早的操作可继续撤销。' % len(records))
    else:
        msgs.append('有 %d 个文件未能还原，本次记录已保留，可处理后再次点「撤销」。' % fail)
    return ok, fail, msgs


def clear_undo():
    """清空全部撤销记录与备份。"""
    records = _undo_load()
    _undo_save([])
    for r in records:
        shutil.rmtree(r.get('dir', ''), ignore_errors=True)



def selftest():
    """内置自检：覆盖跨 run、实体转义、链式规则、日期、文件命名等修复点。"""
    import datetime as _dt
    lines, ok = [], True

    def check(name, cond, detail=''):
        nonlocal ok
        ok = ok and bool(cond)
        lines.append('%s %s%s' % ('PASS' if cond else 'FAIL', name,
                                  ('  ' + detail) if not cond else ''))

    head = '<?xml version="1.0" encoding="UTF-8"?>'
    ns = ' xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    x = (head + '<w:document' + ns + '><w:p><w:r><w:t>ABC</w:t></w:r>'
         '<w:r><w:t>DEF</w:t></w:r></w:p></w:document>').encode()
    c = Context([('CD', 'X')])
    out, n = process_xml(x, c)
    check('跨 run 替换 CD->X', b'<w:t>ABX</w:t>' in out and b'<w:t>EF</w:t>' in out,
          repr(out[:200]))
    check('跨 run 命中计数', n == 1, str(n))

    x2 = (head + '<w:document' + ns +
          '><w:p><w:r><w:t>A &amp; B</w:t></w:r></w:p></w:document>').encode()
    out2, n2 = process_xml(x2, Context([('A & B', 'X&Y<Z>')]))
    check('实体解码 + 新内容转义', b'X&amp;Y&lt;Z&gt;' in out2, repr(out2[:200]))
    check('转义命中计数', n2 == 1, str(n2))

    # 修复点：同一节点里既有命中规则又有 &amp;，不得整份放弃
    x2b = (head + '<w:document' + ns +
           '><w:p><w:r><w:t>合同 &amp; 附件</w:t></w:r></w:p></w:document>').encode()
    c2b = Context([('合同', '协议')])
    out2b, n2b = process_xml(x2b, c2b)
    check('含 &amp; 的节点仍能替换', '协议 &amp; 附件'.encode('utf-8') in out2b, repr(out2b[-120:]))
    check('含 &amp; 节点计数不虚报', n2b == 1 and c2b.total == 1,
          'n=%d total=%d' % (n2b, c2b.total))

    # 修复点：占位符不含数字，多条含数字规则不会互相打碎
    c3 = Context([('A', 'X'), ('0', 'Z')])
    t3, n3 = c3.apply('A0')
    t3 = c3.restore(t3, escape=False)
    check('多规则无连锁替换（含数字）', t3 == 'XZ' and n3 == 2, repr(t3) + ' n=' + str(n3))
    x3b = (head + '<w:document' + ns +
           '><w:p><w:r><w:t>A</w:t></w:r><w:r><w:t>0</w:t></w:r></w:p></w:document>').encode()
    out3b, n3b = process_xml(x3b, Context([('A', 'X'), ('0', 'Z')]))
    check('跨 run 链式规则不被占位符破坏', b'>X<' in out3b and b'>Z<' in out3b
          and n3b == 2, repr(out3b[-140:]) + ' n=' + str(n3b))

    c4 = Context([('aaa', 'x')])
    t4, _ = c4.apply('AAA')
    check('大小写自动适配', any(PH_BMP_BASE <= ord(ch) < PH_BMP_BASE + 0xFF for ch in t4),
          repr(t4))

    t5, rn = apply_to_name('关于温州龙湾辛祥村二搬迁的通知', Context([('温州龙湾辛祥村二搬迁', '1111')]))
    check('文件名替换', t5 == '关于1111的通知', t5)
    t5b, _ = apply_to_name('AAAA', Context([('AAAA', 'A*B?C')]))
    check('文件名非法字符已清理', '*' not in t5b and '?' not in t5b, t5b)

    # 修复点：Excel 日期格式
    dt = _dt.datetime(2026, 8, 15, 14, 37, 9)
    check('h:mm 的 mm 是分钟', _format_excel_date(dt, 'h:mm') == '14:37',
          _format_excel_date(dt, 'h:mm'))
    check('h:mm AM/PM 不把 M 当月份', _format_excel_date(dt, 'h:mm AM/PM') == '2:37 PM',
          _format_excel_date(dt, 'h:mm AM/PM'))
    check('中文日期格式', _format_excel_date(dt, 'yyyy"年"mm"月"dd"日"') == '2026年08月15日',
          _format_excel_date(dt, 'yyyy"年"mm"月"dd"日"'))
    check('1900 日期系统 serial 1', _serial_to_datetime('1') == _dt.datetime(1900, 1, 1),
          str(_serial_to_datetime('1')))
    check('1900 虚构闰日 serial 60 不编造日期', _serial_to_datetime('60') is None,
          str(_serial_to_datetime('60')))
    check('1904 日期系统', _serial_to_datetime('0', True) == _dt.datetime(1904, 1, 1),
          str(_serial_to_datetime('0', True)))

    # 修复点：数值单元格精确匹配，1111 不得误伤 11110
    c7 = Context([('1111', '9999')])
    t7, n7 = c7.apply_exact('11110')
    check('数值单元格不误伤 11110', n7 == 0 and t7 == '11110', repr(t7))
    t7b, n7b = c7.apply_exact('1111')
    check('数值单元格精确命中', n7b == 1 and c7.restore(t7b, escape=False) == '9999',
          repr(t7b))

    # 修复点：嵌套段落不被截断、部件覆盖
    nested = ('<w:p><w:r><w:t>AAA</w:t></w:r><w:txbxContent>'
              '<w:p><w:r><w:t>BBB</w:t></w:r></w:p></w:txbxContent>'
              '<w:r><w:t>CCC</w:t></w:r></w:p>')
    spans = _p_block_spans(nested)
    check('嵌套 <w:p> 栈式配对', len(spans) == 1 and 'CCC' in nested[spans[0][0]:spans[0][1]],
          str(spans))
    check('workbook.xml 纳入处理', _should_process_part('xl/workbook.xml'))
    check('styles.xml 保持排除', not _should_process_part('xl/styles.xml'))
    check('rels 保持排除', not _should_process_part('word/_rels/document.xml.rels'))

    # 修复点：二进制流不被短规则误伤
    blob = bytes(range(256)) * 4
    patched, nb, _sk = patch_binary(blob, Context([('AB', 'XX')]))
    check('二进制流不误伤', nb == 0 and patched == blob, '命中 %d 处' % nb)

    # 新增：区分大小写开关
    c8 = Context([('abc', 'X')], case_sensitive=True)
    t8, n8 = c8.apply('ABC')
    check('区分大小写时 ABC 不命中', n8 == 0 and t8 == 'ABC', repr(t8))
    t8b, n8b = c8.apply('abc')
    check('区分大小写时 abc 命中', n8b == 1, repr(t8b))

    # 新增：撤销机制（原地 / 另存 / 多步 / 不误删）
    import shutil as _sh
    global UNDO_BASE, UNDO_MANIFEST
    _tmp = tempfile.mkdtemp(prefix='selftest_undo_')
    # 隔离：自检绝不写用户真实的撤销栈
    _real_base, _real_manifest = UNDO_BASE, UNDO_MANIFEST
    UNDO_BASE, UNDO_MANIFEST = _tmp, os.path.join(_tmp, 'undo.json')
    try:
        _p = os.path.join(_tmp, 'u.docx')
        _x = (head + '<w:document' + ns +
              '><w:p><w:r><w:t>AAAA</w:t></w:r></w:p></w:document>').encode()
        with zipfile.ZipFile(_p, 'w') as _z:
            _z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')
            _z.writestr('word/document.xml', _x)
        _before_bytes = pathlib.Path(_p).read_bytes()
        _s = UndoSession('inplace', 1)
        _bk = _s.backup(_p)
        _n, _dst, _ = process_file(_p, [('AAAA', 'BBBB')])
        _s.add(_p, _bk, [_dst] if os.path.abspath(_dst) != os.path.abspath(_p) else [],
               'inplace')
        _s.commit()
        check('撤销记录已落盘', has_undo())
        _ok, _fail, _msg = undo_last()
        check('原地替换可完整还原',
              _ok == 1 and _fail == 0 and pathlib.Path(_p).read_bytes() == _before_bytes,
              str(_msg))
        check('撤销后记录已弹出', not has_undo())
    finally:
        UNDO_BASE, UNDO_MANIFEST = _real_base, _real_manifest
        _sh.rmtree(_tmp, ignore_errors=True)

    # 本轮集成：新版 worddoc 的 WPS 降级提示必须被 core 采纳
    import inspect as _inspect
    _src = _inspect.getsource(_patch_doc_piece_table)
    check('WPS 降级提示采纳 worddoc.last_note',
          "getattr(worddoc, 'last_note'" in _src, 'core 未读 last_note')

    # 修复点：XML 声明 encoding 与实际写回编码一致
    decl = '<?xml version="1.0" encoding="GBK" standalone="yes"?>'
    x6 = (decl + '<w:document' + ns +
          '><w:p><w:r><w:t>AAA</w:t></w:r></w:p></w:document>').encode('utf-8')
    out6, _ = process_xml(x6, Context([('AAA', 'BBB')]))
    check('声明 encoding 与写回一致',
          b'encoding="utf-8"' in out6 and b'BBB' in out6, repr(out6[:100]))

    return lines, ok


if __name__ == '__main__':
    for line in selftest()[0]:
        print(line)
