"""替换规则表（.xlsx）的读取、校验与模板生成。

主格式（横表头 × 竖方案，打开即可按示例填写）：
    工作表「替换规则」第 4 行为表头，第 5 行起每行一个方案：
        方案名↓/原内容→ | AAAA | BBBB | CCCC | ... | 适用范围（可选） | 说明（忽略）
        模板1           | 甲公司 | 李四 | ...  | ... | 两者            |
        模板2           | 乙公司 | 王五 | ...  | ... | 两者            |
    - 第一行（表头行）从左到右全是模板里的「原内容」；要替换几处就加几列。
    - 第一列（A 列）从上到下是「方案名」；一行 = 一个输出文件夹，要生成几套就加几行。
    - 交叉格 = 这一行方案把这一列原文替换成什么；留空 = 该方案不改这处原文。
    - 同一行所有非空替换一起作用到同一个输出文件夹，按列从左到右依次执行。
    - 预置了方案名但交叉格全空的行会被自动跳过，不生成空文件夹。
    - 「适用范围」可选：两者（默认） / 文件名 / 内容；「说明」列软件忽略。

兼容格式（旧版矩阵式：一行一处原文、一列一个方案；旧版纵向表：每行一条规则）：
    原内容 | 方案A | 方案B | ...              以及  方案名 | 原内容 | 替换为 | 适用范围
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path

import doc_engine

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

DATA_SHEET = "替换规则"
HELP_SHEET = "填写说明"

HEADER_ALIASES = {
    "scheme": ("方案名", "方案名称", "方案", "方案编号", "scheme", "plan"),
    "old": ("原内容", "原文", "查找内容", "原文本", "被替换内容", "old", "find"),
    "new": ("替换为", "替换后", "替换后的内容", "新内容", "目标内容", "new", "replace"),
    "scope": ("适用范围", "范围", "作用范围", "应用范围", "scope"),
}

SCOPE_BOTH = "两者"
SCOPE_NAME = "文件名"
SCOPE_CONTENT = "内容"

_SCOPE_MAP = {
    "": SCOPE_BOTH,
    "两者": SCOPE_BOTH,
    "全部": SCOPE_BOTH,
    "文件名和内容": SCOPE_BOTH,
    "文件名+内容": SCOPE_BOTH,
    "文件名/内容": SCOPE_BOTH,
    "名称和内容": SCOPE_BOTH,
    "both": SCOPE_BOTH,
    "all": SCOPE_BOTH,
    "文件名": SCOPE_NAME,
    "仅文件名": SCOPE_NAME,
    "名称": SCOPE_NAME,
    "name": SCOPE_NAME,
    "filename": SCOPE_NAME,
    "内容": SCOPE_CONTENT,
    "仅内容": SCOPE_CONTENT,
    "正文": SCOPE_CONTENT,
    "文件内容": SCOPE_CONTENT,
    "content": SCOPE_CONTENT,
}

INVALID_CHARS_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class RuleError(ValueError):
    """规则表读取或格式错误，面向用户给出清晰提示。"""


@dataclass
class Rule:
    old: str
    new: str
    scope: str = SCOPE_BOTH
    row: int = 0
    old_aliases: tuple[str, ...] = ()

    def affects_name(self, replace_name: bool = True) -> bool:
        return replace_name and self.scope in (SCOPE_BOTH, SCOPE_NAME)

    def affects_content(self, replace_content: bool = True) -> bool:
        return replace_content and self.scope in (SCOPE_BOTH, SCOPE_CONTENT)


@dataclass
class Scheme:
    index: int
    name: str
    folder_name: str
    rules: list[Rule] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.name or f"方案{self.index}"


def sanitize_name(text: str, max_len: int = 60, default: str = "未命名") -> str:
    """清理 Windows 文件名/文件夹名中的非法字符。"""
    cleaned = INVALID_CHARS_RE.sub("_", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip().rstrip(". ")
    if cleaned.upper() in RESERVED_NAMES:
        cleaned = "_" + cleaned
    if not cleaned:
        return default
    return cleaned[:max_len].rstrip(". ") or default


def _norm_header(value) -> str:
    # 去掉表头中的括号提示，如「适用范围（选填）」→「适用范围」
    text = re.sub(r"[（(][^）)]*[）)]", "", str(value or ""))
    return re.sub(r"\s+", "", text).strip().lower()


IGNORE_HEADER_KEYWORDS = ("说明", "备注", "注释", "note", "remark", "memo")


def _is_ignore_header(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in IGNORE_HEADER_KEYWORDS)


def _find_header(ws) -> tuple[int, dict[str, int]]:
    """在前 10 行内定位表头，返回 (表头行号, 字段->列号)。

    识别三种格式：
      横表头（主格式）：左上角是「方案名↓/原内容→」之类，右侧全是原内容
      旧矩阵式：包含「原内容」列，右侧有若干方案列（无「替换为」列）
      旧纵向式：包含「原内容」和「替换为」列
    """
    for row_no in range(1, min(10, ws.max_row or 1) + 1):
        row = next(ws.iter_rows(min_row=row_no, max_row=row_no))
        mapping: dict[str, int] = {}
        right_non_empty = 0
        for col, cell in enumerate(row, 1):
            text = _norm_header(cell.value)
            if not text:
                continue
            if col > 1:
                right_non_empty += 1
            # 左上角表头形如「方案名↓/原内容→」；用长度限制避免把顶部口诀行误判为表头
            if len(text) <= 20 and "方案" in text and ("原内容" in text or "原文" in text or "查找" in text):
                mapping["corner"] = col
                continue
            if "ignore" not in mapping and _is_ignore_header(text):
                mapping["ignore"] = col
                continue
            for key, aliases in HEADER_ALIASES.items():
                if key not in mapping and text in {_norm_header(a) for a in aliases}:
                    mapping[key] = col
        if "corner" in mapping:
            return row_no, mapping
        # 手写横表头兜底：A 列写「方案名」，右侧直接列各处原文（≥2 列）
        if "scheme" in mapping and "old" not in mapping and "new" not in mapping and right_non_empty >= 2:
            mapping["corner"] = mapping["scheme"]
            return row_no, mapping
        if "old" in mapping:
            return row_no, mapping
    return 0, {}


def _looks_like_date_format(fmt: str) -> bool:
    """粗判 Excel 自定义格式是否为日期格式（如 yyyy"年"m"月"）。"""
    head = re.sub(r'"[^"]*"', "", (fmt or "").split(";")[0])
    return bool(re.search(r"[ymdhsYMDHS]", head))


def _text_value(cell, *, keep_space: bool = False) -> str:
    """按「用户看到的样子」读取单元格，避免日期被读成 46357 这类序列号。

    keep_space=True 用于替换值（交叉格）：用户输入空格就是要替换成空格，
    不能 strip 掉，否则「填一个空格清空原文」会被当成空单元格直接跳过。
    """
    val = cell.value
    if val is None:
        return ""
    fmt = getattr(cell, "number_format", "") or ""
    if isinstance(val, (datetime.datetime, datetime.date)):
        return doc_engine._format_excel_date(val, fmt)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        # read_only 模式下，带日期格式的单元格直接返回序列号（如 46357）
        if _looks_like_date_format(fmt):
            dt = doc_engine._serial_to_datetime(val)
            if dt is not None:
                return doc_engine._format_excel_date(dt, fmt)
        if isinstance(val, float) and val.is_integer():
            return str(int(val))
    text = str(val)
    return text if keep_space else text.strip()


def _date_aliases(cell) -> tuple[str, ...]:
    """WPS/Excel 把「2026年12月」存成 46357 且格式丢失时，补充常见日期写法用于兜底匹配。"""
    val = cell.value
    fmt = getattr(cell, "number_format", "") or ""
    if _looks_like_date_format(fmt):
        return ()  # 已按显示文本读取，无需别名
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        return ()
    if not (20000 <= val <= 80000):  # 约 1954~2119 年，避开手机号等长数字
        return ()
    dt = doc_engine._serial_to_datetime(val)
    if dt is None:
        return ()
    out: list[str] = []
    for code in ('yyyy"年"m"月"d"日"', 'yyyy"年"m"月"', "yyyy/m/d", "yyyy-m-d"):
        s = doc_engine._format_excel_date(dt, code)
        if s and s not in out:
            out.append(s)
    return tuple(out)


def _finalize_schemes(schemes: dict[tuple, Scheme], title: str) -> list[Scheme]:
    """按出现顺序编号并生成输出文件夹名。"""
    result = [s for s in schemes.values() if s.rules]
    if not result:
        raise RuleError(
            f"工作表「{title}」没有任何有效替换规则。\n"
            "请在方案行与原内容列的交叉格填写替换后的文字，"
            "或点击「生成规则表模板」参考示例。"
        )
    width = max(2, len(str(len(result))))
    for idx, scheme in enumerate(result, 1):
        scheme.index = idx
        safe = sanitize_name(scheme.name) if scheme.name else ""
        scheme.folder_name = f"{idx:0{width}d}_{safe}" if safe else f"{idx:0{width}d}"
    return result


def _parse_transposed_rules(ws, header_row: int, cols: dict[str, int]) -> list[Scheme]:
    """横表头式规则表：第一行横列各处原内容，第一列竖列方案名，交叉格填替换值。

    一行 = 一个输出文件夹；同一行所有非空交叉格按列从左到右依次执行。
    """
    corner_col = cols.get("corner") or cols.get("scheme") or 1
    scope_col = cols.get("scope")
    reserved = {v for v in cols.values() if v != corner_col}

    header_cells = next(ws.iter_rows(min_row=header_row, max_row=header_row))
    old_cols: list[tuple[int, str, tuple[str, ...]]] = []
    seen_old: dict[str, int] = {}
    ignore_cols: set[int] = set()
    for col, cell in enumerate(header_cells, 1):
        if col <= corner_col or col in reserved:
            continue
        old = _text_value(cell)
        if _is_ignore_header(old):
            ignore_cols.add(col)
            continue
        if not old:
            continue
        if old in seen_old:
            raise RuleError(
                f"工作表「{ws.title}」第 {header_row} 行：「原内容」重复填写了「{old}」"
                f"（{get_column_letter(seen_old[old])} 列与 {get_column_letter(col)} 列）。\n"
                "每一列请填一处不同的模板原文。"
            )
        seen_old[old] = col
        old_cols.append((col, old, _date_aliases(cell)))
    if not old_cols:
        raise RuleError(
            f"工作表「{ws.title}」第 {header_row} 行：表头右侧没有填写任何「原内容」。\n"
            "请从第 4 行第 2 列起，每列填一处模板原文，例如：111 | 张三。"
        )

    schemes: dict[tuple, Scheme] = {}
    for row_no, row in enumerate(ws.iter_rows(min_row=header_row + 1), header_row + 1):
        if not any(_text_value(cell, keep_space=True) for cell in row):
            continue  # 完全空白行
        name = _text_value(row[corner_col - 1]) if len(row) >= corner_col else ""
        raw_scope = _text_value(row[scope_col - 1]) if scope_col and len(row) >= scope_col else ""
        defined = {c for c, _, _ in old_cols} | reserved | ignore_cols
        for col, cell in enumerate(row, 1):
            if col <= corner_col or col in defined:
                continue
            if _text_value(cell, keep_space=True):
                raise RuleError(
                    f"工作表「{ws.title}」第 {row_no} 行：{get_column_letter(col)} 列填了替换内容，"
                    f"但第 {header_row} 行这一列没有填写「原内容」。\n"
                    "请先在表头行该列填模板里要被替换的原文，或清空这个交叉格。"
                )
        values = {
            col: (_text_value(row[col - 1], keep_space=True) if len(row) >= col else "")
            for col, _, _ in old_cols
        }
        if not any(values.values()):
            continue  # 预置了方案名但尚未填替换内容的行，自动跳过
        scope = _SCOPE_MAP.get(raw_scope.lower())
        if scope is None:
            raise RuleError(
                f"工作表「{ws.title}」第 {row_no} 行：「适用范围」的值「{raw_scope}」无法识别。\n"
                "只能填写：文件名 / 内容 / 两者（留空默认为「两者」）。"
            )
        rules = [
            Rule(old=old, new=values[col], scope=scope, row=row_no, old_aliases=aliases)
            for col, old, aliases in old_cols if values[col]
        ]
        schemes[("row", row_no)] = Scheme(0, name, "", rules)
    return _finalize_schemes(schemes, ws.title)


def _parse_matrix_rules(ws, header_row: int, cols: dict[str, int]) -> list[Scheme]:
    """矩阵式规则表：一行 = 一处原内容，一列 = 一个方案（输出文件夹）。

    表头中除「原内容」「适用范围」「方案名」及说明/备注列外，
    其余非空列名都视为一个方案列，列名即方案名。
    """
    header_cells = next(ws.iter_rows(min_row=header_row, max_row=header_row))
    reserved = set(cols.values())
    scheme_cols: list[tuple[int, str]] = []
    for col, cell in enumerate(header_cells, 1):
        if col in reserved:
            continue
        name = _text_value(cell)
        if not name or _is_ignore_header(name):
            continue
        scheme_cols.append((col, name))
    if not scheme_cols:
        raise RuleError(
            f"工作表「{ws.title}」第 {header_row} 行缺少方案列。\n"
            "请在「原内容」列右侧新增列，并把列名填成方案名（即输出文件夹名），"
            "例如：甲公司版 | 乙公司版 | 丙公司版。"
        )

    scope_col = cols.get("scope")
    schemes: dict[tuple, Scheme] = {}
    for row_no, row in enumerate(ws.iter_rows(min_row=header_row + 1), header_row + 1):
        raw_old = _text_value(row[cols["old"] - 1])
        old_aliases = _date_aliases(row[cols["old"] - 1])
        raw_scope = _text_value(row[scope_col - 1]) if scope_col else ""
        cell_values = {
            col: (_text_value(row[col - 1], keep_space=True) if len(row) >= col else "")
            for col, _ in scheme_cols
        }
        if not (raw_old or raw_scope or any(cell_values.values())):
            continue
        if not raw_old:
            raise RuleError(
                f"工作表「{ws.title}」第 {row_no} 行：「原内容」为空，"
                "但右侧方案列有替换内容。每行都必须先在「原内容」列填写模板原文。"
            )
        scope = _SCOPE_MAP.get(raw_scope.lower())
        if scope is None:
            raise RuleError(
                f"工作表「{ws.title}」第 {row_no} 行：「适用范围」的值「{raw_scope}」无法识别。\n"
                "只能填写：文件名 / 内容 / 两者（留空默认为「两者」）。"
            )
        for col, name in scheme_cols:
            new = cell_values[col]
            if not new:
                continue  # 留空 = 该方案不替换这一处原文
            key = ("col", col)
            if key not in schemes:
                schemes[key] = Scheme(0, name, "")
            schemes[key].rules.append(
                Rule(old=raw_old, new=new, scope=scope, row=row_no, old_aliases=old_aliases)
            )
    return _finalize_schemes(schemes, ws.title)


def parse_rules(path: str | Path) -> tuple[list[Scheme], str]:
    """读取规则表，返回 (方案列表, 使用的工作表名)。失败时抛 RuleError。"""
    path = Path(path)
    if not path.is_file():
        raise RuleError(f"找不到替换规则表：{path}")
    if path.suffix.lower() != ".xlsx":
        raise RuleError(f"替换规则表必须是 .xlsx 文件，当前是：{path.name}")
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:
        raise RuleError(f"无法打开规则表「{path.name}」，请确认文件未损坏且未被加密：{exc}") from exc

    try:
        sheet_names = list(wb.sheetnames)
        if not sheet_names:
            raise RuleError(f"规则表「{path.name}」没有任何工作表")

        ws = None
        if DATA_SHEET in sheet_names:
            ws = wb[DATA_SHEET]
        else:
            for name in sheet_names:
                _header_row, mapping = _find_header(wb[name])
                if "corner" in mapping or "old" in mapping:
                    ws = wb[name]
                    break
        if ws is None:
            raise RuleError(
                f"规则表「{path.name}」中未找到「{DATA_SHEET}」工作表，"
                f"也没有任何工作表包含「方案名↓/原内容→」或「原内容」表头。\n"
                f"现有工作表：{'、'.join(sheet_names)}。\n"
                "建议用软件里的「生成规则表模板」按钮重新创建一份，再按示例填写。"
            )

        header_row, cols = _find_header(ws)
        if not header_row:
            raise RuleError(
                f"工作表「{ws.title}」缺少可识别的表头。\n"
                "第 4 行应为：方案名↓/原内容→ | 原内容1 | 原内容2 | … | 适用范围（可选）"
            )

        # 主格式：横表头 × 竖方案（一行一个输出文件夹）
        if "corner" in cols:
            return _parse_transposed_rules(ws, header_row, cols), ws.title
        # 兼容旧矩阵式（一行一处原文、一列一个方案）；含「替换为」列则走旧版纵向格式
        if "new" not in cols:
            return _parse_matrix_rules(ws, header_row, cols), ws.title
        missing = [label for key, label in (("old", "原内容"), ("new", "替换为"))
                   if key not in cols]
        if missing:
            raise RuleError(
                f"工作表「{ws.title}」第 {header_row} 行缺少必填列：{'、'.join(missing)}。"
            )

        schemes: dict[tuple, Scheme] = {}
        last_explicit: tuple | None = None
        in_auto_group = False
        auto_group_id = 0
        scope_col = cols.get("scope")

        for offset, row in enumerate(ws.iter_rows(min_row=header_row + 1), header_row + 1):
            row_no = offset
            raw_name = _text_value(row[cols["scheme"] - 1]) if "scheme" in cols else ""
            raw_old = _text_value(row[cols["old"] - 1])
            old_aliases = _date_aliases(row[cols["old"] - 1])
            raw_new = _text_value(row[cols["new"] - 1], keep_space=True)
            raw_scope = _text_value(row[scope_col - 1]) if scope_col else ""

            # 完全空白行直接跳过
            if not (raw_name or raw_old or raw_new or raw_scope):
                continue
            if not raw_old and not raw_new:
                # 只填了方案名/适用范围的行：当作分组标题行，不产生规则
                if raw_name:
                    key = ("name", raw_name)
                    schemes.setdefault(key, Scheme(0, raw_name, ""))
                    last_explicit = key
                    in_auto_group = False
                continue
            if not raw_old:
                raise RuleError(
                    f"工作表「{ws.title}」第 {row_no} 行：「原内容」为空，但「替换为」有内容"
                    f"（{raw_new}）。每行替换规则都必须填写「原内容」。"
                )
            if not raw_new:
                raise RuleError(
                    f"工作表「{ws.title}」第 {row_no} 行：「替换为」为空。"
                    "如果要删除原文，请填写一个空格；否则请填写替换后的内容。"
                )
            scope = _SCOPE_MAP.get(raw_scope.lower())
            if scope is None:
                raise RuleError(
                    f"工作表「{ws.title}」第 {row_no} 行：「适用范围」的值「{raw_scope}」无法识别。\n"
                    "只能填写：文件名 / 内容 / 两者（留空默认为「两者」）。"
                )

            if raw_name:
                key = ("name", raw_name)
                last_explicit = key
                in_auto_group = False
            elif last_explicit is not None:
                key = last_explicit
            else:
                if not in_auto_group:
                    auto_group_id += 1
                    in_auto_group = True
                key = ("auto", auto_group_id)

            if key not in schemes:
                schemes[key] = Scheme(0, "" if key[0] == "auto" else key[1], "")
            schemes[key].rules.append(
                Rule(old=raw_old, new=raw_new, scope=scope, row=row_no,
                     old_aliases=old_aliases)
            )

        return _finalize_schemes(schemes, ws.title), ws.title
    finally:
        wb.close()


EXAMPLE_SHEET = "填写示例"


OLD_PLACEHOLDERS = ("AAAA", "BBBB", "CCCC", "DDDD", "EEEE")
PRESET_SCHEMES = 20
OLD_RESERVED = 10
SCOPE_COL = OLD_RESERVED + 2   # L
NOTE_COL = OLD_RESERVED + 3    # M
LAST_COL = NOTE_COL


def make_rule_template(path: str | Path) -> Path:
    """生成「第一行横列原内容、第一列竖列方案」的 xlsx 模板（一行 = 一个输出文件夹）。

    - 第 4 行 B~F 预置 AAAA~EEEE 五处原内容占位，G~K 预留空白列；
    - A5 起预置「模板1、模板2……」共 20 行方案名，交叉格全部留空待填；
    - 未填任何替换内容的方案行会被解析器自动跳过，不生成空文件夹。
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = DATA_SHEET

    title_fill = PatternFill("solid", fgColor="1E3A8A")
    tip_fill = PatternFill("solid", fgColor="FEF3C7")
    tip2_fill = PatternFill("solid", fgColor="EFF6FF")
    header_fill = PatternFill("solid", fgColor="2563EB")
    corner_fill = PatternFill("solid", fgColor="475569")
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="微软雅黑", size=10, color="1F2937")
    note_font = Font(name="微软雅黑", size=10, color="6B7280")
    bold_font = Font(name="微软雅黑", size=10, bold=True, color="1E3A8A")
    # 方案行配色：同一行的方案名与交叉格同色系，直观体现「一行 = 一个文件夹」
    scheme_colors = [
        ("2563EB", "EFF6FF"),  # 蓝
        ("059669", "ECFDF5"),  # 绿
        ("D97706", "FFFBEB"),  # 琥珀
    ]
    thin = Side(style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # 预置 10 列空白原内容列（B~K），右侧 L/M 为可选辅助列；原内容列可继续往右无限加
    aux_fill = PatternFill("solid", fgColor="64748B")
    aux_row_fill = PatternFill("solid", fgColor="F1F5F9")

    # 顶部三行醒目填写口诀（表头在第 4 行，程序会自动定位）
    for r in (1, 2, 3):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=LAST_COL)
    ws["A1"] = "替换规则表 · 只填本页（第一行横着列原内容，第一列竖着列方案；一行 = 一个输出文件夹）"
    ws["A1"].fill = title_fill
    ws["A1"].font = Font(name="微软雅黑", size=13, bold=True, color="FFFFFF")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 34

    ws["A2"] = (
        "怎么填：第 4 行蓝色列逐列填一处「原内容」（已预置 AAAA～EEEE 5 列，G~K 预留 5 列空白；"
        "超过 10 条就在 L 列前插入新列） → A 列已预置「模板1、模板2…」 → 交叉格填这一套要替换成什么"
    )
    ws["A2"].fill = tip_fill
    ws["A2"].font = Font(name="微软雅黑", size=10, bold=True, color="92400E")
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[2].height = 30

    ws["A3"] = (
        "一行 = 一个输出文件夹（同一行所有替换一起生效）；要替换多少条原文就填多少列，"
        "要几套结果就在对应方案行填交叉格。交叉格全空的行自动跳过，不会生成空文件夹。"
    )
    ws["A3"].fill = tip2_fill
    ws["A3"].font = Font(name="微软雅黑", size=10, color="1E40AF")
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[3].height = 30

    ws.cell(row=4, column=1, value="方案名↓ / 原内容→").fill = corner_fill
    for col in range(2, OLD_RESERVED + 2):
        ws.cell(row=4, column=col).fill = header_fill
    # 预置 5 处原内容占位（AAAA~EEEE），G~K 留空供继续添加
    for col, text in enumerate(OLD_PLACEHOLDERS, 2):
        ws.cell(row=4, column=col, value=text)
    ws.cell(row=4, column=SCOPE_COL, value="适用范围（选填）").fill = aux_fill
    ws.cell(row=4, column=NOTE_COL, value="说明（可不填）").fill = aux_fill
    for col in range(1, LAST_COL + 1):
        cell = ws.cell(row=4, column=col)
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[4].height = 32

    ws["A4"].comment = Comment(
        "左上角表头，请勿改动文字。\n"
        "A5 起已预置「模板1、模板2……」共 20 个方案名，一行就是一个输出文件夹；"
        "不够继续往下填，没填替换内容的行会自动跳过。", "模板说明")
    ws["B4"].comment = Comment(
        "蓝色表头列全部用来填模板里的「原内容」（文件名和文件内部都会查找）。\n"
        "B~F 预置了 AAAA~EEEE 作占位，请改成你的真实原文；G~K 预留空白列；"
        "超过 10 条在 L 列前插入新列即可，数量不限；每列填一处不同原文。"
        "本列及所有交叉格已预设为文本格式，粘贴日期（如 2026年12月）或 18 位长编码"
        "不会被自动转成日期序列号或科学计数法。", "模板说明")
    ws.cell(row=4, column=SCOPE_COL).comment = Comment(
        "可选：填 文件名 / 内容 / 两者；留空等于「两者」，对本行所有替换生效。", "模板说明")
    ws.cell(row=4, column=NOTE_COL).comment = Comment("给你自己看的备注列，软件不会读取。", "模板说明")

    # 预置 20 个方案行（模板1~模板20），交叉格全部留空待填；按行配色方便看出「一行是一套」
    for r in range(5, 5 + PRESET_SCHEMES):
        row_fill = PatternFill("solid", fgColor=scheme_colors[(r - 5) % len(scheme_colors)][1])
        for c in range(1, LAST_COL + 1):
            cell = ws.cell(row=r, column=c)
            cell.fill = aux_row_fill if c >= SCOPE_COL else row_fill
            cell.font = body_font
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=(c == NOTE_COL))
        ws.cell(row=r, column=1, value=f"模板{r - 4}").font = bold_font
        ws.row_dimensions[r].height = 24

    # 额外空白可填行（超过 20 套继续往下填）
    for r in range(5 + PRESET_SCHEMES, 51):
        row_fill = PatternFill("solid", fgColor=scheme_colors[(r - 5) % len(scheme_colors)][1])
        for c in range(1, LAST_COL + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = body_font
            cell.border = border
            cell.fill = aux_row_fill if c >= SCOPE_COL else row_fill
        ws.row_dimensions[r].height = 22

    # 原内容表头与交叉格预设为「文本」格式，避免 WPS/Excel 把「2026年12月」自动转成日期序列号、
    # 把 18 位站点编码转成科学计数法
    for r in range(4, 1001):
        for c in range(2, SCOPE_COL):
            ws.cell(row=r, column=c).number_format = "@"

    ws.column_dimensions["A"].width = 24
    for col in range(2, SCOPE_COL):
        ws.column_dimensions[get_column_letter(col)].width = 18
    ws.column_dimensions[get_column_letter(SCOPE_COL)].width = 18
    ws.column_dimensions[get_column_letter(NOTE_COL)].width = 52
    ws.freeze_panes = "B5"

    dv = DataValidation(type="list", formula1='"两者,文件名,内容"', allow_blank=True)
    dv.error = "只能选择或填写：两者、文件名、内容"
    dv.errorTitle = "适用范围填写有误"
    dv.prompt = "留空默认为「两者」，对本行所有替换生效"
    dv.promptTitle = "适用范围"
    ws.add_data_validation(dv)
    dv.add(f"{get_column_letter(SCOPE_COL)}5:{get_column_letter(SCOPE_COL)}1000")

    # 第二页：对照示例（软件不读取本页）
    demo = wb.create_sheet(EXAMPLE_SHEET)
    demo.merge_cells("A1:E1")
    demo["A1"] = "填写示例（本页仅供对照，软件只读取「替换规则」工作表）"
    demo["A1"].fill = title_fill
    demo["A1"].font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
    demo["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    demo.row_dimensions[1].height = 32

    def demo_line(row: int, text: str, color: str = "1F2937", bold: bool = False, height: int = 24):
        demo.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
        c = demo.cell(row=row, column=1, value=text)
        c.font = Font(name="微软雅黑", size=10, bold=bold, color=color)
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        demo.row_dimensions[row].height = height

    demo_line(3, "场景：1 个模板文件，要生成 3 套不同结果，每套都要改多处不同原文（条数不限）。", "1E3A8A", True)
    demo_line(4, "① 模板：合同_AAAA.docx，内容是「客户：AAAA；负责人：BBBB」")
    demo_line(5, "② 在「替换规则」工作表里按下面这张表填（蓝色列填原内容，A 列填方案名）：", "1E3A8A", True)

    demo_headers = ["方案名↓ / 原内容→", "AAAA", "BBBB", "适用范围"]
    for col, title in enumerate(demo_headers, 1):
        c = demo.cell(row=6, column=col, value=title)
        c.fill = header_fill if 2 <= col <= 3 else corner_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border
    demo.row_dimensions[6].height = 28

    demo_examples = [
        ("模板1", "甲公司", "李四", "两者"),
        ("模板2", "乙公司", "王五", "两者"),
        ("模板3", "丙公司", "赵六", "两者"),
    ]
    for i, row_vals in enumerate(demo_examples):
        r = 7 + i
        fill = PatternFill("solid", fgColor=scheme_colors[i % len(scheme_colors)][1])
        for c, val in enumerate(row_vals, 1):
            cell = demo.cell(row=r, column=c, value=val)
            cell.font = bold_font if c == 1 else body_font
            cell.fill = fill
            cell.border = border
            cell.alignment = Alignment(vertical="center")
        demo.row_dimensions[r].height = 22

    demo_line(11, "③ 点「开始批量生成」后得到 3 个独立文件夹，原模板保持不变：", "1E3A8A", True)
    demo_line(12, "output/01_模板1/合同_甲公司.docx　→　客户：甲公司；负责人：李四")
    demo_line(13, "output/02_模板2/合同_乙公司.docx　→　客户：乙公司；负责人：王五")
    demo_line(14, "output/03_模板3/合同_丙公司.docx　→　客户：丙公司；负责人：赵六", height=28)
    demo_line(16, "常见问法对照：", "1E3A8A", True)
    demo_line(17, "问：模板里有 5 处、10 处甚至更多不同原文要替换？", bold=True)
    demo_line(18, "答：第 4 行每列填一处原文（已预置 AAAA～EEEE 和 G~K 空白列）；"
                  "超过 10 处在 L 列前插入新列继续填，数量不限。", height=30)
    demo_line(19, "问：同一个模板要生成很多套不一样的结果？", bold=True)
    demo_line(20, "答：A 列已预置「模板1～模板20」，在对应行填交叉格即可；不够继续往下加行，一行一个文件夹。", height=30)
    demo_line(21, "问：某个方案不想改其中某一处原文？", bold=True)
    demo_line(22, "答：那个交叉格留空即可，该方案会跳过这一处，其他方案不受影响。", height=30)
    demo_line(23, "问：只想改文件名，或者只想改文件内容？", bold=True)
    demo_line(24, "答：「适用范围」填「文件名」或「内容」；留空或填「两者」则文件名和内容都替换。", height=30)
    for col, width in enumerate((24, 20, 20, 18), 1):
        demo.column_dimensions[get_column_letter(col)].width = width

    # 第三页：详细说明
    help_ws = wb.create_sheet(HELP_SHEET)
    help_rows = [
        ("替换规则表 · 填写说明（先看第 1 条）", ""),
        ("★ 最重要的一句话",
         "第一行横着列各处「原内容」，第一列竖着列各「方案名」；一行 = 一个输出文件夹，"
         "同一行所有非空交叉格一起放进这一个文件夹。"),
        ("1. 只填第一个工作表「替换规则」", "第 4 行是表头，请勿删除 A4「方案名↓ / 原内容→」。B~F 预置 AAAA～EEEE 是原文占位，请改成你的真实原文；G~K 可继续填。"),
        ("2. 要替换很多条（10 条以上）不同原文怎么办",
         "第 4 行 B~K 共 10 列蓝色原内容列，逐列填一处模板原文；不够就在 L 列「适用范围」前插入新列继续填，"
         "条数不限；每列原文不能重复。"),
        ("3. 要生成多个不同结果怎么办", "A5~A24 已预置「模板1～模板20」，在哪一行填了交叉格，就生成对应的第几套结果；不够继续往下加行，行数不限。"),
        ("4. 没填替换内容的模板行会怎样", "交叉格全空的行会被自动跳过，不会生成空文件夹，也不用把「模板4～模板20」删掉。"),
        ("5. 交叉格留空是什么意思", "表示这个方案不替换这一处原文，其他方案不受影响；若要删除原文，请填一个空格。"),
        ("6. 输出文件夹怎么命名", "按填写了替换内容的行从上到下编号：01_方案名、02_方案名……，方案名取自 A 列，例如「01_模板1」；A 列留空则只用序号。"),
        ("7. 适用范围", "第 12 列（L 列）可选：两者（默认，同时替换文件名和文件内容）／文件名／内容；对本行所有替换生效。"),
        ("8. 执行顺序", "同一行按列从左到右依次执行；前一条替换后的文本会继续被后一条处理，请留意顺序。"),
        ("9. 说明列", "第 13 列（M 列）「说明」只给自己看，软件不会读取；含「说明」「备注」字样的列都会被忽略。"),
        ("10. 支持的文件", "模板支持 .xls、.xlsx、.doc、.docx、.pdf；文件夹会保持原有目录结构，其他格式原样复制。"),
        ("11. PDF 说明", "只替换 PDF 中可编辑的文本层与文档属性；扫描件图片里的文字无法直接替换。"),
        ("12. 安全保证", "结果写入单独的输出根目录，不覆盖原始模板；同名文件自动加序号。"),
        ("13. 读表失败怎么办", "软件会提示具体工作表名、行号和出错原因，按提示修改后重新导入即可。"),
        ("14. 日期与长数字怎么填", "原内容列与交叉格已预设为「文本」格式，直接粘贴「2026年12月」或手机号不会被自动转成日期/科学计数法；若从别处复制导致格式丢失，软件也会按常见日期写法兜底匹配。"),
    ]
    title_font = Font(name="微软雅黑", size=14, bold=True, color="1E3A8A")
    key_font = Font(name="微软雅黑", size=10, bold=True, color="1F2937")
    val_font = Font(name="微软雅黑", size=10, color="4B5563")
    for r, (k, v) in enumerate(help_rows, 1):
        c1 = help_ws.cell(row=r, column=1, value=k)
        c2 = help_ws.cell(row=r, column=2, value=v)
        c1.font = title_font if r == 1 else key_font
        c2.font = Font(name="微软雅黑", size=10, bold=(r == 2), color="92400E" if r == 2 else "4B5563")
        if r == 2:
            c1.fill = tip_fill
            c2.fill = tip_fill
        c1.alignment = Alignment(vertical="center", wrap_text=True)
        c2.alignment = Alignment(vertical="center", wrap_text=True)
        help_ws.row_dimensions[r].height = 34 if r == 1 else (48 if len(v) > 60 else (36 if len(v) > 35 else 24))
    help_ws.column_dimensions["A"].width = 34
    help_ws.column_dimensions["B"].width = 96

    wb.save(path)
    return path


def fill_header_with_candidates(
    path: str | Path,
    texts: list[str],
    replace_unused_placeholders: bool = True,
) -> int:
    """把「模板原文体检」扫出的候选原文写入规则表第 4 行表头（文本格式）。

    优先复用空的 AAAA~EEEE 占位列，再填空白预留列；不够时在「适用范围」列前自动插入新列。
    已填写的原文和交叉格内容不会被改动，返回实际写入的条数。
    """
    from copy import copy

    path = Path(path)
    wb = load_workbook(path)
    try:
        ws = wb[DATA_SHEET] if DATA_SHEET in wb.sheetnames else wb.active
        header_row, cols = _find_header(ws)
        if header_row and "corner" in cols:
            corner_col = cols["corner"]
            scope_col = cols.get("scope") or cols.get("note") or SCOPE_COL
        else:
            header_row, corner_col, scope_col = 4, 1, SCOPE_COL
        ignore_cols = {v for k, v in cols.items() if k in ("ignore", "note")}

        existing: list[tuple[int, str]] = []
        for col in range(corner_col + 1, scope_col):
            if col in ignore_cols:
                continue
            val = _text_value(ws.cell(row=header_row, column=col))
            if val:
                existing.append((col, val))
        seen = {v for _, v in existing}

        # 未使用的 AAAA~EEEE 占位列可优先复用（该列所有方案交叉格均为空）
        reusable: list[int] = []
        if replace_unused_placeholders:
            for col, val in existing:
                if val not in OLD_PLACEHOLDERS:
                    continue
                used = any(
                    _text_value(ws.cell(row=r, column=col), keep_space=True)
                    for r in range(header_row + 1, ws.max_row + 1)
                )
                if not used:
                    reusable.append(col)
        occupied = {c for c, _ in existing} | ignore_cols
        empty = [c for c in range(corner_col + 1, scope_col) if c not in occupied]

        todo = [t for t in texts if t and t not in seen]
        if not todo:
            return 0

        targets = list(reusable) + list(empty)
        extra = max(0, len(todo) - len(targets))
        if extra:
            ws.insert_cols(scope_col, amount=extra)
            targets.extend(range(scope_col, scope_col + extra))
            new_scope = scope_col + extra
            # 同步移动「适用范围」数据验证范围（若存在）
            for dv in ws.data_validations.dataValidation:
                s = str(dv.sqref)
                if re.search(rf"(?<![A-Z0-9]){get_column_letter(scope_col)}\d+", s):
                    dv.sqref = s.replace(get_column_letter(scope_col), get_column_letter(new_scope))
            scope_col = new_scope

        sample = ws.cell(row=header_row, column=corner_col + 1)
        written = 0
        for col, text in zip(targets[:len(todo)], todo):
            cell = ws.cell(row=header_row, column=col, value=text)
            cell.number_format = "@"
            cell._style = copy(sample._style)
            for r in range(header_row + 1, max(1001, ws.max_row + 1)):
                ws.cell(row=r, column=col).number_format = "@"
            ws.column_dimensions[get_column_letter(col)].width = 18
            written += 1
        wb.save(path)
        return written
    finally:
        wb.close()
