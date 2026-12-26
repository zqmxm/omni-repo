# -*- coding: utf-8 -*-
"""多条件表格匹配核心逻辑。

给定目标表(A)与数据源表(B)，按 N 组「A列 <-> B列」条件做等值匹配，
把 B 表指定「取值列」的值按行写回 A 表指定「写入列」。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, column_index_from_string


def col_to_idx(col: str) -> int:
    """'A' -> 1, 'AA' -> 27"""
    return column_index_from_string(str(col).strip().upper())


def idx_to_col(idx: int) -> str:
    return get_column_letter(idx)


def normalize(value: Any, *, ignore_case: bool = True, trim: bool = True) -> str:
    """把单元格值标准化为可比对的键字符串。"""
    if value is None:
        return ""
    # datetime/date 等转成字符串
    v = value
    if hasattr(v, "strftime"):
        try:
            v = v.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            v = str(v)
    elif isinstance(v, float) and v.is_integer():
        # 123.0 视为 123，与 Excel 中数字表现一致
        v = str(int(v))
    else:
        v = str(v)
    if trim:
        v = v.strip()
    if ignore_case:
        v = v.lower()
    return v


@dataclass
class MatchStats:
    total_rows: int = 0          # A 表参与匹配的数据行数
    matched: int = 0             # 成功匹配到值的行数
    unmatched: int = 0           # 未匹配到的行数
    skipped_empty_key: int = 0   # 因条件列为空而跳过的行数
    ambiguous: int = 0           # B 表中存在重复键的次数
    filled: int = 0              # 实际写入的行数


@dataclass
class ColumnDef:
    """一列：字母 + 表头（首行文本，可为空）"""
    letter: str
    header: str = ""


@dataclass
class MatchConfig:
    a_path: str
    b_path: str
    a_sheet: str
    b_sheet: str
    a_key_cols: list[str]        # A 表条件列，如 ['A','B']
    b_key_cols: list[str]        # B 表条件列，如 ['C','B']，与 a_key_cols 一一对应
    b_value_col: str             # B 表取值列，如 'E'
    a_target_col: str            # A 表写入列，如 'C'
    a_header_rows: int = 1       # A 表表头行数（数据从第 N+1 行开始）
    b_header_rows: int = 1       # B 表表头行数
    duplicate_policy: str = "sequential"  # sequential / first / join ：B 表键重复时策略
    join_sep: str = " / "        # duplicate_policy=join 时的分隔符
    ignore_case: bool = True
    trim: bool = True
    overwrite_target: bool = True  # 是否覆盖 A 表写入列已有值
    # 新增：可设置一次匹配的最大行数（防止误操作），0 表示不限
    max_rows: int = 0


def read_headers(path: str, sheet: str, scan_rows: int = 5) -> list[ColumnDef]:
    """读取一个 sheet 前 scan_rows 行，推断每列的表头文本与总列数。"""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet] if sheet in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = []
        for i, row in enumerate(ws.iter_rows(min_row=1, max_row=scan_rows, values_only=True), start=1):
            rows.append(row)
        max_col = 0
        for r in rows:
            max_col = max(max_col, len(r))
        if max_col == 0:
            max_col = 1
        headers: list[ColumnDef] = []
        for c in range(1, max_col + 1):
            texts = []
            for r in rows:
                v = r[c - 1] if c - 1 < len(r) else None
                if v is not None and str(v).strip():
                    texts.append(str(v).strip())
            # 取最靠前的非空文本作为表头（通常第一行就是表头）
            header = texts[0] if texts else ""
            headers.append(ColumnDef(letter=idx_to_col(c), header=header))
        return headers
    finally:
        wb.close()


def list_sheets(path: str) -> list[str]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def _build_b_index(cfg: MatchConfig) -> tuple[dict[tuple[str, ...], list[Any]], int]:
    """扫描 B 表，构建 键元组 -> [取值...] 的索引。返回 (索引, B 表数据行数)。"""
    wb = load_workbook(cfg.b_path, read_only=True, data_only=True)
    try:
        ws = wb[cfg.b_sheet] if cfg.b_sheet in wb.sheetnames else wb[wb.sheetnames[0]]
        b_key_idx = [col_to_idx(c) for c in cfg.b_key_cols]
        b_val_idx = col_to_idx(cfg.b_value_col)
        need = max(b_key_idx + [b_val_idx])
        index: dict[tuple[str, ...], list[Any]] = {}
        row_count = 0
        for row in ws.iter_rows(min_row=cfg.b_header_rows + 1, values_only=True):
            row_count += 1
            def cellv(idx: int) -> Any:
                return row[idx - 1] if idx - 1 < len(row) else None
            key = tuple(normalize(cellv(i), ignore_case=cfg.ignore_case, trim=cfg.trim) for i in b_key_idx)
            if not any(key):
                continue  # 整键为空，跳过
            val = cellv(b_val_idx)
            index.setdefault(key, []).append(val)
        return index, row_count
    finally:
        wb.close()


def preview_match(cfg: MatchConfig, max_preview: int = 20) -> dict:
    """只计算不落盘，返回统计与预览行，供界面预览。"""
    index, b_rows = _build_b_index(cfg)
    a_key_idx = [col_to_idx(c) for c in cfg.a_key_cols]
    stats = MatchStats()
    picker = ValuePicker(cfg)
    previews: list[dict] = []
    wb = load_workbook(cfg.a_path, read_only=True, data_only=True)
    try:
        ws = wb[cfg.a_sheet] if cfg.a_sheet in wb.sheetnames else wb[wb.sheetnames[0]]
        need = max(a_key_idx)
        for r, row in enumerate(ws.iter_rows(min_row=cfg.a_header_rows + 1, values_only=True), start=cfg.a_header_rows + 1):
            stats.total_rows += 1
            if cfg.max_rows and stats.total_rows > cfg.max_rows:
                break
            def cellv(idx: int) -> Any:
                return row[idx - 1] if idx - 1 < len(row) else None
            key = tuple(normalize(cellv(i), ignore_case=cfg.ignore_case, trim=cfg.trim) for i in a_key_idx)
            if not any(key):
                stats.skipped_empty_key += 1
                result = ""
            else:
                hits = index.get(key, [])
                if not hits:
                    stats.unmatched += 1
                    result = ""
                else:
                    stats.matched += 1
                    if len(hits) > 1:
                        stats.ambiguous += 1
                    result = picker.pick(key, hits)
            if result != "":
                stats.filled += 1
            if len(previews) < max_preview:
                previews.append({
                    "row": r,
                    "keys": [cellv(i) for i in a_key_idx],
                    "result": result,
                })
    finally:
        wb.close()
    return {
        "stats": stats,
        "b_rows": b_rows,
        "index_size": len(index),
        "previews": previews,
    }


class ValuePicker:
    """按策略从某个键的候选值列表中取值。

    - sequential: 按出现顺序逐个分配，实现「行与行对应」（同一键第 N 次出现取第 N 个值）
    - first: 永远取第一条
    - join: 把多条去重后用分隔符拼接
    """
    def __init__(self, cfg: MatchConfig):
        self.cfg = cfg
        self.cursors: dict[tuple[str, ...], int] = {}

    def pick(self, key: tuple[str, ...], hits: list[Any]) -> Any:
        if len(hits) == 1:
            return hits[0]
        policy = self.cfg.duplicate_policy
        if policy == "join":
            seen, out = set(), []
            for h in hits:
                s = "" if h is None else str(h)
                if s not in seen:
                    seen.add(s)
                    out.append(s)
            return self.cfg.join_sep.join(out)
        if policy == "sequential":
            i = self.cursors.get(key, 0)
            val = hits[i % len(hits)]
            self.cursors[key] = i + 1
            return val
        # first
        return hits[0]


def _pick(hits: list[Any], cfg: MatchConfig) -> Any:
    """无状态取值（兼容旧调用）。"""
    if len(hits) == 1:
        return hits[0]
    if cfg.duplicate_policy == "join":
        seen, out = set(), []
        for h in hits:
            s = "" if h is None else str(h)
            if s not in seen:
                seen.add(s)
                out.append(s)
        return cfg.join_sep.join(out)
    return hits[0]


def execute_match(cfg: MatchConfig, out_path: str) -> MatchStats:
    """执行匹配，把结果写入 A 表副本并保存到 out_path。"""
    index, _ = _build_b_index(cfg)
    a_key_idx = [col_to_idx(c) for c in cfg.a_key_cols]
    a_target_idx = col_to_idx(cfg.a_target_col)
    picker = ValuePicker(cfg)

    # 用普通模式打开 A 表以保留格式/公式/其它列
    wb = load_workbook(cfg.a_path)
    try:
        ws = wb[cfg.a_sheet] if cfg.a_sheet in wb.sheetnames else wb[wb.sheetnames[0]]
        stats = MatchStats()
        for r, row in enumerate(
            ws.iter_rows(min_row=cfg.a_header_rows + 1, values_only=True),
            start=cfg.a_header_rows + 1,
        ):
            stats.total_rows += 1
            if cfg.max_rows and stats.total_rows > cfg.max_rows:
                break
            def cellv(idx: int) -> Any:
                return row[idx - 1] if idx - 1 < len(row) else None
            key = tuple(normalize(cellv(i), ignore_case=cfg.ignore_case, trim=cfg.trim) for i in a_key_idx)
            if not any(key):
                stats.skipped_empty_key += 1
                continue
            hits = index.get(key, [])
            if not hits:
                stats.unmatched += 1
                continue
            stats.matched += 1
            if len(hits) > 1:
                stats.ambiguous += 1
            result = picker.pick(key, hits)
            target_cell = ws.cell(row=r, column=a_target_idx)
            if not cfg.overwrite_target and target_cell.value not in (None, ""):
                continue
            target_cell.value = result
            stats.filled += 1
        wb.save(out_path)
        return stats
    finally:
        wb.close()
