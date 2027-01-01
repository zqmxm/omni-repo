"""用本机 Word（COM）对旧版 .doc 做保格式的文字替换。

仅当 .doc 的替换涉及长度变化、无法在 OLE 内等长写回时调用：
RTF 降级会丢失表格/图片，Word COM 则完整保留原格式。

关键约束（曾导致反复弹出"另存为"且关不掉）：
1. 必须用 DispatchEx 创建独立 Word 实例，绝不能 Dispatch 到用户
   已经打开的 Word/WPS —— 否则 Quit() 会关掉用户的文档并弹出保存对话框。
2. Word 只能在系统临时目录的副本上打开/保存，绝不直接碰输出文件；
   输出文件若正被 WPS 占用，Word 会弹出交互式"另存为"并陷入死循环。
3. 写回输出文件由 Python 完成，被占用时自动改用 (1)(2)... 序号。
"""
from __future__ import annotations

import os
import shutil
import tempfile
import threading
import pythoncom

_AVAILABLE = None
_TLS = threading.local()
last_note = ''   # 最近一次 replace_in_doc 的处理方式说明，供界面提示


def _ensure_com():
    """在本线程初始化 COM；已初始化时不重复，避免嵌套 Uninitialize 断开连接。"""
    if getattr(_TLS, 'com', False):
        return False
    pythoncom.CoInitialize()
    _TLS.com = True
    return True


def _release_com(owned: bool):
    if owned:
        try:
            pythoncom.CoUninitialize()
        finally:
            _TLS.com = False


_OFFICE_EXES = {'wps.exe', 'winword.exe'}


def _office_pids():
    """当前 Word/WPS 进程快照，用于判断 COM 实例是新建的还是复用的。"""
    pids = set()
    try:
        import win32api
        import win32process
        for pid in win32process.EnumProcesses():
            try:
                h = win32api.OpenProcess(0x0400, False, pid)  # QUERY_INFORMATION
                try:
                    name = os.path.basename(win32process.GetModuleFileNameEx(h, 0)).lower()
                    if name in _OFFICE_EXES:
                        pids.add(pid)
                finally:
                    win32api.CloseHandle(h)
            except Exception:
                continue
    except Exception:
        pass
    return pids


def _kill_new_pids(pids):
    """只结束本次新建、且已关闭文档的 Word/WPS 进程，避免残留。"""
    if not pids:
        return
    try:
        import win32api
        import win32process
        for pid in pids:
            try:
                h = win32api.OpenProcess(0x0001, False, pid)  # TERMINATE
                try:
                    win32process.TerminateProcess(h, 0)
                finally:
                    win32api.CloseHandle(h)
            except Exception:
                pass
    except Exception:
        pass


def _dispatch_word():
    """创建独立的 Word 实例，绝不复用用户已打开的 Word/WPS。"""
    import win32com.client as wc
    return wc.DispatchEx('Word.Application')


def is_available() -> bool:
    """在独立线程里探测 Word/WPS COM 是否可用，不干扰用户已打开的实例。"""
    global _AVAILABLE
    if _AVAILABLE is not None:
        return _AVAILABLE
    result = []

    def probe():
        try:
            import win32com.client as wc
            pythoncom.CoInitialize()
            try:
                before = _office_pids()
                app = wc.DispatchEx('Word.Application')
                result.append(app is not None)
                del app
                _kill_new_pids(_office_pids() - before)
            finally:
                pythoncom.CoUninitialize()
        except Exception:
            result.append(False)

    t = threading.Thread(target=probe, daemon=True)
    t.start()
    t.join(timeout=15)
    _AVAILABLE = bool(result and result[0])
    return _AVAILABLE


def _replace_via_word(tmp_path: str, rules, case_sensitive: bool) -> int:
    """在临时副本上执行 Word 查找替换并保存，返回替换处数。"""
    owned = _ensure_com()
    app = None
    doc = None
    spawned = False
    try:
        before = _office_pids()
        app = _dispatch_word()
        # 记下确切的新建 PID 集合；finally 里若重新计算差集，会把用户在
        # 替换期间自己打开的 Word/WPS 一起误杀。
        spawned_pids = _office_pids() - before
        spawned = bool(spawned_pids)
        app.Visible = False
        app.DisplayAlerts = 0              # wdAlertsNone，禁止一切交互提示
        try:
            app.Options.SaveInterval = 0   # 关闭自动恢复，避免额外保存动作
        except Exception:
            pass
        doc = app.Documents.Open(
            os.path.abspath(tmp_path),
            ConfirmConversions=False,
            ReadOnly=False,
            AddToRecentFiles=False,
            Visible=False,
        )
        total = 0
        for old, new in rules:
            if not old:
                continue
            # 每条规则执行【前】重新取全文统计：Word 的连续 Find 会产生连锁
            # （规则 1 生成的新文本可能被规则 2 命中），用一次性快照会漏计。
            current = doc.Content.Text or ''
            hay = current if case_sensitive else current.lower()
            needle = old if case_sensitive else old.lower()
            hits = hay.count(needle) if needle else 0
            find = doc.Content.Find
            find.ClearFormatting()
            find.Replacement.ClearFormatting()
            find.Text = old
            find.Replacement.Text = new
            find.Forward = True
            find.Wrap = 1                  # wdFindContinue
            find.MatchCase = case_sensitive
            find.MatchWholeWord = False
            find.MatchWildcards = False
            if find.Execute(Replace=2):    # wdReplaceAll
                total += hits
        doc.Save()
        return total
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        del app
        if spawned:
            # WPS 的 Quit() 会连用户已打开的实例一起关掉，因此绝不调用；
            # 文档已关闭，只结束本次确切新建的进程，避免残留且绝不误杀。
            _kill_new_pids(spawned_pids)
        _release_com(owned)


