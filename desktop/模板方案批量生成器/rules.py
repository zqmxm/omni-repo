"""替换规则表（.xlsx）的读取、校验与模板生成。

主格式（矩阵式，打开即可按示例填写）：
    工作表「替换规则」第 4 行为表头，第 5 行起为替换规则：
        原内容 | 方案A（列名） | 方案B（列名） | 方案C（列名） | 适用范围 | 说明（忽略）
    - 一行 = 模板里的一处原内容；一列 = 一个输出文件夹（列名即方案名）。
    - 交叉格 = 该方案下把这一处原内容替换成什么；留空 = 该方案不改这处原文。
    - 同一列里所有非空替换一起作用到同一个输出文件夹，按行从上到下依次执行。
    - 「适用范围」可选：两者（默认） / 文件名 / 内容；「说明」列软件忽略。

兼容格式（旧版纵向表）：
    方案名 | 原内容 | 替换为 | 适用范围
    - 每行一条替换规则；同一方案名多行合并为一套输出，方案名留空则归属上一方案。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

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
    return re.sub(r"\s+", "", str(value or "")).strip().lower()


IGNORE_HEADER_KEYWORDS = ("说明", "备注", "注释", "note", "remark", "memo")


def _is_ignore_header(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in IGNORE_HEADER_KEYWORDS)


def _find_header(ws) -> tuple[int, dict[str, int]]:
    """在前 10 行内定位表头，返回 (表头行号, 字段->列号)。

    同时识别两种格式：
      矩阵式：至少包含「原内容」列，右侧有若干方案列（无「替换为」列）
      纵向式：包含「原内容」和「替换为」列
    """
    for row in ws.iter_rows(min_row=1, max_row=min(10, ws.max_row or 1)):
        mapping: dict[str, int] = {}
        for cell in row:
            text = _norm_header(cell.value)
            if not text:
                continue
            for key, aliases in HEADER_ALIASES.items():
                if key not in mapping and text in {_norm_header(a) for a in aliases}:
                    mapping[key] = cell.column
        if "old" in mapping:
            return row[0].row, mapping
    return 0, {}


def _text_value(cell) -> str:
    val = cell.value
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _finalize_schemes(schemes: dict[tuple, Scheme], title: str) -> list[Scheme]:
    """按出现顺序编号并生成输出文件夹名。"""
    result = [s for s in schemes.values() if s.rules]
    if not result:
        raise RuleError(
            f"工作表「{title}」没有任何有效替换规则。\n"
            "请在「原内容」行对应的方案列里填写替换后的文字，"
            "或点击「生成规则表模板」参考示例。"
        )
    width = max(2, len(str(len(result))))
    for idx, scheme in enumerate(result, 1):
        scheme.index = idx
        safe = sanitize_name(scheme.name) if scheme.name else ""
        scheme.folder_name = f"{idx:0{width}d}_{safe}" if safe else f"{idx:0{width}d}"
    return result


def _parse_matrix_rules(ws, header_row: int, cols: dict[str, int]) -> list[Scheme]:
    """矩阵式规则表：一行 = 一处原内容，一列 = 一个方案（输出文件夹）。

    表头中除「原内容」「适用范围」「方案名」及说明/备注列外，
    其余非空列名都视为一个方案列，列名即方案名。
    """
    header_cells = next(ws.iter_rows(min_row=header_row, max_row=header_row))
    reserved = set(cols.values())
    scheme_cols: list[tuple[int, str]] = []
    for cell in header_cells:
        col = cell.column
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
        raw_scope = _text_value(row[scope_col - 1]) if scope_col else ""
        cell_values = {
            col: (_text_value(row[col - 1]) if len(row) >= col else "")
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
            schemes[key].rules.append(Rule(old=raw_old, new=new, scope=scope, row=row_no))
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
                if "old" in mapping:
                    ws = wb[name]
                    break
        if ws is None:
            raise RuleError(
                f"规则表「{path.name}」中未找到「{DATA_SHEET}」工作表，"
                f"也没有任何工作表包含「原内容」表头。\n"
                f"现有工作表：{'、'.join(sheet_names)}。\n"
                "建议用软件里的「生成规则表模板」按钮重新创建一份，再按示例填写。"
            )

        header_row, cols = _find_header(ws)
        if not header_row:
            raise RuleError(
                f"工作表「{ws.title}」缺少「原内容」表头。\n"
                "正确表头：原内容 | 方案名1 | 方案名2 | 适用范围（可选）"
            )

        # 矩阵式（无「替换为」列）走新格式；含「替换为」列则走旧版纵向格式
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
            raw_new = _text_value(row[cols["new"] - 1])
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
                Rule(old=raw_old, new=raw_new, scope=scope, row=row_no)
            )

        return _finalize_schemes(schemes, ws.title), ws.title
    finally:
        wb.close()


EXAMPLE_SHEET = "填写示例"


def make_rule_template(path: str | Path) -> Path:
    """生成矩阵式「替换规则表」xlsx 模板（一行一处原文，一列一个输出文件夹）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = DATA_SHEET

    title_fill = PatternFill("solid", fgColor="1E3A8A")
    tip_fill = PatternFill("solid", fgColor="FEF3C7")
    tip2_fill = PatternFill("solid", fgColor="EFF6FF")
    header_fill = PatternFill("solid", fgColor="2563EB")
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="微软雅黑", size=10, color="1F2937")
    note_font = Font(name="微软雅黑", size=10, color="6B7280")
    bold_font = Font(name="微软雅黑", size=10, bold=True, color="1E3A8A")
    # 方案列配色：列名与下方单元格同色系，直观体现「一列 = 一个文件夹」
    scheme_colors = [
        ("2563EB", "EFF6FF"),  # 蓝
        ("059669", "ECFDF5"),  # 绿
        ("D97706", "FFFBEB"),  # 琥珀
    ]
    neutral_header_fill = PatternFill("solid", fgColor="475569")
    thin = Side(style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # 顶部三行醒目填写口诀（表头在第 4 行，程序会自动定位）
    ws.merge_cells("A1:F1")
    ws["A1"] = "替换规则表 · 只填本页（一行 = 模板里的一处原文；一列 = 一个输出文件夹）"
    ws["A1"].fill = title_fill
    ws["A1"].font = Font(name="微软雅黑", size=13, bold=True, color="FFFFFF")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 34

    ws.merge_cells("A2:F2")
    ws["A2"] = (
        "怎么填：A 列写模板原内容 → B / C / D… 每列是一个方案（列名就是输出文件夹名）"
        " → 交叉格填这一列要替换成什么"
    )
    ws["A2"].fill = tip_fill
    ws["A2"].font = Font(name="微软雅黑", size=10, bold=True, color="92400E")
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[2].height = 30

    ws.merge_cells("A3:F3")
    ws["A3"] = (
        "同一列上下的替换会一起放进同一个文件夹；交叉格留空＝该方案不改这处原文；"
        "想多生成一套结果就往右加一列并改列名。下面第 5～6 行是示例，请先改掉或删除。"
    )
    ws["A3"].fill = tip2_fill
    ws["A3"].font = Font(name="微软雅黑", size=10, color="1E40AF")
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[3].height = 30

    headers = ["原内容", "甲公司版", "乙公司版", "丙公司版", "适用范围", "说明（可不填）"]
    for col, title in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col, value=title)
        if 2 <= col <= 4:
            cell.fill = PatternFill("solid", fgColor=scheme_colors[col - 2][0])
        else:
            cell.fill = neutral_header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[4].height = 30

    ws["A4"].comment = Comment(
        "每行填模板里的一处原内容（文件名和文件内部都会查找）。\n"
        "要替换 2 条以上不同原文，就往下加行，每行一处。", "模板说明")
    for col, name in ((2, "甲公司版"), (3, "乙公司版"), (4, "丙公司版")):
        ws.cell(row=4, column=col).comment = Comment(
            f"这一整列对应一个输出文件夹：01_{name}。\n"
            "列名就是方案名，改成你自己的名字；想多生成一套结果就往右加一列。", "模板说明")
    ws["E4"].comment = Comment("可选：填 文件名 / 内容 / 两者；留空等于「两者」，对本行所有方案生效。", "模板说明")
    ws["F4"].comment = Comment("给你自己看的备注列，软件不会读取。", "模板说明")

    # 示例：2 行原内容 × 3 个方案列，直观演示「一行一处原文，一列一个文件夹」
    examples = [
        ("111", "甲公司", "乙公司", "丙公司", "两者", "第 1 处原文：三个方案各替换成不同文字"),
        ("张三", "李四", "王五", "赵六", "两者", "第 2 处原文：同一列上下两处会一起放进同一个文件夹"),
    ]
    for r, values in enumerate(examples, 5):
        for c, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.font = bold_font if c == 1 else (note_font if c == 6 else body_font)
            cell.fill = (PatternFill("solid", fgColor=scheme_colors[c - 2][1])
                         if 2 <= c <= 4 else PatternFill("solid", fgColor="F8FAFC"))
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=(c == 6))
        ws.row_dimensions[r].height = 26

    # 空白可填行
    for r in range(7, 41):
        for c in range(1, 7):
            cell = ws.cell(row=r, column=c)
            cell.font = body_font
            cell.border = border
            if 2 <= c <= 4:
                cell.fill = PatternFill("solid", fgColor=scheme_colors[c - 2][1])
        ws.row_dimensions[r].height = 21

    for col, width in enumerate((28, 20, 20, 20, 16, 56), 1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "B5"

    dv = DataValidation(type="list", formula1='"两者,文件名,内容"', allow_blank=True)
    dv.error = "只能选择或填写：两者、文件名、内容"
    dv.errorTitle = "适用范围填写有误"
    dv.prompt = "留空默认为「两者」，对本行所有方案生效"
    dv.promptTitle = "适用范围"
    ws.add_data_validation(dv)
    dv.add("E5:E1000")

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

    demo_line(3, "场景：1 个模板文件，要生成 3 套不同结果，每套都要改 2 处不同原文。", "1E3A8A", True)
    demo_line(4, "① 模板：合同_111.docx，内容是「客户：111；负责人：张三」")
    demo_line(5, "② 在「替换规则」工作表里按下面这张表填：", "1E3A8A", True)

    demo_headers = ["原内容", "甲公司版", "乙公司版", "丙公司版", "适用范围"]
    for col, title in enumerate(demo_headers, 1):
        c = demo.cell(row=6, column=col, value=title)
        c.fill = (PatternFill("solid", fgColor=scheme_colors[col - 2][0])
                  if 2 <= col <= 4 else neutral_header_fill)
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border
    demo.row_dimensions[6].height = 26

    for i, row_vals in enumerate(examples):
        r = 7 + i
        for c, val in enumerate(row_vals[:5], 1):
            cell = demo.cell(row=r, column=c, value=val)
            cell.font = bold_font if c == 1 else body_font
            cell.fill = (PatternFill("solid", fgColor=scheme_colors[c - 2][1])
                         if 2 <= c <= 4 else PatternFill("solid", fgColor="F8FAFC"))
            cell.border = border
            cell.alignment = Alignment(vertical="center")
        demo.row_dimensions[r].height = 22

    demo_line(10, "③ 点「开始批量生成」后得到 3 个独立文件夹，原模板保持不变：", "1E3A8A", True)
    demo_line(11, "output/01_甲公司版/合同_甲公司.docx　→　客户：甲公司；负责人：李四")
    demo_line(12, "output/02_乙公司版/合同_乙公司.docx　→　客户：乙公司；负责人：王五")
    demo_line(13, "output/03_丙公司版/合同_丙公司.docx　→　客户：丙公司；负责人：赵六", height=28)
    demo_line(15, "常见问法对照：", "1E3A8A", True)
    demo_line(16, "问：模板里有 2 处或更多不同原文要替换？", bold=True)
    demo_line(17, "答：往下加行，每行填一处「原内容」，各方案列对着填各自的替换文字。", height=30)
    demo_line(18, "问：同一个模板要生成多个不一样的结果？", bold=True)
    demo_line(19, "答：往右加列，每列一个方案；列名就是输出文件夹名，同一列上下所有替换一起生效。", height=30)
    demo_line(20, "问：某个方案不想改其中某一处原文？", bold=True)
    demo_line(21, "答：那个交叉格留空即可，该方案会跳过这一处，其他方案不受影响。", height=30)
    demo_line(22, "问：只想改文件名，或者只想改文件内容？", bold=True)
    demo_line(23, "答：「适用范围」填「文件名」或「内容」；留空或填「两者」则文件名和内容都替换。", height=30)
    for col, width in enumerate((20, 20, 20, 20, 18), 1):
        demo.column_dimensions[get_column_letter(col)].width = width

    # 第三页：详细说明
    help_ws = wb.create_sheet(HELP_SHEET)
    help_rows = [
        ("替换规则表 · 填写说明（先看第 1 条）", ""),
        ("★ 最重要的一句话",
         "一行 = 模板里的一处原内容；一列 = 一个输出文件夹（列名就是方案名）。"
         "同一列里所有非空替换会一起放进这一个文件夹。"),
        ("1. 只填第一个工作表「替换规则」", "第 4 行是表头，请勿删除「原内容」表头；第 5 行起填规则。第 5～6 行是示例，请改成自己的内容或删除。"),
        ("2. 要替换 2 处以上不同原文怎么办", "往下加行，每行在「原内容」列填一处模板原文，再在各方案列填这一处对应的替换文字。"),
        ("3. 要生成多个不同结果怎么办", "往右加列，每列一个方案；第 4 行列名即方案名（输出文件夹名）。方案数量不限，可一直往右加。"),
        ("4. 交叉格留空是什么意思", "表示这个方案不替换这一处原文，其他方案不受影响；若要删除原文，请填一个空格。"),
        ("5. 输出文件夹怎么命名", "按列从左到右编号：01_方案名、02_方案名……，方案名取自第 4 行的列名，例如「01_甲公司版」。"),
        ("6. 适用范围", "第 5 列可选：两者（默认，同时替换文件名和文件内容）／文件名／内容；对本行所有方案生效。"),
        ("7. 执行顺序", "同一列按从上到下依次执行；前一条替换后的文本会继续被后一条处理，请留意顺序。"),
        ("8. 说明列", "第 6 列「说明」只给自己看，软件不会读取；含「说明」「备注」字样的列都会被忽略。"),
        ("9. 支持的文件", "模板支持 .xls、.xlsx、.doc、.docx、.pdf；文件夹会保持原有目录结构，其他格式原样复制。"),
        ("10. PDF 说明", "只替换 PDF 中可编辑的文本层与文档属性；扫描件图片里的文字无法直接替换。"),
        ("11. 安全保证", "结果写入单独的输出根目录，不覆盖原始模板；同名文件自动加序号。"),
        ("12. 读表失败怎么办", "软件会提示具体工作表名、行号和出错原因，按提示修改后重新导入即可。"),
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
