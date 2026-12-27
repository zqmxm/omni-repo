"""按替换方案批量生成输出文件夹的核心编排逻辑。

保证：
  - 原始模板只读，绝不覆盖；
  - 每个方案一个独立输出文件夹（01_方案名），内部结构保持与模板一致；
  - 同名文件/文件夹自动加序号，不覆盖已有结果；
  - 文件名和文件内容都按规则表执行替换。
"""
from __future__ import annotations

import datetime
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import doc_engine
import pdf_engine
from rules import Rule, Scheme, sanitize_name

SUPPORTED_EXTS = {".xls", ".xlsx", ".doc", ".docx", ".pdf"}
OOXML_EXTS = {".docx", ".xlsx"}
LEGACY_EXTS = {".doc", ".xls"}
SKIP_NAMES = {"~$", ".DS_Store", "Thumbs.db"}

LogFn = Callable[[str], None]


@dataclass
class TemplateItem:
    path: Path
    is_dir: bool

    @property
    def name(self) -> str:
        return self.path.name


DEFAULT_FOLDER_PATTERN = "{序号}_{方案名}"
FOLDER_PLACEHOLDER_RE = re.compile(r"\{(序号|方案名|日期)(?::([^}]+))?\}")


def format_folder_name(pattern: str, number: int, scheme_name: str,
                       width: int = 2, date: str = "") -> str:
    """按自定义模板生成每套方案的输出文件夹名。

    支持占位符：
      {序号}      自动补零（默认按总套数决定宽度，至少 2 位）
      {序号:3}    指定补零位数
      {方案名}    规则表 A 列的方案名（自动清理非法字符）
      {日期}      当天日期 YYYYMMDD；{日期:-} 为 YYYY-MM-DD
    """
    pattern = (pattern or "").strip() or DEFAULT_FOLDER_PATTERN
    date = date or datetime.date.today().strftime("%Y%m%d")

    def repl(m: re.Match) -> str:
        key, spec = m.group(1), m.group(2)
        if key == "序号":
            try:
                digits = int(spec) if spec else width
            except ValueError:
                digits = width
            digits = max(1, min(digits, 10))
            return f"{number:0{digits}d}"
        if key == "方案名":
            return sanitize_name(scheme_name) if scheme_name and scheme_name.strip() else ""
        if key == "日期":
            if spec == "-":
                return f"{date[:4]}-{date[4:6]}-{date[6:8]}"
            if spec == ".":
                return f"{date[:4]}.{date[4:6]}.{date[6:8]}"
            return date
        return m.group(0)

    out = FOLDER_PLACEHOLDER_RE.sub(repl, pattern)
    if not out.strip() and "{序号" not in pattern:
        return f"{number:0{width}d}"
    return sanitize_name(out, max_len=80, default=f"{number:0{width}d}")


@dataclass
class FolderNaming:
    pattern: str = DEFAULT_FOLDER_PATTERN
    start_at: int = 1
    date: str = ""

    def name_for(self, number: int, scheme_name: str, width: int = 2) -> str:
        return format_folder_name(self.pattern, number, scheme_name, width, self.date)


@dataclass
class Options:
    replace_name: bool = True
    replace_content: bool = True
    replace_subdirs: bool = True
    replace_pdf_metadata: bool = True
    case_sensitive: bool = True
    copy_other_files: bool = True
    naming: FolderNaming = field(default_factory=FolderNaming)


@dataclass
class GenerateResult:
    output_root: Path
    scheme_dirs: list[Path] = field(default_factory=list)
    files_written: int = 0
    replacements: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class GeneratorError(ValueError):
    """面向用户的可读错误。"""


def collect_templates(paths: list[str | Path]) -> list[TemplateItem]:
    """整理用户拖入的文件/文件夹：去重、忽略被其他已选文件夹包含的路径。"""
    items: list[TemplateItem] = []
    seen: set[str] = set()
    for raw in paths:
        p = Path(raw).expanduser().resolve()
        if not p.exists():
            raise GeneratorError(f"模板路径不存在：{p}")
        key = os.path.normcase(str(p))  # Windows 盘符/路径大小写不敏感
        if key in seen:
            continue
        seen.add(key)
        items.append(TemplateItem(path=p, is_dir=p.is_dir()))
    # 去掉被已选文件夹包含的子路径
    dirs = [i.path for i in items if i.is_dir]
    result = []
    for item in items:
        if any(item.path != d and d in item.path.parents for d in dirs):
            continue
        result.append(item)
    return result


def default_output_root(templates: list[TemplateItem]) -> Path:
    """默认输出根目录：模板同级的 output 文件夹。"""
    if not templates:
        return Path.cwd() / "output"
    return templates[0].path.parent / "output"


def apply_name_rules(text: str, rules: list[Rule], case_sensitive: bool = True,
                     is_folder: bool = False) -> str:
    """顺序执行文件名规则（可根据大小写开关匹配）。"""
    out = text
    for rule in rules:
        if not rule.affects_name() or not rule.old:
            continue
        if case_sensitive:
            out = out.replace(rule.old, rule.new)
        else:
            low = out.lower()
            old = rule.old.lower()
            if not old:
                continue
            start = 0
            chunks = []
            while True:
                idx = low.find(old, start)
                if idx < 0:
                    chunks.append(out[start:])
                    break
                chunks.append(out[start:idx])
                chunks.append(rule.new)
                start = idx + len(old)
            out = "".join(chunks)
    return sanitize_name(out, max_len=80 if is_folder else 120, default=text)