def _copy_back(src: str, dst: str) -> str:
    """把临时结果写回目标路径；被占用时自动改用 (1)(2)...，返回实际路径。"""
    try:
        shutil.copyfile(src, dst)
        return dst
    except OSError:
        pass
    stem, ext = os.path.splitext(dst)
    for k in range(1, 1000):
        candidate = '%s(%d)%s' % (stem, k, ext)
        try:
            shutil.copyfile(src, candidate)
            return candidate
        except OSError:
            continue
    raise OSError('无法写入输出文件（目标被占用且所有序号均不可用）：%s' % dst)


def _verify_replaced(path: str, rules, case_sensitive: bool) -> bool:
    """验证文件里是否还残留规则原文。

    WPS 的 COM 兼容层里 Find.Execute(Replace=2) 会返回 True 却什么都不做，
    因此不能只看返回值，必须读回文本确认原文真的消失了。
    """
    try:
        import win32com.client as wc
        owned = _ensure_com()
        app = None
        doc = None
        try:
            app = wc.DispatchEx('Word.Application')
            app.Visible = False
            app.DisplayAlerts = 0
            doc = app.Documents.Open(os.path.abspath(path),
                                     ConfirmConversions=False, ReadOnly=True,
                                     AddToRecentFiles=False, Visible=False)
            text = doc.Content.Text or ''
            hay = text if case_sensitive else text.lower()
            for old, _new in rules:
                needle = old if case_sensitive else old.lower()
                if needle and needle in hay:
                    return False   # 仍有残留 -> 替换未真正生效
            return True
        finally:
            if doc is not None:
                try:
                    doc.Close(False)
                except Exception:
                    pass
            del app
            _release_com(owned)
    except Exception:
        return False   # 无法验证时按失败处理，触发降级路径


def _replace_via_docx(path: str, rules, case_sensitive: bool):
    """降级路径：.doc -> .docx -> 用 core 的 OOXML 引擎替换 -> 转回 .doc。

    WPS 的 Find.Execute 是假成功，但它提供的 SaveAs 转换是可用的；
    core 的 OOXML 替换引擎经过完整回归测试，对表格内文字也可靠。
    返回 (替换处数, 实际写入路径)。
    """
    try:
        import doc_engine as core
    except ImportError:
        import core  # 兼容仓库原「文档批量替换工具」目录
    tmpdir = tempfile.mkdtemp(prefix='docbatch_docx_')
    try:
        base = os.path.splitext(os.path.basename(path))[0]
        docx_path = os.path.join(tmpdir, base + '.docx')

        # 1. .doc -> .docx（在临时副本上操作，不碰用户原文件）
        owned = _ensure_com()
        app = None
        doc = None
        try:
            import win32com.client as wc
            app = wc.DispatchEx('Word.Application')
            app.Visible = False
            app.DisplayAlerts = 0
            doc = app.Documents.Open(os.path.abspath(path),
                                     ConfirmConversions=False, ReadOnly=False,
                                     AddToRecentFiles=False, Visible=False)
            doc.SaveAs2(docx_path, FileFormat=16)   # wdFormatXMLDocument
            doc.Close(False)
            doc = None
            del app
            app = None
        finally:
            if doc is not None:
                try:
                    doc.Close(False)
                except Exception:
                    pass
            if app is not None:
                del app
            _release_com(owned)

        # 2. 用 core 的 OOXML 引擎替换（纯 Python，不依赖 COM）
        n, _actual, note = core.process_file(
            docx_path, rules, False, False, None, None, case_sensitive)

        # 3. .docx -> .doc
        doc_path = os.path.join(tmpdir, base + '.doc')
        owned = _ensure_com()
        app = None
        doc = None
        try:
            import win32com.client as wc
            app = wc.DispatchEx('Word.Application')
            app.Visible = False
            app.DisplayAlerts = 0
            doc = app.Documents.Open(os.path.abspath(docx_path),
                                     ConfirmConversions=False, ReadOnly=False,
                                     AddToRecentFiles=False, Visible=False)
            doc.SaveAs2(doc_path, FileFormat=0)     # wdFormatDocument (.doc)
            doc.Close(False)
            doc = None
            del app
            app = None
        finally:
            if doc is not None:
                try:
                    doc.Close(False)
                except Exception:
                    pass
            if app is not None:
                del app
            _release_com(owned)

        final = _copy_back(doc_path, path)
        return n, final
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def replace_in_doc(path: str, rules, case_sensitive: bool = False):
    """在 path 上执行保格式替换，返回 (替换处数, 实际写入路径)。

    Word 只操作临时副本，因此即使 path 正被 WPS 打开也不会弹出另存为对话框。
    对 WPS 等 COM 兼容层：Find.Execute 假成功时会读回验证并自动降级到
    .doc -> .docx -> core 替换 -> .doc 的可靠链路。
    """
    global last_note
    last_note = ''
    tmpdir = tempfile.mkdtemp(prefix='docbatch_')
    try:
        tmp_path = os.path.join(tmpdir, os.path.basename(path))
        shutil.copy2(path, tmp_path)
        total = _replace_via_word(tmp_path, rules, case_sensitive)
        # 关键：Word/WPS 的 Find.Execute 可能返回 True 但没有真正替换，
        # 必须读回验证；失败则降级到 OOXML 链路。
        if not _verify_replaced(tmp_path, rules, case_sensitive):
            result = _replace_via_docx(path, rules, case_sensitive)
            last_note = 'WPS 的查找替换未真正生效，已自动改用兼容模式完成，表格与排版完整保留'
            return result
        final = _copy_back(tmp_path, path)
        last_note = '已用 Word 保格式完成，表格与排版完整保留'
        return total, final
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
