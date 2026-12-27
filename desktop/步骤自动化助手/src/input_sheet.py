"""多轮输入内容表格（xlsx）：由软件生成、用户填写、软件导入。

表格按「循环次数 × 步骤」组织：
  第 1 行：标题
  第 2 行：填写说明
  第 3 行：表头（循环次数 | 第1步 · 输入内容 | 第2步 · 输入内容 ...）
  第 4 行起：第 1 次循环、第 2 次循环……每行填该轮该步要粘贴的内容

无需先在软件里填默认输入内容：即使全是空白步骤也能直接生成表格，
用户照着表格逐行填写「第几次循环分别输入什么」即可。
空单元格 = 沿用该步骤在界面上设置的默认输入内容（默认为空则该步不输入）；
循环次数超出表格行数时，按表格行数循环取行（便于 0=无限循环）。
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TITLE_ROW = 1
NOTE_ROW = 2
HEADER_ROW = 3
FIRST_DATA_ROW = 4
LOOP_HEADER = "循环次数"
STEP_COL_RE = re.compile(r"第\s*(\d+)\s*步")


def input_steps(task: dict) -> list[tuple[int, dict]]:
    """返回任务里的全部步骤 [(步骤序号 1-based, step)]，空白步骤也包含在内。"""
    steps = task.get("steps", [])
    if not steps:
        return [(1, {})]
    return [(i, s) for i, s in enumerate(steps, start=1)]


def generate_input_sheet(task: dict, path: str | Path, loops: int = 1) -> Path:
    """生成带填写说明与示例行的 xlsx 输入表；返回实际文件路径。"""
    cols = input_steps(task)

    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")
    path.parent.mkdir(parents=True, exist_ok=True)

    rows_count = int(loops or 0)
    if rows_count <= 0:
        rows_count = 10  # 无限循环时给出 10 行示例，超出后按行数循环

    wb = Workbook()
    ws = wb.active
    ws.title = "输入内容"

    ncols = len(cols) + 1
    last_col = get_column_letter(ncols)

    ws.cell(TITLE_ROW, 1, "步骤自动化助手 · 多轮输入内容表（由软件生成，填写后点「📥 导入输入表格」）")
    ws.merge_cells(f"A{TITLE_ROW}:{last_col}{TITLE_ROW}")
    c = ws.cell(TITLE_ROW, 1)
    c.font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", fgColor="2980B9")
    c.alignment = Alignment(vertical="center", horizontal="left")
    ws.row_dimensions[TITLE_ROW].height = 28

    note = (
        "填写说明：每行对应 1 次循环（第 1 行=第 1 次循环），每列对应任务中的第 N 步。"
        "照着表格在单元格里填「这一次循环、这一步要粘贴的内容」（支持中文、符号、长文本）；"
        "留空 = 沿用该步骤在软件里设置的默认输入内容（默认也空则该步不输入）。"
        "填好保存后，点软件里的「📥 导入输入表格」或直接点「运行」即可生效。"
        + ("循环次数为 0（无限）时，超出本表行数后自动回到第 1 行循环使用。"
           if int(loops or 0) <= 0 else "")
    )
    ws.cell(NOTE_ROW, 1, note)
    ws.merge_cells(f"A{NOTE_ROW}:{last_col}{NOTE_ROW}")
    c = ws.cell(NOTE_ROW, 1)
    c.font = Font(name="微软雅黑", size=9, color="856404")
    c.fill = PatternFill("solid", fgColor="FFF3CD")
    c.alignment = Alignment(vertical="center", wrap_text=True, horizontal="left")
    ws.row_dimensions[NOTE_ROW].height = 40

    headers = [LOOP_HEADER] + [f"第{i}步 · 输入内容" for i, _ in cols]
    for ci, text in enumerate(headers, start=1):
        c = ws.cell(HEADER_ROW, ci, text)
        c.font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="34495E")
        c.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
    ws.row_dimensions[HEADER_ROW].height = 24

    for r in range(1, rows_count + 1):
        row = FIRST_DATA_ROW + r - 1
        c = ws.cell(row, 1, r)
        c.font = Font(name="微软雅黑", size=10, bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center")
        # 第 1 轮预填默认输入内容作为示例；其余行留空由用户填写
        if r == 1:
            for ci, (_, s) in enumerate(cols, start=2):
                cell = ws.cell(row, ci, str(s.get("text", "")))
                cell.font = Font(name="微软雅黑", size=10)
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        else:
            for ci in range(2, ncols + 1):
                ws.cell(row, ci).alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[row].height = 22

    ws.column_dimensions["A"].width = 12
    for ci, (_, s) in enumerate(cols, start=2):
        width = min(42, max(22, len(str(s.get("text", ""))) // 2 + 14))
        ws.column_dimensions[get_column_letter(ci)].width = width
    ws.freeze_panes = f"B{FIRST_DATA_ROW}"
    wb.save(path)
    return path


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.strftime("%Y-%m-%d %H:%M:%S" if isinstance(value, datetime.datetime) else "%Y-%m-%d")
    return str(value).strip()


def read_input_sheet(path: str | Path, allow_empty: bool = False) -> dict[int, dict[int, str]]:
    """读取 xlsx，返回 {循环次数(1-based): {步骤序号(1-based): 输入文本}}。"""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"输入表格不存在：{path}")
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        result: dict[int, dict[int, str]] = {}
        for ws in wb.worksheets:
            header_row = None
            step_cols: dict[int, int] = {}
            for rno, row in enumerate(
                    ws.iter_rows(min_row=1, max_row=min(12, ws.max_row or 1)), start=1):
                values = [_cell_to_text(c.value) for c in row]
                if not values or LOOP_HEADER not in values[:3]:
                    continue
                header_row = rno
                for ci, val in enumerate(values, start=1):
                    if ci == 1:
                        continue
                    m = STEP_COL_RE.search(val)
                    if m:
                        step_cols[ci] = int(m.group(1))
                break
            if header_row is None:
                continue
            if not step_cols:
                raise ValueError("表格里没有找到「第N步 · 输入内容」列，请使用软件「📄 生成输入表格」生成的模板")

            seq = 0
            for row in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row or header_row + 1):
                first = _cell_to_text(row[0].value) if row else ""
                m = re.search(r"\d+", first)
                if m:
                    loop_no = int(m.group(0))
                    if loop_no <= 0:
                        continue
                elif not first:
                    continue
                else:
                    seq += 1
                    loop_no = seq
                mapping: dict[int, str] = {}
                for ci, step_no in step_cols.items():
                    if ci <= len(row):
                        text = _cell_to_text(row[ci - 1].value)
                        if text:
                            mapping[step_no] = text
                if mapping:
                    result[loop_no] = mapping
        if not result and not allow_empty:
            raise ValueError("表格里没有读到任何输入内容，请至少在一条数据行里填写内容后保存")
        return result
    finally:
        try:
            wb.close()
        except Exception:
            pass


def summarize_overrides(overrides: dict[int, dict[int, str]]) -> str:
    """生成中文摘要，便于界面与日志展示。"""
    if not overrides:
        return "未导入"
    loops = sorted(overrides)
    cells = sum(len(v) for v in overrides.values())
    return f"{len(loops)} 轮（第 {loops[0]}~{loops[-1]} 轮）× {cells} 处输入"
