"""Excel多条件匹配工具 · 核心逻辑（纯标准库）。

左表按多列条件去右表找同一行，把右表指定列的值补回左表。
文件读写支持 csv（标准库）与 xlsx（可选 openpyxl，延迟导入）。
"""
from __future__ import annotations

import csv
from pathlib import Path


def norm(v: object, ignore_case: bool = True, trim: bool = True) -> str:
    """把单元格值归一化成可比较的字符串。"""
    s = "" if v is None else str(v)
    if trim:
        s = s.strip()
    if ignore_case:
        s = s.casefold()
    return s


def build_index(right_rows: list[list], keys: list[int],
                ignore_case: bool = True, trim: bool = True) -> dict[tuple, list]:
    """用右表的条件列建索引；重复条件保留第一行，并统计重复数。"""
    idx: dict[tuple, list] = {}
    for row in right_rows:
        if not row:
            continue
        k = tuple(norm(row[c] if c < len(row) else "", ignore_case, trim) for c in keys)
        if all(x == "" for x in k):
            continue
        idx.setdefault(k, row)
    return idx


def multi_match(left_rows: list[list], right_rows: list[list], keys: list[int],
                out_cols: list[int], ignore_case: bool = True,
                trim: bool = True) -> tuple[list[list], int]:
    """返回（补齐后的左表，未匹配行数）。"""
    if not keys:
        raise ValueError("至少要指定一个匹配条件列")
    idx = build_index(right_rows, keys, ignore_case, trim)
    result: list[list] = []
    missed = 0
    for row in left_rows:
        new_row = list(row)
        k = tuple(norm(row[c] if c < len(row) else "", ignore_case, trim) for c in keys)
        hit = idx.get(k)
        if hit is None:
            missed += 1
            new_row.extend([""] * len(out_cols))
        else:
            for c in out_cols:
                new_row.append(hit[c] if c < len(hit) else "")
        result.append(new_row)
    return result, missed


def read_table(path: str | Path) -> list[list]:
    """读 csv 或 xlsx；xlsx 需 openpyxl，缺失时给出中文提示。"""
    p = Path(path)
    if p.suffix.lower() == ".csv":
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            return [r for r in csv.reader(f)]
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as e:
            raise RuntimeError("读 xlsx 需要 openpyxl：pip install -r requirements.txt") from e
        wb = load_workbook(p, read_only=True, data_only=True)
        return [list(r) for r in wb.active.iter_rows(values_only=True)]
    raise ValueError("只支持 .csv / .xlsx：" + str(p))


def write_csv(rows: list[list], path: str | Path) -> None:
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)