def unique_path(path: Path, is_dir: bool = False) -> Path:
    """同名冲突时自动加 _2、_3…，绝不覆盖。"""
    if not path.exists():
        return path
    stem, suffix = (path.name, "") if is_dir else (path.stem, path.suffix)
    parent = path.parent
    i = 2
    while True:
        cand = parent / (f"{stem}_{i}" if is_dir else f"{stem}_{i}{suffix}")
        if not cand.exists():
            return cand
        i += 1


def _content_rules(scheme: Scheme, options: Options) -> list[tuple[str, str]]:
    if not options.replace_content:
        return []
    return [
        (old, r.new)
        for r in scheme.rules if r.affects_content()
        for old in (r.old, *r.old_aliases)
    ]


def _name_rules(scheme: Scheme) -> list[Rule]:
    return [
        Rule(old=old, new=r.new, scope=r.scope, row=r.row)
        for r in scheme.rules if r.scope in ("两者", "文件名")
        for old in (r.old, *r.old_aliases)
    ]


def _apply_content(src: Path, dst: Path, ext: str, pairs: list[tuple[str, str]],
                   options: Options, result: GenerateResult) -> None:
    """按文件类型依次执行内容替换；任何异常都抛给上层记录，不静默损坏文件。"""
    if not pairs:
        shutil.copy2(src, dst)
        return
    if ext in OOXML_EXTS:
        cur = dst
        tmp = dst.with_name(dst.name + ".work")
        shutil.copy2(src, cur)
        for old, new in pairs:
            ctx = doc_engine.Context([(old, new)], case_sensitive=options.case_sensitive)
            n = doc_engine.process_ooxml(str(cur), str(tmp), ctx)
            result.replacements += max(n, ctx.total)
            for note in ctx.notes:
                result.warnings.append(f"{dst.name}：{note}")
            os.replace(tmp, cur)
        return
    if ext in LEGACY_EXTS:
        shutil.copy2(src, dst)
        for old, new in pairs:
            ctx = doc_engine.Context([(old, new)], case_sensitive=options.case_sensitive)
            n = doc_engine.process_legacy(str(dst), str(dst), ctx)
            result.replacements += max(n, ctx.total)
            for note in ctx.notes:
                result.warnings.append(f"{dst.name}：{note}")
            if ctx.final_path and Path(ctx.final_path).resolve() != dst.resolve():
                os.replace(ctx.final_path, dst)
        return
    if ext == ".pdf":
        n = pdf_engine.replace_pdf(
            src, dst, pairs,
            case_sensitive=options.case_sensitive,
            replace_metadata=options.replace_pdf_metadata,
        )
        result.replacements += n
        return
    shutil.copy2(src, dst)


