"""任务导出/导入：JSON + templates 截图一起打包成 zip。"""
from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from model import load_task, save_task, validate_task


def export_task(task: dict, task_dir: Path, zip_path: str | Path) -> Path:
    """把任务 JSON 和 templates/ 里的截图打包成 zip。"""
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    task_dir = Path(task_dir)

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # 写入任务 JSON（放在根目录 task.json）
        zf.writestr("task.json", json.dumps(task, ensure_ascii=False, indent=2, default=str))
        # 写入 templates 里的所有截图
        templates_dir = task_dir / "templates"
        if templates_dir.exists():
            for f in templates_dir.rglob("*"):
                if f.is_file():
                    zf.write(f, f"templates/{f.name}")
        # 附带已关联的多轮输入内容表格
        sheet_rel = str(task.get("input_sheet", "") or "")
        if sheet_rel:
            sp = Path(sheet_rel)
            if not sp.is_absolute():
                sp = task_dir / sp
            if sp.is_file() and sp.suffix.lower() == ".xlsx":
                zf.write(sp, "input_sheet.xlsx")
    return zip_path


def import_task(source: str | Path, target_dir: Path) -> dict:
    """从 zip 或文件夹导入任务，还原 templates 到 target_dir。"""
    source = Path(source)
    target_dir = Path(target_dir)
    templates_dir = target_dir / "templates"
    templates_dir.mkdir(parents=True, exist_ok=True)

    if source.is_dir():
        # 文件夹导入：找 task.json 或 *.json
        json_files = list(source.glob("*.json"))
        if not json_files:
            raise ValueError("文件夹里没有找到任务 JSON 文件")
        task = load_task(json_files[0])
        src_templates = source / "templates"
        if src_templates.exists():
            for f in src_templates.glob("*.png"):
                (templates_dir / f.name).write_bytes(f.read_bytes())
        src_sheet = source / "input_sheet.xlsx"
        if src_sheet.is_file():
            dst = target_dir / "input_sheet.xlsx"
            dst.write_bytes(src_sheet.read_bytes())
            task["input_sheet"] = str(dst)
    elif source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as zf:
            names = zf.namelist()
            json_name = "task.json" if "task.json" in names else next(
                (n for n in names if n.endswith(".json")), None)
            if not json_name:
                raise ValueError("压缩包里没有找到任务 JSON 文件")
            task = json.loads(zf.read(json_name).decode("utf-8"))
            # 还原模板
            for n in names:
                if n.startswith("templates/") and n.lower().endswith((".png", ".jpg", ".jpeg")):
                    fname = Path(n).name
                    (templates_dir / fname).write_bytes(zf.read(n))
            # 还原多轮输入内容表格
            if "input_sheet.xlsx" in names:
                sheet_path = target_dir / "input_sheet.xlsx"
                sheet_path.write_bytes(zf.read("input_sheet.xlsx"))
                task["input_sheet"] = str(sheet_path)
    else:
        raise ValueError("请选择 zip 压缩包或任务文件夹")

    ok, err = validate_task(task)
    if not ok:
        raise ValueError(f"任务文件无效：{err}")

    # 重新定位模板与粘贴全图路径：无论原来是什么路径，都指向当前任务目录的 templates/
    reloc_keys = ("template", "capture_full", "capture_marked", "capture_orig")
    for step in task.get("steps", []):
        for key in reloc_keys:
            rel = step.get(key)
            if rel and str(rel).replace("\\", "/").startswith("templates/"):
                step[key] = f"templates/{Path(rel).name}"
        positions = step.get("loop_positions")
        if isinstance(positions, dict):
            for pos in positions.values():
                if not isinstance(pos, dict):
                    continue
                for key in reloc_keys:
                    rel = pos.get(key)
                    if rel and str(rel).replace("\\", "/").startswith("templates/"):
                        pos[key] = f"templates/{Path(rel).name}"
    return task
