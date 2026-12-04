"""文档批量替换工具 —— PySide6 图形界面。"""
from __future__ import annotations

import datetime
import os
import re
import sys
import tempfile

from PySide6.QtCore import Qt, QThread, Signal, QSettings, QSize, QEvent
from PySide6.QtGui import QFont, QShortcut, QKeySequence, QColor, QTextCursor, QPainter
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem, QPushButton,
    QLabel, QProgressBar, QPlainTextEdit, QFileDialog, QCheckBox, QSplitter,
    QMessageBox, QHeaderView, QAbstractItemView, QLineEdit, QSizePolicy)

import core

QSS = '''
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 10pt; color: #1f2937; }
QMainWindow { background: #f4f7fc; }
QGroupBox { background: #ffffff; border: 1px solid #e1e8f2; border-radius: 10px;
            margin-top: 16px; padding: 14px 12px 12px 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #2563eb; }
QListWidget, QTableWidget, QPlainTextEdit { background:#fff; border:1px solid #d8e2ef;
            border-radius:8px; selection-background-color:#e6efff; }
QListWidget::item { padding:7px 8px; border-bottom:1px solid #f0f4fa; }
QListWidget::item:selected { background:#e6efff; color:#1d4ed8; }
QTableWidget { gridline-color:#eaf0f8; }
QHeaderView::section { background:#f0f5fc; border:none; border-bottom:1px solid #d8e2ef;
            padding:6px; font-weight:600; color:#334155; }
QPushButton { background:#fff; border:1px solid #cbd7e8; border-radius:7px; padding:6px 13px; }
QPushButton:hover { border-color:#2563eb; color:#2563eb; background:#f7faff; }
QPushButton:pressed { background:#eaf1ff; }
QPushButton#primary { background:#2563eb; color:#fff; border:none; font-weight:600;
            padding:10px 30px; font-size:11pt; }
QPushButton#primary:hover { background:#1d4ed8; color:#fff; }
QPushButton#primary:disabled { background:#a9bff0; color:#fff; }
QPlainTextEdit#oldcol, QPlainTextEdit#newcol { border:1px solid #2563eb; padding:8px;
            line-height:150%; selection-background-color:#dbeafe; selection-color:#1e3a8a; }
QPlainTextEdit#newcol { border-color:#7c9fe8; }
QLabel#colhead { color:#1d4ed8; font-weight:600; padding:1px 2px; }
QLabel#coltip { color:#8494ad; font-size:8pt; font-weight:400; }
QSplitter { background:transparent; }
QSplitter::handle:horizontal { background:#5b83d6; width:3px; margin:4px 5px; border-radius:2px; }
QSplitter::handle:horizontal:hover { background:#1d4ed8; }
QProgressBar { border:none; background:#e6edf8; border-radius:6px; height:14px; text-align:center; font-size:9pt; }
QProgressBar::chunk { background:#2563eb; border-radius:6px; }
QCheckBox { spacing:7px; }
QLabel#hint { color:#64748b; font-size:9pt; font-weight:400; }
QLabel#title { color:#0f172a; font-size:16pt; font-weight:700; }
QLabel#sub { color:#64748b; font-size:9.5pt; font-weight:400; }
QLabel#ok { color:#15803d; font-size:9pt; font-weight:400; }
QLabel#warn { color:#b45309; font-size:9pt; font-weight:400; }
'''

FILTER = ('Word / Excel 文件 (*.docx *.docm *.dotx *.dotm *.xlsx *.xlsm *.xltx *.xltm *.doc *.xls);;'
          '所有文件 (*.*)')   # 与 core.SUPPORTED | core.LEGACY 保持一致
LEGACY_SEPARATORS = ('=>', '＝＞', '-->', '->', '→')
DEFAULT_OLD = 'AAAA\nBBBB\nCCCC'
PLACEHOLDER_OLD = '原文：每行一条，回车换行新增一条\n\nAAAA\nBBBB\nCCCC'
PLACEHOLDER_NEW = '留空 = 直接删除该原文\n填一个空格 = 替换为空格'
DEMO_ROWS = [
    ('1', 'AAAA', '（右栏留空＝删除）'),
    ('2', 'BBBB', '（右栏留空＝删除）'),
    ('3', 'CCCC', '（右栏留空＝删除）'),
]