def generate(
    templates: list[TemplateItem],
    schemes: list[Scheme],
    output_root: str | Path,
    options: Options | None = None,
    log: LogFn | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
    item_progress: Callable[[int, int, str], None] | None = None,
) -> GenerateResult:
    """按每组方案生成一套完整输出目录。

    cancel 返回 True 时立即停止并保留已完成的结果；
    item_progress 按「实际处理文件数」回调，便于界面平滑显示进度。
    """
    options = options or Options()
    if not templates:
        raise GeneratorError("请先添加模板文件或文件夹")
    if not schemes:
        raise GeneratorError("请先导入替换规则表，并确保至少有一组方案")

    root = Path(output_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    # 防止输出根目录落在某个模板文件夹内部导致递归复制
    for item in templates:
        if item.is_dir and root == item.path or (item.is_dir and item.path in root.parents):
            raise GeneratorError(
                f"输出根目录不能放在模板文件夹内部：{root}。请选择模板同级的其他目录。"
            )

    result = GenerateResult(output_root=root)
    name_rules = [_name_rules(s) for s in schemes]
    content_rules = [_content_rules(s, options) for s in schemes]
    total_steps = len(schemes)

    # 预估实际要处理的文件总数（用于按文件推进进度）
    per_scheme_files = 0
    for item in templates:
        if item.is_dir:
            per_scheme_files += sum(
                1 for p in item.path.rglob("*")
                if p.is_file() and not any(p.name.startswith(s) for s in SKIP_NAMES)
            )
        else:
            per_scheme_files += 1
    total_files = max(1, per_scheme_files * len(schemes))
    done_files = 0

    def emit(msg: str) -> None:
        if log:
            log(msg)

    def tick_file(name: str = "") -> None:
        nonlocal done_files
        done_files += 1
        if item_progress:
            item_progress(done_files, total_files, name)

    naming = options.naming
    width = max(2, len(str(max(1, naming.start_at + len(schemes) - 1))))

    cancelled = False
    for s_idx, scheme in enumerate(schemes):
        if cancel and cancel():
            cancelled = True
            break
        folder_name = naming.name_for(naming.start_at + s_idx, scheme.name, width)
        scheme_dir = unique_path(root / folder_name, is_dir=True)
        scheme_dir.mkdir(parents=True, exist_ok=True)
        result.scheme_dirs.append(scheme_dir)
        emit(f"[{scheme.index}/{total_steps}] 生成方案「{scheme.label}」→ {scheme_dir.name}")

        multi = len(templates) > 1
        for item in templates:
            if item.is_dir:
                # 单个文件夹：方案文件夹直接对应模板文件夹内部，保持原有目录结构；
                # 多个模板同时输入时，为每个文件夹单独建同名子目录，避免互相覆盖。
                if multi:
                    folder_name = (apply_name_rules(item.name, name_rules[s_idx],
                                                    options.case_sensitive, True)
                                   if options.replace_subdirs else item.name)
                    base = unique_path(scheme_dir / folder_name, is_dir=True)
                else:
                    base = scheme_dir
                base.mkdir(parents=True, exist_ok=True)
                # 预建空目录，保证没有文件的子文件夹也被保留
                for rel_dir in sorted(p for p in item.path.rglob("*") if p.is_dir()):
                    parts = rel_dir.relative_to(item.path).parts
                    mapped = [
                        apply_name_rules(part, name_rules[s_idx], options.case_sensitive, True)
                        if options.replace_subdirs else part
                        for part in parts
                    ]
                    d = base.joinpath(*mapped)
                    d.mkdir(parents=True, exist_ok=True)

                for src in sorted(p for p in item.path.rglob("*") if p.is_file()):
                    if cancel and cancel():
                        cancelled = True
                        break
                    parts = src.relative_to(item.path).parts
                    dir_parts = parts[:-1]
                    mapped_dirs = [
                        apply_name_rules(part, name_rules[s_idx], options.case_sensitive, True)
                        if options.replace_subdirs else part
                        for part in dir_parts
                    ]
                    dest_dir = base.joinpath(*mapped_dirs)
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    _process_one_file(
                        src, dest_dir, scheme, name_rules[s_idx], content_rules[s_idx],
                        options, result, emit, tick=lambda n=src.name: tick_file(n),
                    )
                if cancelled:
                    break
            else:
                if cancel and cancel():
                    cancelled = True
                    break
                stem, ext = os.path.splitext(item.name)
                ext = ext.lower()
                if ext not in SUPPORTED_EXTS:
                    msg = f"跳过不支持的散文件：{item.name}（仅支持 .xls/.xlsx/.doc/.docx/.pdf）"
                    result.warnings.append(msg)
                    emit("  ⚠ " + msg)
                    tick_file(item.name)
                    continue
                new_stem = apply_name_rules(stem, name_rules[s_idx], options.case_sensitive)
                dest = unique_path(scheme_dir / (new_stem + ext))
                try:
                    _apply_content(item.path, dest, ext, content_rules[s_idx],
                                   options, result)
                    result.files_written += 1
                    emit(f"  ✓ {item.name} → {dest.name}")
                except Exception as exc:
                    msg = f"{item.name} 处理失败：{exc}"
                    result.errors.append(msg)
                    emit("  ✗ " + msg)
                    if dest.exists():
                        dest.unlink(missing_ok=True)
                tick_file(item.name)
            if cancelled:
                break

        if progress:
            progress(s_idx + 1, total_steps, scheme.label)
        if cancelled:
            break

    if cancelled:
        result.warnings.append("已按用户要求取消生成，已完成的部分结果保留在输出目录中。")
        emit("⚠ 已取消生成")
    return result


def _process_one_file(
    src: Path,
    dest_dir: Path,
    scheme: Scheme,
    name_rules: list[Rule],
    pairs: list[tuple[str, str]],
    options: Options,
    result: GenerateResult,
    emit: LogFn | None,
    tick: Callable[[str], None] | None = None,
) -> None:
    if any(src.name.startswith(s) for s in SKIP_NAMES):
        return
    stem, ext = os.path.splitext(src.name)
    ext = ext.lower()
    if ext not in SUPPORTED_EXTS:
        if not options.copy_other_files:
            if tick:
                tick(src.name)
            return
        dest = unique_path(dest_dir / src.name)
        try:
            shutil.copy2(src, dest)
            result.files_written += 1
            if emit:
                emit(f"  · {src.name}（非支持格式，原样复制）")
        except Exception as exc:
            result.errors.append(f"{src.name} 复制失败：{exc}")
        if tick:
            tick(src.name)
        return

    new_stem = apply_name_rules(stem, name_rules, options.case_sensitive)
    dest = unique_path(dest_dir / (new_stem + ext))
    try:
        _apply_content(src, dest, ext, pairs, options, result)
        result.files_written += 1
        rel = dest.relative_to(dest_dir)
        if emit:
            emit(f"  ✓ {rel}")
    except Exception as exc:
        msg = f"{src.name} 处理失败：{exc}"
        result.errors.append(msg)
        if emit:
            emit("  ✗ " + msg)
        if dest.exists():
            dest.unlink(missing_ok=True)
    if tick:
        tick(src.name)
