"""替换规则表（.xlsx）的读取、校验与模板生成。

规则表格式（简单直观，打开即可按示例填写）：
    工作表「替换规则」第 1 行为表头，第 2 行起为替换规则：
        方案名 | 原内容 | 替换为 | 适用范围
    - 每行一条替换规则。
    - 「方案名」用于区分不同方案：同一方案连续多行时，只需在第一行写方案名，
      后续留空即自动归属该方案；也可以每行都写同一个方案名。
    - 「原内容」「替换为」必填；「适用范围」可选，填 文件名 / 内容 / 两者（默认两者）。
    - 方案名留空时，自动按方案序号命名输出文件夹。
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


def _find_header(ws) -> tuple[int, dict[str, int]]:
    """在前 10 行内定位表头，返回 (表头行号, 字段->列号)。"""
    for row in ws.iter_rows(min_row=1, max_row=min(10, ws.max_row or 1)):
        mapping: dict[str, int] = {}
        for cell in row:
            text = _norm_header(cell.value)
            if not text:
                continue
            for key, aliases in HEADER_ALIASES.items():
                if key not in mapping and text in {_norm_header(a) for a in aliases}:
                    mapping[key] = cell.column
        if "old" in mapping and "new" in mapping:
            return row[0].row, mapping
    return 0, {}


def _text_value(cell) -> str:
    val = cell.value
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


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
                if "old" in mapping and "new" in mapping:
                    ws = wb[name]
                    break
        if ws is None:
            raise RuleError(
                f"规则表「{path.name}」中未找到「{DATA_SHEET}」工作表，"
                f"也没有任何工作表包含「原内容」「替换为」表头。\n"
                f"现有工作表：{'、'.join(sheet_names)}。\n"
                "建议用软件里的「生成规则表模板」按钮重新创建一份，再按示例填写。"
            )

        header_row, cols = _find_header(ws)
        if not header_row:
            raise RuleError(
                f"工作表「{ws.title}」缺少表头。第 1 行应为："
                "方案名 | 原内容 | 替换为 | 适用范围（后两列必填）。"
            )
        missing = [label for key, label in (("old", "原内容"), ("new", "替换为"))
                   if key not in cols]
        if missing:
            raise RuleError(
                f"工作表「{ws.title}」第 {header_row} 行缺少必填列：{'、'.join(missing)}。\n"
                "正确表头：方案名 | 原内容 | 替换为 | 适用范围"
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

        result = list(schemes.values())
        if not result or not any(s.rules for s in result):
            raise RuleError(
                f"工作表「{ws.title}」没有任何有效替换规则。\n"
                "请从第 2 行起填写「原内容」和「替换为」，或点击「生成规则表模板」参考示例。"
            )
        width = max(2, len(str(len(result))))
        for idx, scheme in enumerate(result, 1):
            scheme.index = idx
            safe = sanitize_name(scheme.name) if scheme.name else ""
            scheme.folder_name = f"{idx:0{width}d}_{safe}" if safe else f"{idx:0{width}d}"
        return result, ws.title
    finally:
        wb.close()


def make_rule_template(path: str | Path) -> Path:
    """生成现成的「替换规则表」xlsx 模板（表头 + 填写说明 + 示例行）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = DATA_SHEET

    header_fill = PatternFill("solid", fgColor="2563EB")
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="微软雅黑", size=10, color="1F2937")
    note_font = Font(name="微软雅黑", size=10, color="6B7280")
    example_fill = PatternFill("solid", fgColor="EFF6FF")
    thin = Side(style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    headers = ["方案名", "原内容", "替换为", "适用范围"]
    for col, title in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[1].height = 28

    ws["A1"].comment = Comment(
        "每行一条替换规则。同一方案多行时，只需在第一行写方案名，下面留空即归属本方案。\n"
        "方案名留空时，输出文件夹自动按方案序号命名。", "模板说明")
    ws["B1"].comment = Comment("必填：要被替换掉的文字（文件名和文件内部都会查找）。", "模板说明")
    ws["C1"].comment = Comment("必填：替换后的文字。若要删除原文，请填一个空格。", "模板说明")
    ws["D1"].comment = Comment("可选：填 文件名 / 内容 / 两者；留空等于「两者」。", "模板说明")

    # 示例行：对应用户需求里的 111→222 / 111→333，并演示同一方案多行
    examples = [
        ("方案1", "111", "222", "两者"),
        ("", "旧地址", "新地址", "内容"),
        ("方案2", "111", "333", "两者"),
        ("", "示例公司A", "示例公司B", "文件名"),
    ]
    for r, values in enumerate(examples, 2):
        for c, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.font = body_font
            cell.border = border
            cell.alignment = Alignment(vertical="center")
            if r % 2 == 0:
                cell.fill = example_fill
        ws.row_dimensions[r].height = 22

    # 留出空白可填行
    for r in range(6, 26):
        for c in range(1, 5):
            cell = ws.cell(row=r, column=c)
            cell.font = body_font
            cell.border = border
        ws.row_dimensions[r].height = 21

    for col, width in enumerate((22, 36, 36, 16), 1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"

    dv = DataValidation(type="list", formula1='"两者,文件名,内容"', allow_blank=True)
    dv.error = "只能选择或填写：两者、文件名、内容"
    dv.errorTitle = "适用范围填写有误"
    dv.prompt = "留空默认为「两者」"
    dv.promptTitle = "适用范围"
    ws.add_data_validation(dv)
    dv.add("D2:D1000")

    help_ws = wb.create_sheet(HELP_SHEET)
    help_rows = [
        ("替换规则表 · 填写说明", ""),
        ("", ""),
        ("1. 只填第一个工作表「替换规则」", "第 1 行是表头，请勿删除或修改表头文字；第 2 行起填写规则。"),
        ("2. 每行一条替换规则", "「原内容」和「替换为」必填；要删除原文可填一个空格。"),
        ("3. 多组方案如何组织", "用「方案名」列区分不同方案。同一方案连续多行时，只需在第一行写方案名，下面留空即自动归属该方案；也可以每行重复写同一个方案名。"),
        ("4. 输出文件夹怎么命名", "每个方案生成一个独立文件夹，命名为：方案序号_方案名，例如「01_111替换为222」。方案名留空则直接用序号「01」。"),
        ("5. 适用范围", "两者（默认）：同时替换文件名和文件内容；文件名：只替换文件名/文件夹名；内容：只替换文件内部文字。"),
        ("6. 执行顺序", "同一方案内按表格从上到下的顺序依次执行替换。"),
        ("7. 支持的文件", "模板支持 .xls、.xlsx、.doc、.docx、.pdf；文件夹会保持原有目录结构，其他格式原样复制。"),
        ("8. PDF 说明", "只替换 PDF 中可编辑的文本层与文档属性；扫描件图片里的文字无法直接替换。"),
        ("9. 安全保证", "结果写入单独的输出根目录，不覆盖原始模板；同名文件自动加序号。"),
        ("10. 读表失败怎么办", "软件会提示具体工作表名、行号和出错列，按提示修改后重新导入即可。"),
    ]
    title_font = Font(name="微软雅黑", size=14, bold=True, color="1E3A8A")
    key_font = Font(name="微软雅黑", size=10, bold=True, color="1F2937")
    val_font = Font(name="微软雅黑", size=10, color="4B5563")
    for r, (k, v) in enumerate(help_rows, 1):
        c1 = help_ws.cell(row=r, column=1, value=k)
        c2 = help_ws.cell(row=r, column=2, value=v)
        c1.font = title_font if r == 1 else key_font
        c2.font = val_font
        c1.alignment = Alignment(vertical="center", wrap_text=True)
        c2.alignment = Alignment(vertical="center", wrap_text=True)
        help_ws.row_dimensions[r].height = 34 if r == 1 else (44 if len(v) > 45 else 24)
    help_ws.column_dimensions["A"].width = 28
    help_ws.column_dimensions["B"].width = 92

    wb.save(path)
    return path
