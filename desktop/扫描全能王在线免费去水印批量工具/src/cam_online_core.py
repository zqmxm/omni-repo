"""扫描全能王在线免费去水印批量工具 · 核心逻辑（纯标准库）。

只负责任务分批、重试策略、结果命名与日志；网络请求用标准库 urllib，
不在自检里联网，也不读取/上传任何本机隐私文件列表以外的内容。
"""
from __future__ import annotations

import time
from pathlib import Path

RETRYABLE = {429, 500, 502, 503, 504}


def batches(files: list[str], size: int = 10) -> list[list[str]]:
    if size < 1:
        raise ValueError("每批至少 1 个文件")
    return [files[i:i+size] for i in range(0, len(files), size)]


def backoff(attempt: int, base_ms: int = 500, cap_ms: int = 8000) -> int:
    """指数退避，带上限：500/1000/2000/4000/8000…"""
    return min(cap_ms, base_ms * (2 ** max(0, attempt - 1)))


def should_retry(status: int, attempt: int, max_attempts: int = 4) -> bool:
    return status in RETRYABLE and attempt < max_attempts


def result_name(src: str, out_dir: str) -> Path:
    """结果落盘不覆盖：a.jpg → out/a_去水印.jpg，重名加序号。"""
    p, o = Path(src), Path(out_dir)
    cand = o / (p.stem + "_去水印" + p.suffix)
    i = 1
    while cand.exists():
        cand = o / f"{p.stem}_去水印（{i}）{p.suffix}"
        i += 1
    return cand


def log_line(src: str, status: int, attempt: int, ok: bool) -> str:
    return f"{Path(src).name}\tHTTP {status}\t第{attempt}次\t{'完成' if ok else '失败'}"

