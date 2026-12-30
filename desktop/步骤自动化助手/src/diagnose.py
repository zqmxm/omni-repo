"""排查包自动诊断引擎：把「为什么不行」直接写进排查包最前面。

设计目标：发来排查包就能立刻看到结论，不用逐行翻几百条事件和截图。
- 显式失败：step_fail / action_*_fail / run_exception / run_end(failed>0)
- 隐性异常：运行统计成功，但录制拼音草稿残留、漏录关窗、上传数量不符等
- 每条结论给出：最可能原因 + 判定依据（关键分数/轮次/对比）+ 可操作建议 + 证据截图

纯标准库实现，既被 runlog.export_bundle 调用，也可单独命令行诊断任意新旧排查包：
    python diagnose.py 排查包_xxx.zip
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

FAIL_KINDS = {
    "step_fail", "action_click_fail", "action_upload_fail", "action_input_fail",
    "step_exception", "run_exception", "ui_failure_choice",
}

NOISE_KINDS = {
    "step_start", "step_ok", "match_ok", "action_click_start", "action_click_ok",
    "action_upload_start", "file_dialog_autofill", "action_upload", "action_input",
    "action_key", "action_wait", "action_url", "input_override", "ui_save_step",
    "ui_info", "ui_add_step", "ui_move_step", "ui_delete_step", "session_start",
    "session_end", "match_attempt", "action_window_open",
}

IMPORTANT_KINDS = {
    "run_start", "run_end", "run_stop", "run_exception", "step_fail",
    "step_exception", "action_click_fail", "action_upload_fail", "action_input_fail",
    "action_verify_fail", "scene_drift", "match_hover_retry", "ui_failure_choice",
    "ui_record_events", "ui_record_done", "ui_run_click", "ui_import_input_sheet",
    "ui_generate_input_sheet", "paste_row_right_click_warning", "paste_row_warning",
    "paste_row_menu_converted", "paste_row_move", "row_menu_popup",
    "auto_clipboard_input_learned", "auto_clipboard_input",
    "auto_skip_enabled", "auto_failure_choice", "ui_auto_skip_change",
    "sheet_auto_scroll", "sheet_keyboard_nav", "row_height_detect_fail", "dynamic_content_anchor_pass",
}


def _f(s: str, pat: str, default: float | None = None) -> float | None:
    m = re.search(pat, s)
    if not m:
        return default
    try:
        return float(m.group(1))
    except ValueError:
        return default


def _parse_events(raw_events: list[dict]) -> list[dict]:
    """给每条事件补上 loop / step / idx 字段，便于精准定位。"""
    out = []
    loop = step = 0
    for i, e in enumerate(raw_events):
        rec = dict(e)
        d = str(rec.get("detail", ""))
        ml = re.search(r"第\s*(\d+)\s*轮", d)
        if ml:
            loop = int(ml.group(1))
        ms = re.search(r"第\s*(\d+)\s*步", d)
        if ms:
            step = int(ms.group(1))
        rec["_idx"] = i
        rec["_loop"] = loop
        rec["_step"] = step
        out.append(rec)
    return out


def _scores(detail: str) -> dict:
    """从失败描述里抽取各项识图分数。"""
    return {
        "tpl": _f(detail, r"模板\s*([\d.]+)"),
        "ctx": _f(detail, r"上下文\s*([\d.]+)"),
        "ring": _f(detail, r"外圈\s*([\d.]+)"),
        "anchor": _f(detail, r"落点\s*([\d.]+)"),
        "ring_corr": _f(detail, r"紧邻外圈不一致\(相关([^,]+)"),
        "ring_bad": _f(detail, r"紧邻外圈不一致\([^,]+,\s*差异占比([^)]+)\)"),
        "best": _f(detail, r"最高相似度低于\s*([\d.]+)"),
        "best_got": _f(detail, r"比例[\d.]+\s*得分\s*([\d.]+)"),
        "drift": _f(detail, r"相似度仅\s*([\d.]+)"),
    }


def _locate_text(ev: dict) -> str:
    if ev.get("_loop") and ev.get("_step"):
        return f"第 {ev['_loop']} 轮 · 第 {ev['_step']} 步"
    if ev.get("_step"):
        return f"第 {ev['_step']} 步"
    return "未知步骤"


def _read_zip_json(zf: zipfile.ZipFile, names: list[str], suffix: str) -> dict | list | None:
    for n in names:
        if n.endswith(suffix):
            try:
                return json.loads(zf.read(n).decode("utf-8"))
            except Exception:
                continue
    return None


def _read_zip_text(zf: zipfile.ZipFile, names: list[str], suffix: str) -> str:
    for n in names:
        if n.endswith(suffix):
            try:
                return zf.read(n).decode("utf-8", errors="replace")
            except Exception:
                continue
    return ""


def _record_events(evs: list[dict]) -> list[tuple[dict, dict]]:
    """返回所有录制原始动作明细 (事件, extra)。"""
    found = []
    for e in evs:
        if e.get("kind") == "ui_record_events":
            ex = e.get("extra") or {}
            for item in (ex.get("events") or []):
                if isinstance(item, dict):
                    found.append((e, item))
    return found


def _is_pinyin_draft(s: str) -> bool:
    """纯 ASCII 小写连续拼音草稿（如 ffff / fghhhhh / jjjj / fghhhhhhkkjkj）。"""
    s = (s or "").strip()
    return bool(re.fullmatch(r"[a-z]{3,24}", s))


def _has_cjk(s: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def _last_run_first_failure(evs: list[dict]) -> tuple[dict | None, dict]:
    """定位最后一次运行中的首个失败事件，并统计该次运行的成功情况。"""
    starts = [i for i, e in enumerate(evs) if e.get("kind") == "run_start"]
    begin = starts[-1] if starts else 0
    seg = evs[begin:]
    fail = None
    for e in seg:
        if e.get("kind") in FAIL_KINDS:
            # ui_failure_choice 只是用户的选择，若后面紧跟 step_fail 用 step_fail 更完整
            if e.get("kind") == "ui_failure_choice":
                continue
            fail = e
            break
    if fail is None:
        for e in seg:
            if e.get("kind") == "ui_failure_choice":
                fail = e
                break
    if fail is None:
        for e in seg:
            if e.get("kind") == "run_end":
                st = e.get("extra") or {}
                try:
                    if int(st.get("failed", 0)) > 0:
                        fail = e
                        break
                except (TypeError, ValueError):
                    pass
    ctx = {
        "run_start": next((e for e in seg if e.get("kind") == "run_start"), None),
        "run_end": next((e for e in reversed(seg) if e.get("kind") == "run_end"), None),
        "seg": seg,
        "before_ok": 0,
        "retries": 0,
    }
    if fail is not None:
        fi = fail["_idx"]
        ctx["before_ok"] = sum(1 for e in seg if e["_idx"] < fi and e.get("kind") == "step_ok")
        ctx["retries"] = sum(1 for e in seg if e["_idx"] < fi and e.get("kind") == "action_verify_fail")
    return fail, ctx


def _step_config(task: dict, step_no: int) -> dict:
    steps = (task or {}).get("steps") or []
    if 1 <= step_no <= len(steps):
        return steps[step_no - 1] if isinstance(steps[step_no - 1], dict) else {}
    return {}


def _classify(fail: dict | None, evs: list[dict], ctx: dict,
              task: dict, zip_names: list[str], logs_text: str) -> dict:
    """根据事件规则库给出结论。返回 dict(title, cause, evidence, advice, tag, level)。"""
    seg = ctx["seg"]

    # ---- 0. 程序级异常（优先级最高）----
    exc = next((e for e in seg if e.get("kind") in ("run_exception", "step_exception")), None)
    if exc is None and ("Traceback" in logs_text or "TclError" in logs_text):
        exc = {"kind": "exception_in_log", "detail": "运行日志中出现 Traceback/TclError", "_loop": 0, "_step": 0}
    if exc is not None:
        return {
            "tag": "程序异常", "level": "ERROR",
            "title": f"{_locate_text(exc)} 程序报错中断",
            "cause": "软件内部抛出异常（常见于界面按钮回调、TclError 或路径/中文编码问题），不是目标窗口本身的问题。",
            "evidence": exc["detail"][:600],
            "advice": "① 把本排查包发来定位具体异常堆栈；② 先更新到最新版；③ 若是在切换步骤/导出时出现，避免连续快速点击按钮。",
        }

    # ---- 1. 点「运行」后毫无反应 ----
    run_clicks = [e for e in evs if e.get("kind") == "ui_run_click"]
    if run_clicks and not [e for e in seg if e.get("kind") == "run_start"]:
        last_click = run_clicks[-1]
        after = [e for e in evs if e["_idx"] > last_click["_idx"] and e.get("kind") != "ui_export_bundle"]
        if not any(e.get("kind") in ("run_start", "step_start") for e in after[:6]):
            return {
                "tag": "点运行没反应", "level": "ERROR",
                "title": "点了「运行」，但任务没有启动",
                "cause": "运行按钮的回调在进入执行前就失败或被拦截，通常是步骤编辑区有未提交内容/按钮状态未刷新导致的界面异常。",
                "evidence": f"最后一次点击运行：{last_click['time']} {last_click['detail'][:200]}；之后没有任何 run_start/step_start 事件。",
                "advice": "① 先点「💾 保存并下一步」或空白处提交当前编辑；② 关掉软件重开再运行；③ 仍不行把本包发来查具体异常。",
            }

    # ---- 1.5 模板框在逐轮变化的数据文字上（站点名/编号/金额）----
    if fail is not None and "识图复核未通过" in fail["detail"]:
        sc0 = _scores(fail["detail"])
        clip_changes = [e for e in seg if e.get("kind") == "auto_clipboard_input"]
        dyn_ok = [e for e in seg if e.get("kind") == "dynamic_content_anchor_pass"]
        if (clip_changes and sc0["tpl"] is not None and 0.60 <= sc0["tpl"] <= 0.95
                and sc0["ctx"] is not None and 0.30 <= sc0["ctx"] <= 0.65
                and not dyn_ok):
            return {
                "tag": "模板含逐轮变化文字（旧版误拦）", "level": "ERROR",
                "title": f"{_locate_text(fail)} 框选模板是列表里会随轮次变化的文字，被识图复核拦下",
                "cause": ("多轮运行按名称逐行搜索时，列表行里的站点名/编号/金额每轮都不同；"
                          "录制时框选的那一小块恰好是这些文字，换词后模板分、上下文与紧邻外圈一起下降，"
                          "但页面结构（工具栏、列宽、行高、窗口位置）其实没变，正确动作仍是点同一落点。"),
                "evidence": (f"模板 {sc0['tpl']} / 上下文 {sc0['ctx']} / 外圈 {sc0['ring']} / 落点 {sc0['anchor']}；"
                             f"本轮已自动改用最近复制的内容作为搜索词 {len(clip_changes)} 次；\n"
                             f"{fail['detail'][:400]}"),
                "advice": ("① 升级到 v0.0.60 及以上：新增「同场景·录制落点」严格兜底，"
                           "只有同页面结构 + 落点周围结构一致时才按录制落点放行，不会盲点；"
                           "② 或把该步重新框选到不会随内容变化的固定元素（如列标题、按钮边框）；"
                           "③ 临时应急可取消该步「识图复核」用录制落点直接定位。"),
            }

    # ---- 2. 识图复核误拦（悬停/按钮态变色）----
    if fail is not None and "识图复核未通过" in fail["detail"] and "紧邻外圈不一致" in fail["detail"]:
        sc = _scores(fail["detail"])
        good_core = (
            (sc["tpl"] is None or sc["tpl"] >= 0.75)
            and (sc["ctx"] is None or sc["ctx"] >= 0.55)
            and (sc["anchor"] is None or sc["anchor"] >= 0.65)
            and (sc["ring_corr"] is None or sc["ring_corr"] >= 0.82)
            and (sc["ring_bad"] is None or sc["ring_bad"] <= 0.98)
        )
        if good_core:
            bad_pct = f"{sc['ring_bad'] * 100:.1f}%" if sc["ring_bad"] is not None else "见详情"
            corr = f"{sc['ring_corr']:.4f}" if sc["ring_corr"] is not None else "≈1.0"
            heavy = sc["ring_bad"] is not None and sc["ring_bad"] > 0.65
            drift = next((e for e in seg if e.get("kind") == "scene_drift"), None)
            drift_note = ""
            if drift is not None:
                dv = _f(drift["detail"], r"相似度\s*([\d.]+)")
                drift_note = f"\n画面整体比对相似度 {dv}（上一步可能有新窗口/页面切换，也可能是按钮态大面积变色带偏整体比对）。"
            if heavy:
                return {
                    "tag": "目标周边大面积变色", "level": "ERROR",
                    "title": f"{_locate_text(fail)} 目标/周边颜色明显变化，识图复核阻止点击",
                    "cause": ("框选区域本身和落点都与截图高度吻合，但紧邻外圈有大面积颜色变化（常见于按钮悬停/按下态、"
                              "关闭按钮由暗变亮、上传按钮 hover 态灰蓝、或相邻窗口/页面切换），识图复核为避免点错而拦住。"),
                    "evidence": (f"模板 {sc['tpl']} / 上下文 {sc['ctx']} / 外圈 {sc['ring']} / 落点 {sc['anchor']}；"
                                 f"紧邻外圈相关 {corr}、差异占比 {bad_pct}；连续拦截 {ctx['retries']} 次；"
                                 f"此前同流程已成功 {ctx['before_ok']} 步。{drift_note}\n首次失败原文：{fail['detail'][:500]}"),
                    "advice": ("① 若只是按钮悬停/高亮变色：该步取消「识图复核」或降低置信度后重跑；"
                               "② 若上一步确实打开了新窗口：先关闭/切回目标页面，并在上一步后加 2~3 秒等待；"
                               "③ 若按钮颜色本身变了（如关闭 X 变亮）：删除该步重新截图框选，用最新版模板。"),
                }
            return {
                "tag": "识图复核过严（悬停变色）", "level": "ERROR",
                "title": f"{_locate_text(fail)} 识图复核误拦：按钮悬停/焦点态变色",
                "cause": ("目标已准确找到，模板、上下文、外圈和落点全部吻合，只是按钮处于悬停/选中态时紧邻外圈颜色变化，"
                          "被识图复核当成「不是同一目标」拦住，所以看起来像点不动/没反应。"),
                "evidence": (f"模板 {sc['tpl']} / 上下文 {sc['ctx']} / 外圈 {sc['ring']} / 落点 {sc['anchor']}；"
                             f"紧邻外圈相关 {corr}、差异占比 {bad_pct}；连续拦截 {ctx['retries']} 次；"
                             f"此前同流程已成功 {ctx['before_ok']} 步。{drift_note}\n首次失败原文：{fail['detail'][:500]}"),
                "advice": ("① 这是复核过严，不是找不到图：在对应步骤把「识图复核」取消勾选，或把置信度调到 0.6~0.7 后重跑；"
                           "② 或在按钮未悬停的默认状态重新截图框选；③ 循环后几轮才出现，多为鼠标留在按钮上产生的 hover 态，关复核最快。"),
            }

    # ---- 3.14 v0.0.67 及更早：目标格靠下时右键菜单上翻并被顶到屏幕顶部 ----
    shifted_menu = [e for e in seg
                    if e.get("kind") == "row_menu_cell_click"
                    and "平移" in (e.get("detail") or "")]
    prior_menu = ([e for e in shifted_menu if e.get("time", "") <= fail.get("time", "")]
                  if fail is not None else [])
    if (fail is not None and prior_menu
            and any(k in fail["detail"] for k in ("识图复核未通过", "周围环境不一致", "纯色"))):
        menu_click = prior_menu[-1]
        m = re.search(r"平移\s*(\d+)px", menu_click["detail"] or "")
        dy = int(m.group(1)) if m else 0
        if dy >= 400:
            return {
                "tag": "右键菜单上翻并被顶到屏幕顶部（v0.0.67 及更早）", "level": "ERROR",
                "title": "目标行靠下时右键菜单整体翻到上方，复制/粘贴菜单项被识图复核拦下并跳步",
                "cause": ("WPS/Excel 在靠近屏幕底部的单元格上弹右键菜单时，菜单会向上翻转并被顶部钳位，"
                          "菜单项实际落在录制锚点上方 160~450px；旧版按目标格下移量把识图搜索窗口"
                          "往下平移，或即使菜单项仍在搜索框内，菜单外表格背景/行号与录制时完全不同"
                          "（上下文相关降到 0.26~0.28），被旧阈值 0.55 拦下并自动跳过，"
                          "导致该行没有复制或粘贴成功（统计仍显示失败 0、仅少量跳过）。"),
                "evidence": (f"前置右键点击：{menu_click['detail'][:200]}；\n"
                             f"菜单项识图失败：{fail['detail'][:260]}"),
                "advice": ("① 升级到 v0.0.68 及以上：菜单项步骤同时覆盖「翻转后顶部位置」与「顺移后位置」，"
                           "并以「菜单项模板 + 紧邻菜单行外圈 + 落点局部」三项强一致放行同一菜单项，"
                           "不再依赖菜单外背景上下文阈值；② 无需重新录制任务。"),
            }

    # ---- 3. 录制的纯色空白区域误拦 ----
    if fail is not None and "识图复核未通过" in fail["detail"]:
        sc = _scores(fail["detail"])
        if (sc["ctx"] is not None and sc["ctx"] < 0.35) or "录制的步骤" in fail["detail"] and (sc["ctx"] is None or sc["ctx"] < 0.55):
            return {
                "tag": "纯色区域/录制步骤误拦", "level": "ERROR",
                "title": f"{_locate_text(fail)} 截图区域几乎是纯色，周围没有可比对的参照",
                "cause": ("框选处是大片纯色空白（或录制的空白落点），上下文分数天然很低，识图复核拿不到足够特征而拒绝点击；"
                          "实际目标位置并没有变。"),
                "evidence": f"模板 {sc['tpl']} / 上下文 {sc['ctx']} / 外圈 {sc['ring']} / 落点 {sc['anchor']}；\n{fail['detail'][:500]}",
                "advice": ("① 该步取消勾选「识图复核」，用录制落点直接定位；"
                           "② 或重新框选，把图标/按钮边缘一起框进去（少带大片纯色背景）。"),
            }

    # ---- 3.7 v0.0.53 Shift+F10 菜单位置偏移 ----
    popup = next((e for e in reversed(seg) if e.get("kind") == "row_menu_popup"), None)
    if fail is not None and popup is not None:
        pstep, fstep = popup.get("_step"), fail.get("_step")
        if pstep is not None and fstep == pstep + 1:
            return {
                "tag": "键盘菜单位置偏移（v0.0.53 旧版）", "level": "ERROR",
                "title": f"{_locate_text(fail)} 右键菜单位置与录制时不一致，菜单项模板找不到",
                "cause": ("v0.0.53 用 Shift+F10 弹出键盘菜单，其横向位置比录制时的鼠标右键菜单偏移约 180 像素、"
                          "高亮态也不同，紧随其后的「复制 / 匹配目标格式」菜单项模板按录制落点找不到。"),
                "evidence": f"菜单弹出事件：{popup['detail'][:200]}\n首次失败：{fail['detail'][:400]}",
                "advice": ("① 升级到 v0.0.54 及以上：软件改为「按表格行高把鼠标移到本轮目标格 → 真实鼠标右键单击」，"
                           "菜单位置与录制完全一致，完整保留匹配目标格式；"
                           "② 无需重新录制，也无需手动改第 3/4 步配置。"),
            }

    # ---- 3.8 旧版臆测「滚轮 1 格 = 3 行」，实际表格没滚，逐行复制回跳 ----
    scrolls = [e for e in seg if e.get("kind") == "sheet_auto_scroll"]
    legacy_scroll = next((e for e in scrolls
                          if (e.get("extra") or {}).get("clicks")
                          and (e.get("extra") or {}).get("view_rows")
                          == (e.get("extra") or {}).get("clicks", 0) * 3
                          and "measured_err" not in (e.get("extra") or {})), None)
    if legacy_scroll is not None:
        sx = legacy_scroll["extra"]
        bad_row = next((e for e in seg if e.get("kind") == "row_menu_cell_click"
                        and (e.get("extra") or {}).get("loop") == sx.get("loop")
                        and (e.get("extra") or {}).get("view_rows")), None)
        return {
            "tag": "逐行滚动臆测导致回跳（v0.0.60 及更早）", "level": "ERROR",
            "title": f"第 {sx.get('loop')} 轮起逐行复制回跳到上面几行，滚轮实际没生效",
            "cause": ("旧版硬编码「滚轮 1 格 = 3 行」，滚动后直接把落点减 3 行，从不验证表格是否真的滚动。"
                      "WPS/Excel 每格滚动行数取决于系统鼠标设置，焦点不在表格时滚轮还可能完全无效；"
                      "于是目标第 N 行被扣成第 N-3 行，表现为「刚跑完第 8 行，下一轮又回去复制第 6 行」。"
                      "连带右键菜单位置偏低向上翻转，菜单项识图失败被自动跳过。"),
            "evidence": (f"滚动事件：{legacy_scroll['detail'][:300]}（view_rows={sx.get('view_rows')} "
                         f"= clicks {sx.get('clicks')} × 3，属臆测值，无实测字段）；\n"
                         + (f"该轮落点事件：{bad_row['detail'][:300]}\n" if bad_row else "")
                         + (f"首次失败：{fail['detail'][:300]}" if fail else "本次未出现显式失败事件")),
            "advice": ("① 升级到 v0.0.61 及以上：滚动前后对表格内容带做半行步长平移比对，实测真实滚动行数；"
                       "滚轮连续无效时自动改用键盘 ↓ 逐行推动视图，直到目标行回到录制落点附近，"
                       "绝不凭空扣行；② 无需重新录制，也无需改表格或步骤配置。"),
        }

    # ---- 3.8.5 v0.0.62 复制虚线框被误认成活动单元格：前几轮重复复制上一行 ----
    navs = [e for e in seg if e.get("kind") == "sheet_keyboard_nav"]
    if len(navs) >= 2:
        pts = []
        for e in navs:
            ex = e.get("extra") or {}
            xy = ex.get("active_xy") or []
            if len(xy) == 2:
                pts.append((int(ex.get("loop") or 0), float(xy[1]),
                            float(ex.get("row_h") or 80), int(ex.get("shift_rows") or 0)))
        stuck_nav = sum(1 for a, b in zip(pts, pts[1:])
                        if b[0] == a[0] + 1 and b[3] > a[3]
                        and abs(b[1] - a[1]) <= 0.75 * b[2])
        if stuck_nav >= 1:
            return {
                "tag": "复制虚线框被误认成活动单元格，前几轮重复复制同一行（v0.0.62）",
                "level": "ERROR",
                "title": "键盘导航后落点仍停在旧复制框，连续重复复制同一行",
                "cause": ("上一轮复制后 Excel 会留下绿色复制虚线框，与新选中格边框同色；"
                          "旧版只取最上方的第一对边框作为活动单元格，把旧复制框当成新目标，"
                          "于是第 2 轮重复复制 B1、第 3 轮点错行，等虚线框消失后才恢复正常。"),
                "evidence": "；".join(f"第 {lp} 轮目标第 {sr + 1} 行，实测中心 y={y:.0f}（行高 {rh:.0f}）"
                                     for lp, y, rh, sr in pts[:5]),
                "advice": ("① 升级到 v0.0.63 及以上：收集全部同色边框对，按本轮目标行就近选择活动单元格；"
                           "② 无需重新录制，也无需改动步骤或表格。"),
            }

    # ---- 3.9 v0.0.61 滚动到底被夹死：连续多轮点同一格、反复复制同一个名称 ----
    clicks = [e for e in seg if e.get("kind") == "row_menu_cell_click"
              and (e.get("extra") or {}).get("shift_y", 0) > 0]
    if len(clicks) >= 3:
        by_loop: dict[int, set[tuple]] = {}
        for e in clicks:
            ex = e.get("extra") or {}
            by_loop.setdefault(int(ex.get("loop") or 0), set()).add(
                tuple(ex.get("xy") or ()))
        stuck = [lp for lp, pts in by_loop.items() if len(pts) == 1]
        if len(stuck) >= 3:
            sample = next(e for e in clicks if int((e.get("extra") or {}).get("loop") or 0) == stuck[0])
            sx = sample.get("extra") or {}
            return {
                "tag": "滚动落点被安全底夹死，一直复制同一格（v0.0.61 及更早）", "level": "ERROR",
                "title": f"第 {stuck[0]}～{stuck[-1]} 轮连续点击同一位置 {list(next(iter(by_loop[stuck[0]])))}，反复复制同一行",
                "cause": ("旧版按「目标行 - 实测滚动行数」换算像素落点并夹到屏幕菜单安全底。"
                          "当表格滚轮无效、键盘焦点不在表格或平移比对误差过大时，实测滚动行数恒为 0，"
                          "行偏移被夹死在 scroll_limit-ey（约 8 行），于是后面每一轮都点同一格，"
                          "虽然每步都显示成功，却一直复制同一个名称。"),
                "evidence": (f"连续 {len(stuck)} 轮同坐标：{sample['detail'][:300]}；"
                             + (f"首次失败：{fail['detail'][:300]}" if fail else "全程无显式失败，属隐性错行")),
                "advice": ("① 升级到 v0.0.62 及以上：改为键盘精确导航（Ctrl+Home → 右到录制列 → ↓到目标行），"
                           "再识别活动单元格边框中心做真实右键，行数由表格编辑器保证，不再受滚轮/安全底夹死；"
                           "② 无需重新录制，也无需改表格或步骤配置。"),
            }

    # ---- 3.11 任务栏图标运行态外圈变化被误拦（v0.0.62 及更早）----
    if fail is not None and "紧邻外圈不一致" in fail["detail"]:
        sc = _scores(fail["detail"])
        ym = re.search(r"\((\d+)\s*,\s*(\d+)\)", fail["detail"])
        taskbar_y = bool(ym and int(ym.group(2)) >= 1550)
        if (taskbar_y and (sc["tpl"] or 0) >= 0.72 and (sc["ctx"] or 0) >= 0.65
                and (sc["ring"] or 0) >= 0.55):
            return {
                "tag": "任务栏图标运行态变化被误拦（v0.0.62 及更早）",
                "level": "ERROR",
                "title": f"{_locate_text(fail)} 任务栏图标核心已匹配，却因外圈状态条变化被拦截",
                "cause": ("任务栏图标在「已运行/未运行」之间切换时，底部状态条与相邻图标变化"
                          "会让紧邻外圈坏点升到 0.32~0.35，超过默认 10% 阈值；图标本身与上下文高度一致。"),
                "evidence": (f"模板 {sc['tpl']} / 上下文 {sc['ctx']} / 外圈 {sc['ring']} / 落点 {sc['anchor']}；"
                             + fail["detail"][:350]),
                "advice": ("① 升级到 v0.0.63 及以上：任务栏区域高核心分+上下文一致时自动补偿运行态外圈；"
                           "② 若暂不升级，可先把目标程序窗口打开/固定在任务栏原位再运行。"),
            }

    # ---- 3.12 任务栏图标重排/色偏补偿误点相邻图标（v0.0.63 及更早）----
    tb_wrong = []
    for e in seg:
        if e.get("kind") != "match_ok" or "任务栏图标" not in e.get("detail", ""):
            continue
        xy = (e.get("extra") or {}).get("click_xy") or []
        if len(xy) != 2 or xy[1] < 1550:
            continue
        sm = re.search(r"第\s*(\d+)\s*步", e.get("detail", ""))
        if not sm:
            continue
        prefix = f"第 {sm.group(1)} 步"
        st = next((s for s in seg if s.get("kind") == "step_start"
                   and (s.get("detail", "").startswith(prefix)
                        or f"· {prefix}" in s.get("detail", ""))), None)
        if not st:
            continue
        cfg = (st.get("extra") or {}).get("config") or {}
        ra = cfg.get("recorded_anchor") or []
        if len(ra) >= 4 and ra[2] > 0:
            ax = ra[0] * 2880.0 / ra[2]
            if abs(xy[0] - ax) > 120:
                tb_wrong.append((sm.group(1), int(xy[0]), int(ax)))
    if tb_wrong:
        return {
            "tag": "任务栏图标重排导致点中相邻图标（v0.0.63 及更早）",
            "level": "ERROR",
            "title": "任务栏图标运行态补偿放行了相邻图标，实际点到了别的程序",
            "cause": ("Windows 任务栏图标会随固定/运行分组整体重排，录制落点已偏移 ~200px；"
                      "v0.0.63 仅按整块背景与外圈色差补偿，未核对图标本身，于是把相邻图标当成目标，"
                      "表现为点任务栏切不出目标窗口、后续页面/表格步骤连锁跳过。"),
            "evidence": "；".join(f"第 {s} 步实际点 x={x}，录制落点 x={a}（偏移 {x - a:+d}px）"
                                 for s, x, a in tb_wrong[:6]),
            "advice": ("① 升级到 v0.0.64 及以上：按图标中心 60% 核心相关度认图标（真图标 0.95~0.98，"
                       "相邻 <=0.72），并在整个任务栏条带内重排兜底；② 无需重新录制任务。"),
        }

    # ---- 3.13 v0.0.65 及更早：Ctrl+A 等按键让表格视图滚动跳行，后续粘贴落到别的行 ----
    ctrl_a = [e for e in seg if e.get("kind") == "step_ok"
              and "ctrl+a" in (e.get("detail") or "").lower()]
    cell_fail = [e for e in seg if e.get("kind") in ("action_verify_fail", "action_click_fail")
                 and ctrl_a and e.get("time", "") > ctrl_a[0].get("time", "")]
    if ctrl_a and cell_fail:
        return {
            "tag": "表格按键导致视图滚动跳行（v0.0.65 及更早）", "level": "ERROR",
            "title": "Ctrl+A 选中整列后表格自动滚到数据末尾，后续复制被拦、粘贴落到了别的行",
            "cause": ("WPS/Excel 在单元格上按 Ctrl+A 会选中整列并自动滚动到数据区末尾，"
                      "而旧版后续步骤仍按录制时的屏幕坐标点击：视图已滚走导致右键复制识图失败被跳过，"
                      "最后粘贴按旧坐标点到了滚动后的行（如第 17 行）而不是目标行，统计仍显示多数步骤成功。"),
            "evidence": (f"按键步骤：{ctrl_a[0]['detail'][:160]}；\n"
                         f"随后识图失败：{cell_fail[0]['detail'][:220]}"),
            "advice": ("① 升级到 v0.0.66 及以上：逐行复制/粘贴链路的表格单元格步骤优先通过"
                       "Excel/WPS 自身的 COM 接口精确选中目标行列并读取真实屏幕坐标，"
                       "无 COM 时再按「Ctrl+Home 归零 + 键盘导航」兜底，按键后立即清空定位缓存，"
                       "不再依赖视图未滚动或按像素周期猜行高/列号；"
                       "② 无需重新录制任务，也不要在表格单元格步骤里额外录制 Ctrl+A。"),
        }

    # ---- 4. 场景漂移 / 被其他窗口遮挡 ----
    drift = next((e for e in seg if e.get("kind") == "scene_drift"), None)
    if fail is not None and (drift is not None or "画面整体比对" in fail["detail"]
                             or "周围环境不一致" in fail["detail"] or "开启新窗口" in fail["detail"]):
        sc = _scores(fail["detail"])
        ratio = sc["drift"] or (_f(drift["detail"], r"相似度\s*([\d.]+)") if drift else None)
        return {
            "tag": "画面切换/窗口遮挡", "level": "ERROR",
            "title": f"{_locate_text(fail)} 当前屏幕与截图时不是同一个画面",
            "cause": ("上一步打开了新窗口、切换了页面或最小化/最大化了窗口，目标被挡住或位置变化，识图复核为防止点错而停住。"),
            "evidence": (f"画面整体相似度：{ratio if ratio is not None else '见详情'}（明显低于同一界面）；"
                         f"模板 {sc['tpl']} / 上下文 {sc['ctx']} / 落点 {sc['anchor']}；\n"
                         + (f"场景漂移事件：{drift['detail'][:300]}\n" if drift else "")
                         + f"首次失败：{fail['detail'][:400]}"),
            "advice": ("① 确认运行前已回到截图时的界面，关闭/最小化挡住目标的窗口；"
                       "② 若上一步是新开窗口，把该步之后的等待秒数加长到 2~3 秒；"
                       "③ 录制生成的步骤请从录制开始到结束保持同一操作路径，必要时重新录制。"),
        }

    # ---- 5. 找不到图片模板 ----
    if fail is not None and ("未找到图片模板" in fail["detail"] or "图片匹配失败" in fail["detail"]
                             or "最高相似度低于" in fail["detail"]):
        sc = _scores(fail["detail"])
        return {
            "tag": "找不到截图模板", "level": "ERROR",
            "title": f"{_locate_text(fail)} 全屏搜索不到框选的图片",
            "cause": ("目标窗口/页面还没打开或已变化，或框选的截图带了悬停高亮/DPI 缩放差异，导致相似度低于阈值。"),
            "evidence": (f"阈值 {sc['best']}，实际最高相似度 {sc['best_got']}；\n{fail['detail'][:500]}"),
            "advice": ("① 检查目标窗口是否已打开、是否被遮挡；② 上一步加等待秒数等页面加载；"
                       "③ 重新截图并框得更贴近图标本身（少带易变的高亮背景）；④ 临时把置信度调低到 0.6~0.7 试跑。"),
        }

    # ---- 6. 上传失败 ----
    if fail is not None and (fail.get("kind") == "action_upload_fail" or "上传" in fail["detail"]
                             and ("失败" in fail["detail"] or "未找到" in fail["detail"])):
        return {
            "tag": "上传失败", "level": "ERROR",
            "title": f"{_locate_text(fail)} 文件/文件夹上传未完成",
            "cause": "系统「选择文件」窗口未自动接入本步文件夹，或粘贴路径后文件列表未正确选中。",
            "evidence": fail["detail"][:600],
            "advice": ("① 确认该步已选好上传文件夹、文件夹里确有文件；② 点击打开「选择文件」时不要手动操作，让软件自动接入；"
                       "③ 若勾了「一次上传全部」，确认窗口支持多选；④ 若是界面变化，重新截图框选上传按钮。"),
        }

    # ---- 7. 输入文字失败 ----
    if fail is not None and (fail.get("kind") == "action_input_fail" or "输入文字失败" in fail["detail"]):
        return {
            "tag": "输入失败", "level": "ERROR",
            "title": f"{_locate_text(fail)} 输入文字失败",
            "cause": "剪贴板粘贴前目标输入框未获得焦点，或粘贴动作被目标软件拦截。",
            "evidence": fail["detail"][:500],
            "advice": "① 在该步前确认已点击到输入框并加 0.5~1 秒等待；② 检查输入内容是否为空/表格该行是否填了内容。",
        }

    # ---- 8. 通用显式失败兜底 ----
    if fail is not None:
        return {
            "tag": "步骤失败", "level": "ERROR",
            "title": f"{_locate_text(fail)} 执行失败（{fail.get('kind')}）",
            "cause": "执行到该步时被阻止或返回失败，具体原因见下方首次失败原文。",
            "evidence": fail["detail"][:700],
            "advice": "① 对照下方「关键事件」和「证据截图」确认当时的屏幕状态；② 必要时重新截图框选该步目标或加长等待。",
        }

    # ================= 以下：运行统计全成功，但可能有隐性异常 =================

    # ---- 9. 拼音草稿残留（用户常说「我明明只输入了中文，怎么多了 ffff」）----
    drafts = []
    by_segment: dict[int, list[dict]] = {}
    for e, item in _record_events(evs):
        by_segment.setdefault(e.get("_idx", 0), []).append(item)
    for seg_id, items in by_segment.items():
        for item in items:
            if item.get("kind") != "text":
                continue
            txt = str(item.get("text", ""))
            if not _is_pinyin_draft(txt):
                continue
            t = float(item.get("t", 0))
            near_cn = [str(it.get("text", "")) for it in items
                       if it.get("kind") == "text" and _has_cjk(it.get("text", ""))
                       and abs(float(it.get("t", 0)) - t) <= 3.5]
            if near_cn:
                drafts.append((txt, t, near_cn[0]))
    if not drafts:
        # 回放阶段：action_input 中也有纯拼音 + 同轮中文
        inputs = [e for e in seg if e.get("kind") == "action_input"]
        for i, e in enumerate(inputs):
            m = re.search(r"直接粘贴文字.*?：'([^']*)'", e["detail"])
            if not m or not _is_pinyin_draft(m.group(1)):
                continue
            near = [re.search(r"：'([^']*)'", x["detail"]).group(1)
                    for x in inputs[max(0, i - 3):i + 4]
                    if re.search(r"：'([^']*)'", x["detail"]) and _has_cjk(x["detail"])]
            if near:
                drafts.append((m.group(1), 0, near[0]))
    if drafts:
        sample = "；".join(f"「{d[0]}」(t={d[1]:.1f}s) 紧邻中文「{d[2]}」" for d in drafts[:4])
        return {
            "tag": "拼音草稿残留（隐性错误）", "level": "WARN",
            "title": "运行统计全成功，但录制时把输入法拼音草稿也记成了输入步骤",
            "cause": ("中文输入法组字过程中产生的纯拼音草稿（如 ffff / fghhhhh）被录成了一条文字步骤，"
                      "回放时先粘贴拼音再粘贴中文，所以实际输入里多了乱码一样的拼音串或多出一步。"),
            "evidence": sample,
            "advice": ("① 用最新版重新录制（已过滤输入法组字态草稿）；"
                       "② 或在生成的步骤列表里直接删掉这几条纯拼音的「输入文字」步骤，不用重新录全部。"),
        }

    # ---- 10. 上传数量与「一次上传全部」不符 ----
    upload_steps = [s for s in ((task or {}).get("steps") or []) if isinstance(s, dict) and s.get("upload_folder")]
    if upload_steps:
        s = upload_steps[0]
        folder = Path(str(s.get("upload_folder", "")))
        total_files = 0
        try:
            if folder.is_dir():
                total_files = len([p for p in folder.iterdir() if p.is_file()])
        except Exception:
            pass
        uploaded = [e for e in seg if e.get("kind") == "action_upload"]
        runs = [e for e in seg if e.get("kind") == "run_start"]
        n_runs = len(runs)
        if total_files > 1 and s.get("upload_all") and uploaded and n_runs:
            # 一次上传全部：应每轮至少传 total_files 个
            first_run_idx = runs[-1]["_idx"]
            last_run_idx = next((e["_idx"] for e in seg if e["_idx"] > first_run_idx and e.get("kind") == "run_end"), 10 ** 9)
            this_uploads = [e for e in uploaded if first_run_idx < e["_idx"] < last_run_idx]
            if len(this_uploads) < total_files:
                return {
                    "tag": "上传数量不足", "level": "WARN",
                    "title": f"勾选了「一次上传全部」，但本轮只传了 {len(this_uploads)}/{total_files} 个文件",
                    "cause": "系统「选择文件」窗口没有一次全选所有文件（可能是窗口不支持多选或粘贴多路径失败）。",
                    "evidence": f"文件夹：{folder}（共 {total_files} 个文件）；本轮实际上传事件 {len(this_uploads)} 条。",
                    "advice": "① 确认「选择文件」对话框允许多选；② 取消「一次上传全部」改成每轮按序传 1 个；③ 或重新框选上传按钮截图。",
                }

    # ---- 11. 输入表格未生效 ----
    has_sheet = any("input_sheet.xlsx" in n or "input_sheet" in n for n in zip_names) or bool((task or {}).get("input_overrides"))
    if has_sheet and not any(e.get("kind") == "input_override" for e in seg):
        return {
            "tag": "输入表格未生效", "level": "WARN",
            "title": "排查包里有输入表格，但运行时没有按表格覆盖输入",
            "cause": "导入的输入表格没有关联到当前任务，或所有单元格都留空（留空表示沿用步骤默认输入）。",
            "evidence": f"运行事件中共 0 条 input_override；任务步骤数 {len((task or {}).get('steps') or [])}。",
            "advice": "① 点「📥 导入输入表格」重新导入并确认提示的轮数/行数；② 检查表格「循环次数」列与步骤列是否填了内容；③ 确认导入后再运行（可用「导出任务(zip)」连同表格一起备份）。",
        }

    # ---- 12. 录制动作明显多于生成步骤（可能漏录）----
    rec_done = [e for e in evs if e.get("kind") == "ui_record_done"]
    rec_events = [e for e in evs if e.get("kind") == "ui_record_events"]
    if rec_done and rec_events:
        last_done = rec_done[-1]
        pairs = [(e, it) for e, it in _record_events(evs) if e["_idx"] <= last_done["_idx"]]
        md = re.search(r"生成\s*(\d+)\s*个", last_done["detail"])
        gen_n = int(md.group(1)) if md else 0
        mcap = re.search(r"捕获\s*(\d+)\s*条", last_done["detail"])
        cap_n = int(mcap.group(1)) if mcap else len(pairs)
        # v0.0.45 起录制按毫秒时间线合并为可编辑步骤，多条原始动作生成较少步骤属正常，
        # 仅在步骤异常少时才提示，避免抢占真正的问题结论。
        if cap_n >= 15 and gen_n <= 3:
            return {
                "tag": "录制合并/漏录", "level": "WARN",
                "title": f"录制捕获 {cap_n} 条动作，但只生成 {gen_n} 个步骤",
                "cause": "相近的连续点击/输入被合并，或右上角关闭窗口等动作被过滤，生成步骤少于实际操作。",
                "evidence": f"录制完成：{last_done['detail'][:300]}",
                "advice": "① 展开生成后的每一步核对动作和输入文字；② 若少了关闭窗口，手动补一个「按键 alt+f4」或「ctrl+w」步骤；③ 或重新录制并在每步之间稍作停顿。",
            }

    # ---- 13. 用户主动停止 / 全部成功 ----
    choice = next((e for e in reversed(seg) if e.get("kind") == "ui_failure_choice"), None)
    if choice and "停止" in choice["detail"]:
        return {
            "tag": "用户手动停止", "level": "INFO",
            "title": "任务由用户手动停止（未记录到自动失败）",
            "cause": "最后一次运行没有自动报错，是点「停止」或在失败弹窗选了「停止任务」。",
            "evidence": choice["detail"][:300],
            "advice": "若实际效果不对（如多输入了拼音、少上传文件），可展开下面「关键事件」核对输入与上传明细。",
        }

    # ---- 13.5 逐行复制/粘贴配置冲突（运行统计可能全成功，但每轮都落在同一格）----
    row_warn = next((e for e in reversed(seg)
                     if e.get("kind") in ("paste_row_right_click_warning", "paste_row_warning")), None)
    if row_warn:
        converted = any(e.get("kind") == "paste_row_menu_converted" for e in seg)
        return {
            "tag": "逐行复制/粘贴冲突（隐性错误）", "level": "WARN",
            "title": ("逐行复制/粘贴与右键菜单冲突，导致每轮都贴在同一格"
                      if not converted else "已自动转换右键菜单的逐行粘贴，请核对是否按预期逐行落位"),
            "cause": ("右键单击弹出的菜单会吃掉 ↓ 键，若又在下一步点菜单「粘贴」，"
                      "每轮都点同一个起始格、不会自动下移，运行统计仍显示成功但结果不对。"),
            "evidence": row_warn["detail"][:300],
            "advice": ("① v0.0.53 及以上已自动保留录制的右键菜单「复制 / 匹配目标格式」操作："
                       "按表格行高把鼠标移到本轮目标格后做真实鼠标右键单击，不会丢失粘贴格式；"
                       "② 逐行复制的起始行文字若在后面被填进搜索框，第 2 轮起会自动改用最近复制的内容，无需手动勾选；"
                       "③ 手动配置时也可把该步改为「左键单击起始单元格」+ 勾「逐行粘贴/复制」+ 按键留空，并删除菜单点击步骤。"),
        }

    # ---- 13.6 v0.0.52 旧版跳过了录制菜单项（如「匹配目标格式」）----
    old_skip = next((e for e in reversed(seg)
                     if e.get("kind") == "step_skip"
                     and "右键菜单中的点击项" in e.get("detail", "")), None)
    if old_skip:
        return {
            "tag": "逐行粘贴丢失菜单格式（v0.0.52 旧版）", "level": "WARN",
            "title": "旧版跳过了录制的「匹配目标格式」菜单点击，改用普通 Ctrl+V",
            "cause": ("v0.0.52 把「右键菜单 + 点菜单粘贴」直接替换为 Ctrl+V，"
                      "虽然逐行下移生效，但粘贴格式与录制原操作不同（WPS 长编码可能被粘成科学计数法），"
                      "且逐行复制的文字若未用于搜索，第 2 轮仍搜回第一行。"),
            "evidence": old_skip["detail"][:300],
            "advice": "升级到 v0.0.54 及以上：保留原菜单点击，按表格行高把鼠标移到本轮目标格再右键单击弹菜单；逐行复制的起始行文字会自动用于后续搜索。",
        }

    # ---- 13.7 v0.0.64 及更早：逐轮搜索词未跟随最近复制内容（隐性错行）----
    copy_conv = [e for e in seg if e.get("kind") == "paste_row_menu_converted"
                 and (e.get("extra") or {}).get("mode") == "copy"]
    auto_in = [e for e in seg if e.get("kind") == "auto_clipboard_input"]
    loops_run = max([int((e.get("extra") or {}).get("loop") or 0) for e in seg
                     if e.get("kind") == "step_start"] or [0])
    if copy_conv and loops_run >= 2 and not auto_in:
        fixed_repeat: dict[str, int] = {}
        for e in seg:
            if e.get("kind") != "action_input":
                continue
            ex = e.get("extra") or {}
            txt = str(ex.get("text") or "").strip()
            if txt and not ex.get("input_from_clipboard"):
                fixed_repeat[txt] = fixed_repeat.get(txt, 0) + 1
        repeat_txt = next((t for t, c in fixed_repeat.items() if c >= 2), "")
        if repeat_txt:
            return {
                "tag": "逐轮搜索词未跟随复制内容（隐性错行，v0.0.64 及更早）", "level": "WARN",
                "title": "运行统计显示成功，但第 2 轮起搜索框仍贴第一行的固定文字",
                "cause": ("第 1 轮逐行复制菜单项若因识图复核未通过被跳过，旧版「靠剪贴板文本学习"
                          "后续搜索输入步」的机制不会触发，于是第 2/3 轮继续搜索第一行站点名，"
                          "取回的项目编码也全是第一行的；Excel 看似填满，实际逐行不对应。"),
                "evidence": (f"共运行 {loops_run} 轮，未触发「输入文字自动改用最近复制的内容」；"
                             f"固定文字 {repeat_txt[:30]!r} 被重复粘贴 {fixed_repeat[repeat_txt]} 次"),
                "advice": ("升级到 v0.0.65 及以上：新增结构兜底学习（逐行复制与逐行粘贴之间唯一的"
                           "固定文字输入步自动跟随最近复制内容），且菜单项识图失败时重弹右键菜单重试；"
                           "无需重新录制任务。"),
            }

    auto_skips = [e for e in seg if e.get("kind") == "auto_failure_choice"]
    if auto_skips:
        first_as = auto_skips[0]
        return {
            "tag": "步骤失败已自动跳过", "level": "WARN",
            "title": f"本次运行有 {len(auto_skips)} 处步骤失败，已按设置自动跳过并继续",
            "cause": "勾选了左下角「步骤失败自动跳过」，失败时不再弹「是/否」确认窗口；"
                     "统计里 failed=0 只是因为失败计为跳过，实际仍有步骤未执行。",
            "evidence": first_as["detail"][:300],
            "advice": "① 查看「关键事件」里的首次失败原文与证据截图定位原因；"
                      "② 若希望失败时停下来确认，取消勾选「步骤失败自动跳过」。",
        }

    end = ctx["run_end"]
    if end:
        return {
            "tag": "未发现失败", "level": "OK",
            "title": "本次运行日志中没有失败事件",
            "cause": "所有步骤按统计均执行成功；若实际结果仍不对，多半是输入内容、窗口顺序或上传文件数与预期不一致。",
            "evidence": end["detail"][:300],
            "advice": "① 核对「关键事件」里每次输入/上传的实际内容；② 对比「证据截图」确认当时屏幕；③ 仍不对把本包发来，对照时间线定位。",
        }
    return {
        "tag": "无运行记录", "level": "INFO",
        "title": "排查包中没有找到完整运行记录",
        "cause": "可能刚打开软件就导出了排查包，或本次只做了录制/编辑尚未点「运行」。",
        "evidence": f"共 {len(evs)} 条事件；最后一条：{evs[-1]['detail'][:200] if evs else '无'}",
        "advice": "先点「运行」复现一次问题，再点「导出日志/排查包」重新导出。",
    }


def _evidence_screenshots(zip_names: list[str], fail: dict | None) -> list[str]:
    shots = [n for n in zip_names if "/截图/" in n or n.startswith("logs/截图/")]
    if not shots:
        return []
    score = {}
    ft = fail.get("time", "")[-8:] if fail else ""
    for n in shots:
        s = 0
        base = n.split("/")[-1]
        if "匹配失败现场" in base or "失败" in base:
            s += 10
        if "点击落点" in base or "框选标注" in base:
            s += 5
        if "运行前屏幕" in base:
            s += 3
        if "运行结束屏幕" in base:
            s += 2
        if ft and base[:6] == ft.replace(":", ""):
            s += 6
        # 文件名时间越接近失败时间越优先
        m = re.match(r"(\d{6})_", base)
        if m and ft:
            try:
                a = int(m.group(1))
                b = int(ft.replace(":", ""))
                dist = abs((b // 10000 * 3600 + b // 100 % 100 * 60 + b % 100)
                           - (a // 10000 * 3600 + a // 100 % 100 * 60 + a % 100))
                s += max(0, 8 - dist // 30)
            except Exception:
                pass
        score[n] = s
    return sorted(shots, key=lambda n: (-score[n], n))[:5]


def _key_events(evs: list[dict], fail: dict | None, seg: list[dict]) -> list[dict]:
    """选取高信息量事件：异常全留 + 失败前后窗口 + 关键节点，控制体积。"""
    chosen = []
    if fail is not None:
        fi = fail["_idx"]
        lo, hi = fi - 8, fi + 6
        window = [e for e in evs if lo <= e["_idx"] <= hi]
    else:
        window = evs[-14:]
    for e in window:
        if e.get("kind") in IMPORTANT_KINDS or e.get("kind") not in NOISE_KINDS:
            chosen.append(e)
    # 失败前最近 3 条成功/动作事件，方便看「上一轮还是好的」
    if fail is not None:
        before = [e for e in evs if fail["_idx"] - 20 <= e["_idx"] < fail["_idx"]
                  and e.get("kind") in ("step_ok", "match_ok", "action_upload", "action_input")]
        chosen = before[-3:] + chosen
    # 去重、限条数
    seen = set()
    out = []
    for e in chosen:
        k = (e["_idx"], e.get("kind"))
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    return out[:26]


def diagnose(raw_events: list[dict], zip_names: list[str] | None = None,
             task: dict | None = None, logs_text: str = "") -> dict:
    """诊断入口，返回结果 dict（含 report 文本与 result 结构化结论）。"""
    zip_names = zip_names or []
    evs = _parse_events(raw_events)
    fail, ctx = _last_run_first_failure(evs)
    result = _classify(fail, evs, ctx, task or {}, zip_names, logs_text)
    shots = _evidence_screenshots(zip_names, fail)
    keys = _key_events(evs, fail, ctx["seg"])

    run_end = ctx["run_end"]
    lines = [
        "=" * 68,
        "步骤自动化助手 · 一键诊断（先看这里，结论在最上面）",
        "=" * 68,
        f"【结论】{result['title']}",
        f"【分类】{result['tag']}",
        "",
    ]
    auto_skips = [e for e in ctx["seg"] if e.get("kind") == "auto_failure_choice"]
    if auto_skips:
        lines += [
            f"【自动跳过提示】本次有 {len(auto_skips)} 处步骤失败已按左下角「步骤失败自动跳过」设置自动跳过，"
            "未弹「是/否」窗口；统计里 failed=0 只是把失败计为跳过，实际有步骤未执行。以下仍是首次失败的真实原因：",
            "",
        ]
    lines += [
        f"【最可能原因】{result['cause']}",
        "",
        "【判定依据】",
        *[f"  {ln}" for ln in str(result["evidence"]).splitlines()],
        "",
        "【怎么处理】",
        *[f"  {ln}" for ln in str(result["advice"]).splitlines()],
        "",
        "-" * 68,
        "【定位信息】",
    ]
    if fail is not None:
        lines.append(f"  首次失败时间：{fail['time']}  类型：{fail['kind']}  位置：{_locate_text(fail)}")
        if ctx["before_ok"] > 0:
            lines.append(f"  失败前本轮/本次已成功 {ctx['before_ok']} 步，属中途失败（不是一开始就跑不起来）。")
    if run_end is not None:
        lines.append(f"  运行统计：{run_end['detail']}")
    if shots:
        lines.append("  建议查看的证据截图（按相关度排序）：")
        for s in shots:
            lines.append(f"    {s}")

    lines += ["", "-" * 68, "【关键事件摘录（已过滤重复成功记录）】"]
    for e in keys:
        shot = f"  [截图: {e['screenshot']}]" if e.get("screenshot") else ""
        lines.append(f"  {e['time']} [{e['kind']}] {str(e.get('detail', ''))[:320]}{shot}")
    lines += [
        "",
        "-" * 68,
        "完整时间线见 logs/事件时间线.txt；结构化事件见 logs/events.jsonl；详细日志见 logs/run_log_*.txt。",
        "隐私提示：排查包可能含输入文字、文件路径与屏幕内容，发送前请确认。",
    ]
    result.update({
        "first_failure": ({
            "time": fail["time"], "kind": fail["kind"], "detail": fail["detail"][:1500],
            "loop": fail.get("_loop"), "step": fail.get("_step"),
        } if fail is not None else None),
        "run_end": run_end["detail"] if run_end else "",
        "evidence_screenshots": shots,
        "key_events": [{"time": e["time"], "kind": e["kind"], "detail": str(e.get("detail", ""))[:500]}
                       for e in keys],
    })
    return {"result": result, "report": "\n".join(lines) + "\n"}


def diagnose_zip(zip_path: str | Path) -> dict:
    """直接诊断一个排查包 zip（新旧包都支持，旧包没有摘要也能秒出结论）。"""
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        raw = _read_zip_text(zf, names, "events.jsonl")
        evs = [json.loads(x) for x in raw.splitlines() if x.strip()]
        try:
            task = _read_zip_json(zf, names, "task.json") or {}
        except Exception:
            task = {}
        if not isinstance(task, dict):
            task = {}
        logs_text = "\n".join(
            zf.read(n).decode("utf-8", errors="replace")
            for n in names if "run_log_" in n and n.endswith(".txt")
        )
        return diagnose(evs, names, task, logs_text)


def main() -> int:
    if len(sys.argv) < 2:
        print("用法：python diagnose.py <排查包.zip>")
        return 1
    out = diagnose_zip(sys.argv[1])
    print(out["report"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
