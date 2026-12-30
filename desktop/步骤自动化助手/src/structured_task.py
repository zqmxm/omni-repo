"""结构化任务：站点名称 -> 站点编码批量回填（确定性、零坐标、零截图）。

与「录制-回放」完全不同：不读屏幕、不点鼠标、不弹右键菜单、不猜行高列宽，
直接读取工作簿单元格文本，在本地台账中精确查表，再写回目标列并逐行读回校验。

用法：
    python structured_task.py --src 9999.xlsx                  # 只预览，不修改
    python structured_task.py --src 9999.xlsx --apply          # 全部唯一命中才写入
    python structured_task.py --src 9999.xlsx --src-col E --dst-col F --ledger 台账.xlsx --apply
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path

import openpyxl

DEFAULT_LEDGER = Path.home() / "Desktop" / "工作纵横" / "云同步文件夹" / "龙湾工作进度.xlsx"
NAME_HEADERS = ("站点名称", "站址名称")
CODE_HEADERS = ("站点编码", "站址编码")
DEFAULT_SRC_COL = "E"
DEFAULT_DST_COL = "F"


def col_to_index(col: str | int) -> int:
    """'E' -> 5；'5' 或 5 -> 5。"""
    if isinstance(col, int):
        if col < 1:
            raise ValueError("列号必须 >= 1")
        return col
    s = str(col).strip().upper()
    if s.isdigit():
        n = int(s)
        if n < 1:
            raise ValueError("列号必须 >= 1")
        return n
    n = 0
    for ch in s:
        if not ("A" <= ch <= "Z"):
            raise ValueError(f"无效列名：{col}")
        n = n * 26 + (ord(ch) - ord("A") + 1)
    if n < 1:
        raise ValueError(f"无效列名：{col}")
    return n


def index_to_col(idx: int) -> str:
    s = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        s = chr(ord("A") + rem) + s
    return s


def _norm(text) -> str:
    """只做无损规范化：去首尾空白、去内部空格/全角空格，不模糊匹配。"""
    if text is None:
        return ""
    return str(text).strip().replace("\u3000", "").replace(" ", "")


@dataclass
class RowResult:
    row: int
    name: str
    code: str | None = None
    status: str = ""            # unique | ambiguous | missing | already_ok
    sources: list[str] = field(default_factory=list)


@dataclass
class FillReport:
    src: str
    dst: str
    ledger: str
    src_col: str
    dst_col: str
    index_size: int
    total: int
    unique: int
    ambiguous: int
    missing: int
    already_ok: int
    changed: int
    applied: bool
    rows: list[RowResult] = field(default_factory=list)
    error: str = ""

    def summary(self) -> str:
        if self.error:
            return f"失败：{self.error}"
        head = (f"站点编码回填{'已写入' if self.applied else '预览'}："
                f"共 {self.total} 行，唯一命中 {self.unique}，已一致 {self.already_ok}，"
                f"待写入 {self.changed}，歧义 {self.ambiguous}，未命中 {self.missing}")
        bad = [f"第 {r.row} 行「{r.name}」({r.status})" for r in self.rows
               if r.status in ("ambiguous", "missing")]
        return head + ("\n异常行：" + "；".join(bad[:10]) + ("…" if len(bad) > 10 else "") if bad else "")


def build_station_index(ledger_path: str | Path) -> dict[str, list[dict]]:
    """从台账所有工作表构建「规范化站点名 -> [(编码, 来源)].」精确索引。"""
    p = Path(ledger_path)
    if not p.exists():
        raise FileNotFoundError(f"台账不存在：{p}")
    wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
    index: dict[str, list[dict]] = defaultdict(list)
    try:
        for ws in wb.worksheets:
            header = [str(ws.cell(1, c).value or "").strip() for c in range(1, min(ws.max_column, 60) + 1)]
            ni = next((header.index(h) + 1 for h in NAME_HEADERS if h in header), None)
            ci = next((header.index(h) + 1 for h in CODE_HEADERS if h in header), None)
            if ni is None or ci is None:
                continue
            for r in range(2, ws.max_row + 1):
                name = _norm(ws.cell(r, ni).value)
                code = _norm(ws.cell(r, ci).value)
                if not name or not code:
                    continue
                src = f"{ws.title}!{index_to_col(ci)}{r}"
                if not any(item["code"] == code for item in index[name]):
                    index[name].append({"code": code, "source": src})
    finally:
        wb.close()
    return dict(index)


def _locked_by_editor(path: Path) -> bool:
    """WPS/Excel 打开文件时会在同目录生成 ~$ 锁文件。"""
    return any(p.name.startswith("~$") and p.suffix.lower() == path.suffix.lower()
               for p in path.parent.iterdir())


def preview_fill(src_path: str | Path,
                 src_col: str | int = DEFAULT_SRC_COL,
                 dst_col: str | int = DEFAULT_DST_COL,
                 ledger_path: str | Path = DEFAULT_LEDGER) -> FillReport:
    """只读预览逐行查表结果，不做任何写入。"""
    src = Path(src_path)
    ledger = Path(ledger_path)
    sc, dc = col_to_index(src_col), col_to_index(dst_col)
    rep = FillReport(src=str(src), dst=str(src), ledger=str(ledger),
                     src_col=index_to_col(sc), dst_col=index_to_col(dc),
                     index_size=0, total=0, unique=0, ambiguous=0,
                     missing=0, already_ok=0, changed=0, applied=False)
    if not src.exists():
        rep.error = f"源表格不存在：{src}"
        return rep
    if sc == dc:
        rep.error = "源列与目标列不能相同"
        return rep
    try:
        index = build_station_index(ledger)
    except Exception as exc:
        rep.error = str(exc)
        return rep
    rep.index_size = len(index)
    wb = openpyxl.load_workbook(src, data_only=True, read_only=True)
    try:
        # 优先含站点名的第一个工作表；若首表有名称列则直接用首表
        ws = wb.worksheets[0]
        for r in range(1, ws.max_row + 1):
            name = _norm(ws.cell(r, sc).value)
            if not name:
                continue
            cur = _norm(ws.cell(r, dc).value)
            items = index.get(name, [])
            rr = RowResult(row=r, name=name)
            if len(items) == 1:
                rr.code = items[0]["code"]
                rr.sources = [items[0]["source"]]
                if cur == rr.code:
                    rr.status = "already_ok"
                    rep.already_ok += 1
                else:
                    rr.status = "unique"
                    rep.unique += 1
                    rep.changed += 1
            elif len(items) > 1:
                rr.status = "ambiguous"
                rr.sources = [f"{i['code']}({i['source']})" for i in items]
                rep.ambiguous += 1
            else:
                rr.status = "missing"
                rep.missing += 1
            rep.rows.append(rr)
            rep.total += 1
    finally:
        wb.close()
    return rep


def apply_fill(src_path: str | Path,
               src_col: str | int = DEFAULT_SRC_COL,
               dst_col: str | int = DEFAULT_DST_COL,
               ledger_path: str | Path = DEFAULT_LEDGER) -> FillReport:
    """确定性回填：有歧义/未命中/编辑器占用时一律拒绝写入；写后逐行读回校验。"""
    rep = preview_fill(src_path, src_col, dst_col, ledger_path)
    if rep.error:
        return rep
    if rep.ambiguous or rep.missing:
        rep.error = f"存在 {rep.ambiguous} 处歧义、{rep.missing} 处未命中，已拒绝写入以避免错行"
        return rep
    if rep.changed == 0:
        rep.applied = True
        return rep
    src = Path(rep.src)
    if _locked_by_editor(src):
        rep.error = "检测到该表格正被 WPS/Excel 打开，请先关闭后再回填（否则内存内容会覆盖磁盘结果）"
        return rep
    sc, dc = col_to_index(src_col), col_to_index(dst_col)
    # 原子写入：同目录临时文件 -> os.replace，避免半截文件
    fd, tmp = tempfile.mkstemp(prefix=".structured_", suffix=src.suffix, dir=str(src.parent))
    os.close(fd)
    try:
        wb = openpyxl.load_workbook(src)
        try:
            ws = wb.worksheets[0]
            by_row = {r.row: r.code for r in rep.rows if r.status == "unique"}
            for row, code in by_row.items():
                ws.cell(row, dc).value = code
            wb.save(tmp)
        finally:
            wb.close()
        # 读回校验每一行
        chk = openpyxl.load_workbook(tmp, data_only=True, read_only=True)
        try:
            cws = chk.worksheets[0]
            for r in rep.rows:
                if r.code is not None and _norm(cws.cell(r.row, dc).value) != r.code:
                    rep.error = f"读回校验失败：第 {r.row} 行期望 {r.code}"
                    return rep
        finally:
            chk.close()
        shutil.move(tmp, src)
        rep.applied = True
    except Exception as exc:
        rep.error = f"写入失败：{exc}"
        return rep
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return rep


def report_to_json(rep: FillReport) -> str:
    return json.dumps(asdict(rep), ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="站点编码批量回填（确定性，零坐标）")
    ap.add_argument("--src", required=True, help="待回填的工作簿路径")
    ap.add_argument("--src-col", default=DEFAULT_SRC_COL, help="站点名称所在列，默认 E")
    ap.add_argument("--dst-col", default=DEFAULT_DST_COL, help="写入编码的目标列，默认 F")
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER), help="台账路径")
    ap.add_argument("--apply", action="store_true", help="实际写入；不加则只预览")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    args = ap.parse_args(argv)
    rep = (apply_fill if args.apply else preview_fill)(
        args.src, args.src_col, args.dst_col, args.ledger)
    print(report_to_json(rep) if args.json else rep.summary())
    return 0 if not rep.error else 2


if __name__ == "__main__":
    sys.exit(main())