class FileList(QListWidget):
    filesDropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.ExtendedSelection)

    def _has_urls(self, e):
        md = e.mimeData()
        return bool(md and md.hasUrls())

    def dragEnterEvent(self, e):
        if self._has_urls(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._has_urls(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            e.acceptProposedAction()


class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class RuleEdit(QPlainTextEdit):
    twoColumnPaste = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.line_area = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_area_width)
        self.updateRequest.connect(self.update_line_area)
        self.update_line_area_width()
        self.viewport().installEventFilter(self)

    def line_number_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance('9') * digits

    def update_line_area_width(self, *_):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def update_line_area(self, rect, dy):
        if dy:
            self.line_area.scroll(0, dy)
        else:
            self.line_area.update(0, rect.y(), self.line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_area_width()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        rect = self.contentsRect()
        self.line_area.setGeometry(rect.left(), rect.top(), self.line_number_width(), rect.height())

    def paint_line_numbers(self, event):
        painter = QPainter(self.line_area)
        painter.fillRect(event.rect(), QColor('#f2f6fd'))
        painter.setPen(QColor('#d8e2ef'))
        x = self.line_area.width() - 1
        painter.drawLine(x, event.rect().top(), x, event.rect().bottom())
        painter.setPen(QColor('#7b8ba6'))
        fnt = QFont(self.font())
        fnt.setPointSizeF(max(7, fnt.pointSizeF() - 0.5))
        painter.setFont(fnt)
        block = self.firstVisibleBlock()
        num = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, int(top), self.line_area.width() - 7,
                                 int(self.blockBoundingRect(block).height()),
                                 Qt.AlignRight | Qt.AlignVCenter, str(num + 1))
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height() if block.isValid() else 0
            num += 1
        painter.end()

    def eventFilter(self, obj, e):
        # QPlainTextEdit 的鼠标事件由内部 viewport 接收，需在此拦截：
        # 点击最后一行下方空白时自动补一个空行，不用先按回车即可输入下一条
        if obj is self.viewport() and e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            last = self.document().lastBlock()
            rect = self.blockBoundingGeometry(last).translated(self.contentOffset())
            if e.position().y() > rect.bottom() and last.text():
                cur = self.textCursor()
                cur.movePosition(QTextCursor.End)
                cur.insertText('\n')
                self.setTextCursor(cur)
                return True
        return super().eventFilter(obj, e)

    def insertFromMimeData(self, source):
        text = source.text()
        if '\t' in text:
            lines = [ln.split('\t', 1) for ln in text.splitlines()]
            left = '\n'.join(p[0] for p in lines)
            right = '\n'.join(p[1] if len(p) > 1 else '' for p in lines)
            self.twoColumnPaste.emit(left, right)
            return
        super().insertFromMimeData(source)


class Worker(QThread):
    log = Signal(str, bool)
    prog = Signal(int)
    done = Signal(int, int, int, str)

    def __init__(self, files, rules, save_as=False, rename=False, output_dir=None,
                 file_rel=None, case_sensitive=False, parent=None):
        super().__init__(parent)
        self.files = list(files)
        self.rules = list(rules)
        self.save_as = save_as
        self.rename = rename
        self.output_dir = output_dir
        self.file_rel = dict(file_rel or {})
        self.case_sensitive = case_sensitive

    def run(self):
        ok_n = bad_n = total_n = 0
        last_dir = ''
        mode = 'saveas' if self.save_as else 'inplace'
        # 磁盘满 / 权限不足时也不能卡住界面：降级为「本轮不可撤销」但照常替换
        try:
            session = core.UndoSession(mode, len(self.rules))
        except Exception as se:
            session = None
            self.log.emit('⚠ 撤销备份不可用，本轮将无法撤销：%s' % se, False)
        try:
            for i, path in enumerate(self.files, 1):
                # 原地替换：处理前先流式备份原始字节（不占内存）；
                # 另存模式源设计上不改动原文件，无需备份，只记录产物路径。
                backup = None
                if not self.save_as and session is not None:
                    try:
                        backup = session.backup(path)
                    except Exception as be:
                        self.log.emit('⚠ %s 备份失败，本文件将无法撤销：%s'
                                      % (os.path.basename(path), be), False)
                dst = path
                try:
                    n, dst, note = core.process_file(
                        path, self.rules, self.save_as, self.rename,
                        self.output_dir, self.file_rel.get(path),
                        self.case_sensitive)
                    ok_n += 1
                    total_n += n
                    last_dir = os.path.dirname(os.path.abspath(dst))
                    msg = '✔ %s  替换 %d 处' % (os.path.basename(dst), n)
                    if note:
                        msg += '（%s）' % note
                    self.log.emit(msg, True)
                except Exception as exc:
                    bad_n += 1
                    last_dir = os.path.dirname(os.path.abspath(path))
                    self.log.emit('✘ %s：%s' % (os.path.basename(path), exc), False)
                finally:
                    # 失败的文件也纳入撤销：原地替换可能已写了一半
                    if backup:
                        produced = ([dst] if os.path.abspath(dst) != os.path.abspath(path)
                                    else [])
                        session.add(path, backup, produced, mode)
                    elif self.save_as:
                        produced = ([dst] if os.path.abspath(dst) != os.path.abspath(path)
                                    else [])
                        session.add(path, '', produced, 'saveas')
                self.prog.emit(i)
        finally:
            if session is not None:
                if session.entries:
                    session.commit()
                else:
                    session.abort()
        self.done.emit(ok_n, bad_n, total_n, last_dir)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('文档批量替换工具')
        self.resize(1060, 830)
        self.setAcceptDrops(True)   # 拖到窗口任意位置都能加文件，不只是左侧列表
        self.settings = QSettings('DocBatchReplace', 'Tool')
        self.files = []
        self._file_set = set()   # 与 self.files 同步，避免 add_paths 里 O(n^2) 查重
        self.file_rel = {}   # 绝对路径 -> 相对拖入文件夹的路径（含根目录名），用于另存时保留文件夹层级
        self.last_dir = ''
        self.pick_dir = ''   # 文件/文件夹选择对话框记住的上次位置
        self._syncing = False
        self._scroll_sync = False
        self.worker = None
        self._log_file = None
        self._build_ui()
        self._restore_settings()
        QShortcut(QKeySequence('Ctrl+Return'), self, self.start_replace)
        self._refresh_undo_button()

    # ------------------------------ UI ------------------------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(18, 14, 18, 12)
        v.setSpacing(9)

        title = QLabel('文档批量替换工具')
        title.setObjectName('title')
        sub = QLabel('把 Word / Excel 拖到左边 → 在右边左栏写原文、右栏同一行写新内容 → 点「开始替换」。'
                     '默认直接修改原文件；勾选「另存」才生成新文件。不打开 Word/Excel，不需要安装 Office。')
        sub.setObjectName('sub')
        sub.setWordWrap(True)
        v.addWidget(title)
        v.addWidget(sub)

        mid = QHBoxLayout()
        mid.setSpacing(14)
        mid.addWidget(self._file_panel(), 1)
        mid.addWidget(self._rule_panel(), 1)
        v.addLayout(mid, 1)

        setrow = QHBoxLayout()
        self.mode_note = QLabel('')
        self.mode_note.setObjectName('hint')
        # 提示文字随勾选状态变化，固定水平尺寸策略，避免文字变长时把窗口撑大
        self.mode_note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        setrow.addWidget(self.mode_note, 1)
        self.chk_rename = QCheckBox('替换文件名（按上方规则同时重命名文件）')
        self.chk_rename.setToolTip('只对文件名生效，不改动文件内部的其他文字')
        setrow.addWidget(self.chk_rename)
        self.chk_saveas = QCheckBox('另存（不改动原文件，生成新文件）')
        self.chk_saveas.setChecked(False)
        self.chk_saveas.stateChanged.connect(self.on_mode_changed)
        setrow.addWidget(self.chk_saveas)
        v.addLayout(setrow)

        optrow = QHBoxLayout()
        optrow.addStretch(1)
        self.chk_case = QCheckBox('区分英文大小写')
        self.chk_case.setChecked(False)
        self.chk_case.setToolTip('默认不勾：AAAA / aaaa / Aaaa 等常见大小写形态都会命中；'
                                 '勾上后只替换与「原文」完全一致的写法')
        optrow.addWidget(self.chk_case)
        v.addLayout(optrow)

        outrow = QHBoxLayout()
        outrow.addStretch(1)
        self.out_label = QLabel('输出位置：')
        self.out_label.setObjectName('hint')
        self.out_edit = QLineEdit()
        self.out_edit.setFixedWidth(420)
        self.out_edit.setText(os.path.join(os.path.expanduser('~'), 'Desktop'))
        self.out_edit.setToolTip('可直接输入任意路径；带子文件夹就按文件夹生成，留空则输出到原文件所在目录')
        self.out_btn = QPushButton('选择文件夹')
        self.out_btn.clicked.connect(self.pick_output_dir)
        outrow.addWidget(self.out_label)
        outrow.addWidget(self.out_edit)
        outrow.addWidget(self.out_btn)
        v.addLayout(outrow)
        self.on_mode_changed()

        act = QHBoxLayout()
        act.addStretch(1)
        self.btn_undo = QPushButton('↶ 撤销上一次替换')
        self.btn_undo.setToolTip('还原为替换前的原始文件；可连续点击逐步回退，最多 10 次')
        self.btn_undo.clicked.connect(self.do_undo)
        self.btn_undo.setEnabled(False)
        act.addWidget(self.btn_undo)
        self.btn_run = QPushButton('开始替换  (Ctrl+Enter)')
        self.btn_run.setObjectName('primary')
        self.btn_run.clicked.connect(self.start_replace)
        act.addWidget(self.btn_run)
        act.addStretch(1)
        v.addLayout(act)

        self.bar = QProgressBar()
        self.bar.setValue(0)
        self.bar.setFormat('')
        v.addWidget(self.bar)

        self.logview = QPlainTextEdit()
        self.logview.setReadOnly(True)
        self.logview.setMaximumBlockCount(500)
        self.logview.setFixedHeight(88)
        self.logview.setPlaceholderText('处理日志会显示在这里…')
        v.addWidget(self.logview)

        bottom = QHBoxLayout()
        ok = QLabel('✔ 纯本地处理：不联网、不启动 Office、大写替大写 / 小写替小写')
        ok.setObjectName('ok')
        bottom.addWidget(ok)
        bottom.addStretch(1)
        for text, slot in (('打开所在文件夹', self.open_folder),
                           ('运行自检', self.run_selftest),
                           ('清空日志', self.logview.clear)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            bottom.addWidget(b)
        v.addLayout(bottom)

    def _file_panel(self):
        g = QGroupBox('① 拖入 Word / Excel 文件')
        v = QVBoxLayout(g)
        hint = QLabel('把文件或整个文件夹拖进来，也可点按钮添加；可一次处理多个文件。')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.lst = FileList()
        self.lst.filesDropped.connect(self.add_paths)
        v.addWidget(self.lst, 1)
        row = QHBoxLayout()
        for text, slot in (('添加文件', self.pick_files), ('添加文件夹', self.pick_folder),
                           ('移除选中', self.remove_selected), ('清空', self.clear_files)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        tip = QLabel('支持 .docx / .docm / .xlsx / .xlsm / 旧版 .doc / .xls\n'
                     '提示：旧版 .doc 若新内容与原文长度不同，会自动用本机 Word 保格式替换，表格和排版完整保留。')
        tip.setObjectName('hint')
        tip.setWordWrap(True)
        v.addWidget(tip)
        return g

    def _rule_column(self, title, objname, placeholder, tiptext):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        head = QHBoxLayout()
        lab = QLabel(title)
        lab.setObjectName('colhead')
        tip = QLabel(tiptext)
        tip.setObjectName('coltip')
        head.addWidget(lab)
        head.addStretch(1)
        head.addWidget(tip)
        v.addLayout(head)
        edit = RuleEdit()
        edit.setObjectName(objname)
        edit.setPlaceholderText(placeholder)
        v.addWidget(edit, 1)
        return w, edit

    def _rule_panel(self):
        g = QGroupBox('② 替换内容：左原文 · 右新内容（直接打字 / 粘贴）')
        v = QVBoxLayout(g)
        v.setSpacing(6)
        hint = QLabel('左栏写原文、右栏同一行写新内容；左侧序号固定不可改，方便核对是否对齐，中间竖线可拖动。'
                      '右栏留空 = 直接删除该原文；填一个空格 = 替换为空格。打开已带入 3 条原文（AAAA / BBBB / CCCC）。')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        v.addWidget(hint)
        left_w, self.old_edit = self._rule_column('原文', 'oldcol', PLACEHOLDER_OLD, '每行一条')
        right_w, self.new_edit = self._rule_column('新内容', 'newcol', PLACEHOLDER_NEW, '留空=删除 · 空格=替换')
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(left_w)
        self.split.addWidget(right_w)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(13)
        self.split.setSizes([250, 250])
        self.split.setMinimumHeight(140)
        v.addWidget(self.split, 3)
        self.old_edit.textChanged.connect(lambda: self._on_text_changed(self.old_edit))
        self.new_edit.textChanged.connect(lambda: self._on_text_changed(self.new_edit))
        self.old_edit.twoColumnPaste.connect(self.on_two_column_paste)
        self.new_edit.twoColumnPaste.connect(self.on_two_column_paste)
        self.old_edit.verticalScrollBar().valueChanged.connect(
            lambda val: self._sync_scroll(self.new_edit, val))
        self.new_edit.verticalScrollBar().valueChanged.connect(
            lambda val: self._sync_scroll(self.old_edit, val))
        v.addSpacing(8)
        self.rules_status = QLabel('已识别 0 条规则')
        self.rules_status.setObjectName('ok')
        self.rules_status.setMinimumHeight(28)
        v.addWidget(self.rules_status)
        self.preview = QTableWidget(0, 3)
        self.preview.setHorizontalHeaderLabels(['#', '原文', '新内容'])
        self.preview.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.preview.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.preview.verticalHeader().setVisible(False)
        self.preview.verticalHeader().setDefaultSectionSize(26)
        self.preview.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.preview.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.preview.setMinimumHeight(118)
        v.addWidget(self.preview, 2)
        row = QHBoxLayout()
        b = QPushButton('清空规则')
        b.clicked.connect(self.clear_rules)
        row.addWidget(b)
        b2 = QPushButton('恢复 3 条示例')
        b2.clicked.connect(self.restore_demo)
        row.addWidget(b2)
        lab = QLabel('规则会自动记住，下次打开还在')
        lab.setObjectName('hint')
        row.addWidget(lab)
        row.addStretch(1)
        v.addLayout(row)
        return g

    # ----------------------------- 规则操作 -----------------------------
    def parse_rules(self):
        olds = self.old_edit.toPlainText().split('\n')
        news = self.new_edit.toPlainText().split('\n')
        rules, bad = [], []
        for i, raw in enumerate(olds):
            old = raw.replace('\r', '')
            new = news[i].replace('\r', '') if i < len(news) else ''
            if not old.strip():
                continue
            if (not new.strip() and re.search(r'(?:=>|＝＞|-->|->|→)', old)):
                bad.append((i + 1, old, '检测到旧版「原内容=>新内容」写法，请改用左右两栏'))
                continue
            rules.append((old, new))
        return rules, bad

    def _lines(self, edit):
        return edit.toPlainText().split('\n')

    def _append_newlines(self, edit, k):
        cur = edit.textCursor()
        cur.movePosition(QTextCursor.End)
        cur.insertText('\n' * k)

    def _sync_lines(self, source):
        if self._syncing:
            return
        self._syncing = True
        try:
            dst = self.new_edit if source is self.old_edit else self.old_edit
            src_lines, dst_lines = self._lines(source), self._lines(dst)
            if len(src_lines) > len(dst_lines):
                self._append_newlines(dst, len(src_lines) - len(dst_lines))
            elif len(src_lines) < len(dst_lines):
                dst.setPlainText('\n'.join(dst_lines[:len(src_lines)]))
                dst.moveCursor(QTextCursor.End)
        finally:
            self._syncing = False

    def _sync_scroll(self, target, value):
        if self._scroll_sync:
            return
        self._scroll_sync = True
        try:
            target.verticalScrollBar().setValue(value)
        finally:
            self._scroll_sync = False

    def _on_text_changed(self, source):
        if self._syncing:
            return
        self._sync_lines(source)
        self.update_preview()

    def on_two_column_paste(self, left_text, right_text):
        self._syncing = True
        try:
            self.old_edit.setPlainText(left_text)
            self.new_edit.setPlainText(right_text)
        finally:
            self._syncing = False
        self._sync_lines(self.old_edit)
        self.update_preview()
        self.old_edit.setFocus()
        self._log('已从两列粘贴填充 %d 行规则。' % len(left_text.split('\n')), True)

    def update_preview(self):
        rules, bad = self.parse_rules()
        self.preview.setRowCount(0)
        if not rules and not bad:
            for num, old, new in DEMO_ROWS:
                r = self.preview.rowCount()
                self.preview.insertRow(r)
                for c, val in enumerate((num, old, new)):
                    it = QTableWidgetItem(val)
                    it.setToolTip('示例行，仅展示、不会执行；直接在上方两栏输入即自动变成你的规则')
                    self.preview.setItem(r, c, it)
        dels = sum(1 for _, new in rules if new == '')
        spaces = sum(1 for _, new in rules if new and not new.strip())
        for lineno, (old, new) in enumerate(rules, 1):
            r = self.preview.rowCount()
            self.preview.insertRow(r)
            self.preview.setItem(r, 0, QTableWidgetItem(str(lineno)))
            self.preview.setItem(r, 1, QTableWidgetItem(old))
            if new == '':
                tip = '右栏留空 = 删除原文'
            elif not new.strip():
                tip = '替换为空格'
            else:
                tip = ''
            it = QTableWidgetItem(new if new else '（删除）')
            if not new.strip():
                it.setForeground(QColor('#94a3b8'))
            it.setToolTip(tip)
            self.preview.setItem(r, 2, it)
        for lineno, raw, reason in bad:
            r = self.preview.rowCount()
            self.preview.insertRow(r)
            for c, val in enumerate((str(lineno), raw, '⚠ 本行已跳过')):
                it = QTableWidgetItem(val)
                it.setToolTip(reason)
                self.preview.setItem(r, c, it)
        extra = ''
        if dels:
            extra += ' · 其中 %d 条右栏留空＝删除' % dels
        if spaces:
            extra += ' · %d 条替换为空格' % spaces
        if bad:
            label = '已识别 %d 条规则 · 跳过 %d 行%s' % (len(rules), len(bad), extra)
            color = '#b45309'
        elif not rules:
            label = '已识别 0 条规则 · 左栏填原文、右栏填新内容'
            color = '#15803d'
        else:
            label = '已识别 %d 条规则 · 左原文 / 右新内容，按序号一一对应%s' % (len(rules), extra)
            color = '#15803d'
        self.rules_status.setText(label)
        self.rules_status.setStyleSheet('color:%s' % color)

    def clear_rules(self):
        self._syncing = True
        try:
            self.old_edit.clear()
            self.new_edit.clear()
        finally:
            self._syncing = False
        self.update_preview()
        self.old_edit.setFocus()

    def restore_demo(self):
        self._syncing = True
        try:
            self.old_edit.setPlainText(DEFAULT_OLD)
            self.new_edit.clear()
        finally:
            self._syncing = False
        self._sync_lines(self.old_edit)
        self.update_preview()
        self.old_edit.setFocus()
        self.old_edit.selectAll()

    def _restore_settings(self):
        old_text = self.settings.value('oldcol', '', str)
        new_text = self.settings.value('newcol', '', str)
        fresh = not old_text.strip()
        self._syncing = True
        try:
            # 首次启动两栏留空：预置 AAAA/BBBB/CCCC 且右栏为空 = 三条「删除」规则，
            # 用户没填内容直接点开始会删掉正文，属于危险默认值。示例改由预览区展示。
            self.old_edit.setPlainText('' if fresh else old_text)
            self.new_edit.setPlainText('' if fresh else new_text)
        finally:
            self._syncing = False
        self._sync_lines(self.old_edit)
        self.chk_rename.setChecked(self.settings.value('rename', False, bool))
        self.chk_case.setChecked(self.settings.value('case_sensitive', False, bool))
        self.pick_dir = self.settings.value('pickdir', '', str)
        outdir = self.settings.value('outdir', '__DEFAULT__', str)
        if outdir == '__DEFAULT__':
            outdir = os.path.join(os.path.expanduser('~'), 'Desktop')
        self.out_edit.setText(outdir)
        self.on_mode_changed()
        self.update_preview()
        if fresh:
            self.old_edit.setFocus()

    def closeEvent(self, e):
        self.settings.setValue('oldcol', self.old_edit.toPlainText())
        self.settings.setValue('newcol', self.new_edit.toPlainText())
        self.settings.setValue('rename', self.chk_rename.isChecked())
        self.settings.setValue('case_sensitive', self.chk_case.isChecked())
        self.settings.setValue('outdir', self.out_edit.text())
        self.settings.setValue('pickdir', self.pick_dir)
        super().closeEvent(e)

    # ----------------------------- 文件操作 -----------------------------
    def dragEnterEvent(self, e):
        if e.mimeData() and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData() and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def add_paths(self, paths):
        added = 0
        for p in paths:
            if not p or not os.path.exists(p):
                continue
            if os.path.isdir(p):
                base = os.path.abspath(p)
                out_abs = os.path.abspath(self.out_edit.text().strip()) if self.out_edit.text().strip() else ''
                for root, _dirs, files in os.walk(base):
                    _dirs[:] = [d for d in _dirs
                                if not d.startswith('.')
                                and os.path.abspath(os.path.join(root, d)) != out_abs]
                    for name in files:
                        if self._supported(name):
                            full = os.path.join(root, name)
                            # 只保留文件夹内部的子文件夹层级，不再加拖入文件夹本身的名字：
                            # 直接放在该文件夹里的文件 -> 相对路径就是文件名 -> 输出平铺到输出位置
                            rel = os.path.relpath(full, base)
                            self._add_one(full, rel)
                            added += 1
            elif self._supported(p):
                self._add_one(p)
                added += 1
        if added:
            self._log('已添加 %d 个文件。' % added, True)
        else:
            self._log('未发现支持的文件（.docx / .xlsx / .doc / .xls 等）。', False)

    @staticmethod
    def _supported(path):
        return os.path.splitext(path)[1].lower() in (core.SUPPORTED | core.LEGACY)

    def _add_one(self, path, rel=None):
        path = os.path.abspath(path)
        if path not in self._file_set:
            self._file_set.add(path)
            self.files.append(path)
            self.file_rel[path] = rel
            self.lst.addItem(QListWidgetItem(os.path.basename(path)))

    def _refresh_placeholder(self):
        self.lst.clear()
        if not self.files:
            it = QListWidgetItem('把 .docx / .xlsx / .doc / .xls 文件拖到这里  ↓')
            it.setFlags(Qt.NoItemFlags)
            it.setForeground(Qt.gray)
            self.lst.addItem(it)
        else:
            # 重建列表项，保证界面与 self.files 始终一致（移除选中后剩余文件仍可见）
            for path in self.files:
                self.lst.addItem(QListWidgetItem(os.path.basename(path)))

    def _pick_dir(self):
        """文件对话框的初始目录：优先上次选择位置，其次第一个已添加文件所在目录，最后桌面。"""
        d = self.pick_dir
        if d and os.path.isdir(d):
            return d
        if self.files:
            d = os.path.dirname(os.path.abspath(self.files[0]))
            if os.path.isdir(d):
                return d
        d = os.path.join(os.path.expanduser('~'), 'Desktop')
        return d if os.path.isdir(d) else os.path.expanduser('~')

    def pick_files(self):
        fs, _ = QFileDialog.getOpenFileNames(
            self, '选择 Word / Excel 文件', self._pick_dir(), FILTER, FILTER.split(';;')[0])
        if fs:
            self.pick_dir = os.path.dirname(os.path.abspath(fs[0]))
            self.add_paths(fs)

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(
            self, '选择包含 Word / Excel 的文件夹', self._pick_dir())
        if d:
            self.pick_dir = os.path.abspath(d)
            self.add_paths([d])

    def remove_selected(self):
        rows = sorted((self.lst.row(i) for i in self.lst.selectedItems()), reverse=True)
        for r in rows:
            self.lst.takeItem(r)
            removed = self.files.pop(r)
            self._file_set.discard(removed)
            self.file_rel.pop(removed, None)
        self._refresh_placeholder()

    def clear_files(self):
        self.files.clear()
        self._file_set.clear()
        self.file_rel.clear()
        self._refresh_placeholder()

    # ----------------------------- 执行替换 -----------------------------
    def on_mode_changed(self, *_):
        saveas = self.chk_saveas.isChecked()
        for widget in (self.out_label, self.out_edit, self.out_btn):
            widget.setEnabled(saveas)
        if saveas:
            # 文案保持简短，与未勾选时长度接近，避免窗口尺寸变化；详细规则放 tooltip
            self.mode_note.setText('✔ 已勾选「另存」：生成新文件到输出位置，原文件不变，同名加 (1)')
            self.mode_note.setToolTip('文件名按替换规则原样输出，不额外加「-副本」；输出到下方「输出位置」指定目录，拖入文件夹内的子文件夹层级会保留，同名自动加 (1)')
            self.mode_note.setStyleSheet('color:#15803d')
        else:
            self.mode_note.setText('⚠ 默认不勾选：直接修改原文件，不生成新文件、不建文件夹、不产生备份')
            self.mode_note.setToolTip('')
            self.mode_note.setStyleSheet('color:#b45309')

    def pick_output_dir(self):
        current = self.out_edit.text() or os.path.join(os.path.expanduser('~'), 'Desktop')
        d = QFileDialog.getExistingDirectory(self, '选择另存输出文件夹', current)
        if d:
            self.out_edit.setText(d)
            self.on_mode_changed()

    def start_replace(self):
        if self.worker and self.worker.isRunning():
            return
        if not self.files:
            QMessageBox.information(self, '提示', '请先把 Word / Excel 文件拖进左侧列表。')
            return
        rules, bad = self.parse_rules()
        if not rules:
            QMessageBox.information(
                self, '填写说明',
                '请在右侧两栏填写替换内容。\n\n左栏写原文，右栏同一行写新内容，按左侧序号一一对应；\n'
                '回车换行新增一条。\n右栏留空 = 直接删除该原文；填一个空格 = 替换为空格。')
            return
        save_as = self.chk_saveas.isChecked()
        rename = self.chk_rename.isChecked()
        output_dir = self.out_edit.text().strip() if save_as else None
        self._last_saveas = save_as
        self._last_outdir = output_dir or ''
        self._last_rename = rename
        self.btn_run.setEnabled(False)
        self.bar.setRange(0, len(self.files))
        self.bar.setValue(0)
        self.bar.setFormat('%v / %m')
        mode = ('勾选「另存」：文件名按规则原样输出，写入%s，拖入文件夹内的子文件夹层级保留，同名加 (1)，原文件不改动'
                % ('「%s」' % output_dir if output_dir else '原文件所在目录')) if save_as else '默认：直接修改原文件，不生成任何新文件或备份'
        if rename:
            mode += '；同时替换文件名'
        self._log('【本次运行 %s】以下都是这一轮的日志，上面是上次残留'
                  % datetime.datetime.now().strftime('%H:%M:%S'), True)
        self._log('开始：处理 %d 个文件，共 %d 条规则；另存=%s 改名=%s 区分大小写=%s；%s…'
                  % (len(self.files), len(rules), '是' if save_as else '否',
                     '是' if rename else '否',
                     '是' if self.chk_case.isChecked() else '否', mode), True)
        self.worker = Worker(self.files, rules, save_as, rename, output_dir,
                             self.file_rel, self.chk_case.isChecked(), self)
        self.worker.log.connect(self._log)
        self.worker.prog.connect(self.bar.setValue)
        self.worker.done.connect(self.on_done)
        self.worker.start()

    def on_done(self, ok_n, bad_n, total_n, last_dir):
        self.btn_run.setEnabled(True)
        self._refresh_undo_button()
        if last_dir:
            self.last_dir = last_dir
        saveas = getattr(self, '_last_saveas', False)
        rename = getattr(self, '_last_rename', self.chk_rename.isChecked())
        tail = '已生成新文件，原文件未改动。' if saveas else '原文件已直接更新。'
        if rename:
            tail += ' 文件名也已按规则替换。'
        outdir = getattr(self, '_last_outdir', '')
        where = ('输出位置：\n%s' % outdir) if outdir else '原文件所在目录'
        result = ('结果已按你输入的文件名原样另存（同名自动加 (1)），保存在%s；\n原文件保持不变。' % where
                  if saveas else '结果已直接写入原文件；\n未生成任何新文件、备份或文件夹。')
        self._log('完成：成功 %d 个，失败 %d 个，共替换 %d 处；%s' % (ok_n, bad_n, total_n, tail), bad_n == 0)
        QMessageBox.information(
            self, '替换完成',
            '处理完成：\n\n成功 %d 个文件，失败 %d 个\n共替换 %d 处内容\n\n%s' % (ok_n, bad_n, total_n, result))

    def _refresh_undo_button(self):
        try:
            enabled = core.has_undo()
            self.btn_undo.setEnabled(enabled)
            tip = core.undo_summary()
            self.btn_undo.setToolTip(
                ('待撤销：%s；可连续点击逐步回退' % tip) if enabled
                else '暂无可撤销的操作（完成一次替换后自动可用）')
        except Exception:
            self.btn_undo.setEnabled(False)

    def do_undo(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, '提示', '正在处理文件，请等这一轮结束再撤销。')
            return
        summary = core.undo_summary()
        if not summary:
            QMessageBox.information(self, '撤销', '暂无可撤销的操作。')
            self._refresh_undo_button()
            return
        ret = QMessageBox.question(
            self, '撤销上一次替换',
            '确定撤销上一次替换吗？\n\n%s\n\n'
            '· 原地替换：还原为处理前的原始文件（字节级一致）\n'
            '· 另存：移除本次生成的文件，原文件本来就未改动\n'
            '· 被 WPS/Excel 占用的文件会提示失败，关掉后可再点一次' % summary,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        ok, fail, msgs = core.undo_last()
        for m in msgs:
            self._log(m, fail == 0 or m.startswith('✔'))
        self._refresh_undo_button()
        QMessageBox.information(
            self, '撤销' + ('完成' if fail == 0 else '部分完成'),
            '成功 %d 个，失败 %d 个\n\n%s' % (ok, fail, '\n'.join(msgs)))

    def open_folder(self):
        d = self.last_dir
        if not d:
            d = os.path.dirname(self.files[0]) if self.files else ''
        if not d or not os.path.isdir(d):
            d = os.path.join(os.path.expanduser('~'), 'Desktop')
        try:
            os.startfile(d)
        except Exception:
            QMessageBox.information(self, '打开文件夹', d)

    def run_selftest(self):
        lines, ok = core.selftest()
        text = '\n'.join(lines)
        self._log(text, ok)
        QMessageBox.information(self, '自检', '自检' + ('全部通过 ✔' if ok else '存在失败项 ✘') + '\n\n' + text)

    def _log_path(self):
        if self._log_file is not None:
            return self._log_file
        base = os.path.dirname(sys.executable if getattr(sys, 'frozen', False)
                               else os.path.abspath(__file__))
        path = os.path.join(base, '文档批量替换工具-运行日志.txt')
        try:
            with open(path, 'a', encoding='utf-8'):
                pass
        except OSError:
            path = os.path.join(tempfile.gettempdir(),
                                '文档批量替换工具-运行日志.txt')
        self._log_file = path
        return path

    def _log(self, text, good=True):
        if not good and not text.startswith(('✘', '⚠', '未', '失败')):
            text = '⚠ ' + text
        self.logview.appendPlainText(text)
        self.logview.moveCursor(QTextCursor.End)
        # 同步落盘：界面日志会被 setMaximumBlockCount 截断，文件里保留完整历史
        try:
            p = self._log_path()
            with open(p, 'a', encoding='utf-8') as f:
                if os.path.getsize(p) == 0:
                    f.write('\ufeff')
                f.write('[%s] %s\n' % (
                    datetime.datetime.now().strftime('%H:%M:%S'), text))
        except OSError:
            pass


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
