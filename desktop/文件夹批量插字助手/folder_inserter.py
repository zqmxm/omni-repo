# -*- coding: utf-8 -*-
"""
文件夹批量插字助手
==================
批量在子文件夹名称的指定字符位置插入内容。
支持：每个文件夹插入不同内容、从剪贴板批量粘贴（可整列粘贴）、
      实时预览、执行前确认、改名后一键撤销。

用法：选择父文件夹 -> 设置插入位置 -> 填写/粘贴内容 -> 预览 -> 开始批量改名
"""

import os
import re
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QColor, QIcon, QPixmap, QPainter
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QSpinBox, QComboBox, QCheckBox,
    QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox, QGroupBox,
    QAbstractItemView, QHeaderView, QStatusBar, QFrame, QPlainTextEdit
)

APP_NAME = "文件夹批量插字助手"
APP_VERSION = "1.5"
INVALID_CHARS = set('\\/:*?"<>|')  # Windows 文件名非法字符

COLOR_OK = QColor("#1b7f3a")
COLOR_ERR = QColor("#c62828")
COLOR_WARN = QColor("#b26a00")
COLOR_INFO = QColor("#666666")
BG_ERR = QColor("#fdecec")
BG_WARN = QColor("#fff6e5")


def natural_key(name):
    """让 2、10 这类数字按数值大小排序，而不是字典序。"""
    parts = re.split(r'(\d+)', name)
    return [(0, int(p)) if p.isdigit() else (1, p.lower()) for p in parts]


def insert_text(name, position, content, mode):
    """在 name 的第 position 个字符前/后插入 content（position 从 1 开始）。"""
    if not content:
        return name
    idx = position - 1
    if idx <= 0:
        return content + name
    if idx >= len(name):
        return name + content
    if mode == "after":
        return name[:idx + 1] + content + name[idx + 1:]
    return name[:idx] + content + name[idx:]


def delete_range(name, start, end):
    """删除 name 中从第 start 到第 end 个字符（1-based，含两端）。"""
    if end < start:
        return name
    a = start - 1
    b = min(end, len(name))
    if a >= len(name):
        return name
    return name[:a] + name[b:]


def make_icon():
    """生成一个简单的程序图标，免外部资源依赖。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#3b7ddd"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(6, 16, 52, 38, 6, 6)
    p.setBrush(QColor("#ffd166"))
    p.drawRoundedRect(12, 8, 40, 16, 4, 4)
    p.setPen(QColor("white"))
    p.setFont(QFont("Microsoft YaHei", 26, QFont.Bold))
    p.drawText(pix.rect().adjusted(0, 6, 0, 0), Qt.AlignCenter, "＋")
    p.end()
    return QIcon(pix)


class MainWindow(QMainWindow):
    COL_NO, COL_OLD, COL_CONTENT, COL_NEW, COL_STATUS = range(5)

    def __init__(self):
        super().__init__()
        self.parent_path = ""
        self.explicit_names = None  # 拖入多个文件夹时，只处理这几个
        self.last_renames = []  # [(文件夹路径, 旧名, 新名), ...]，用于撤销
        self.scroll_signals = True
        self.syncing = False  # 防止粘贴框与表格互相触发刷新
        self.setAcceptDrops(True)  # 允许把文件夹拖进窗口

        self.setWindowTitle(f"{APP_NAME}  v{APP_VERSION}")
        self.setWindowIcon(make_icon())
        self.resize(1120, 780)
        self.setMinimumSize(980, 640)
        self.setFont(QFont("Microsoft YaHei UI", 9))

        self._build_ui()
        self._apply_style()

        # 启动时保持空白，不自动带出上次打开的文件夹和内容
        self.update_preview()
        self.statusBar().showMessage("就绪：选择父文件夹后开始")

    # ---------- UI ----------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(14, 12, 14, 10)
        main.setSpacing(10)

        # 标题
        title = QLabel(f"📁  {APP_NAME}")
        title.setObjectName("title")
        main.addWidget(title)

        # 1. 文件夹选择
        g1 = QGroupBox("① 选择父文件夹（程序会处理它下面的所有子文件夹）")
        g1l = QHBoxLayout(g1)
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setAcceptDrops(False)
        self.path_edit.setPlaceholderText("例如：D:\\资料\\待整理")
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.clicked.connect(self.browse_folder)
        self.reload_btn = QPushButton("重新读取")
        self.reload_btn.clicked.connect(lambda: self.load_folders(reset_content=False))
        g1l.addWidget(self.path_edit, 1)
        g1l.addWidget(self.browse_btn)
        g1l.addWidget(self.reload_btn)
        main.addWidget(g1)
        drag_hint = QLabel("提示：也可以直接把文件夹拖到本窗口里；拖入多个文件夹时只处理这几个文件夹")
        drag_hint.setObjectName("hint")
        main.addWidget(drag_hint)

        # 2. 操作设置：插入 / 删除
        g2 = QGroupBox("② 操作设置")
        g2v = QVBoxLayout(g2)
        op_row = QHBoxLayout()
        op_row.addWidget(QLabel("操作："))
        self.op_combo = QComboBox()
        self.op_combo.addItem("插入内容", "insert")
        self.op_combo.addItem("删除字符", "delete")
        self.op_combo.currentIndexChanged.connect(self.update_preview)
        op_row.addWidget(self.op_combo)
        op_row.addStretch(1)
        g2v.addLayout(op_row)

        # 插入面板
        self.insert_panel = QWidget()
        il = QHBoxLayout(self.insert_panel)
        il.setContentsMargins(0, 0, 0, 0)
        il.addWidget(QLabel("在第"))
        self.pos_spin = QSpinBox()
        self.pos_spin.setRange(1, 999)
        self.pos_spin.setValue(1)
        self.pos_spin.setFixedWidth(70)
        self.pos_spin.valueChanged.connect(self.update_preview)
        il.addWidget(self.pos_spin)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("个字符之前", "before")
        self.mode_combo.addItem("个字符之后", "after")
        self.mode_combo.currentIndexChanged.connect(self.update_preview)
        il.addWidget(self.mode_combo)
        il.addSpacing(12)
        self.same_check = QCheckBox("所有文件夹插入相同内容：")
        self.same_check.stateChanged.connect(self.update_preview)
        il.addWidget(self.same_check)
        self.same_edit = QLineEdit()
        self.same_edit.setPlaceholderText("输入统一内容")
        self.same_edit.setEnabled(False)
        self.same_edit.textChanged.connect(self.update_preview)
        il.addWidget(self.same_edit, 1)
        g2v.addWidget(self.insert_panel)

        # 删除面板
        self.delete_panel = QWidget()
        dl = QHBoxLayout(self.delete_panel)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(QLabel("删除从"))
        self.del_from_spin = QSpinBox()
        self.del_from_spin.setRange(1, 999)
        self.del_from_spin.setValue(1)
        self.del_from_spin.setFixedWidth(70)
        self.del_from_spin.valueChanged.connect(self.update_preview)
        dl.addWidget(self.del_from_spin)
        dl.addWidget(QLabel("个字符起，到第"))
        self.del_to_spin = QSpinBox()
        self.del_to_spin.setRange(1, 999)
        self.del_to_spin.setValue(3)
        self.del_to_spin.setFixedWidth(70)
        self.del_to_spin.valueChanged.connect(self.update_preview)
        dl.addWidget(self.del_to_spin)
        dl.addWidget(QLabel("个字符（含）"))
        dl.addStretch(1)
        g2v.addWidget(self.delete_panel)
        self.delete_panel.hide()

        hint = QLabel("第 1 个字符 = 名称最开头；插入位置超出长度时自动加在末尾；删除区间为闭区间")
        hint.setObjectName("hint")
        main.addWidget(g2)
        main.addWidget(hint)

        # 3. 专用粘贴框
        self.g3 = QGroupBox("③ 粘贴内容（每行一条，按行顺序对应下面的文件夹）")
        g3 = self.g3
        g3l = QVBoxLayout(g3)
        paste_head = QHBoxLayout()
        paste_head.addWidget(QLabel("把内容整段粘贴到这里，自动填入下方列表："))
        paste_head.addStretch(1)
        self.paste_count = QLabel("0 条 / 0 个文件夹")
        self.paste_count.setObjectName("hint")
        paste_head.addWidget(self.paste_count)
        g3l.addLayout(paste_head)

        self.paste_edit = QPlainTextEdit()
        self.paste_edit.setAcceptDrops(False)  # 让文件夹拖放交给主窗口处理
        self.paste_edit.setPlaceholderText(
            "例如：\n销售部-\n技术部-\n财务部-\n\n从 Excel 复制一整列，直接 Ctrl+V 到这里即可")
        self.paste_edit.setFixedHeight(100)
        self.paste_edit.textChanged.connect(self.on_paste_box_changed)
        g3l.addWidget(self.paste_edit)

        paste_btn_row = QHBoxLayout()
        self.clipboard_btn = QPushButton("📋 从剪贴板粘贴")
        self.clipboard_btn.clicked.connect(self.paste_from_clipboard)
        paste_btn_row.addWidget(self.clipboard_btn)
        self.copy_old_btn = QPushButton("📄 复制原文件夹名")
        self.copy_old_btn.clicked.connect(lambda: self.copy_names("old"))
        self.copy_new_btn = QPushButton("📄 复制新文件夹名")
        self.copy_new_btn.clicked.connect(lambda: self.copy_names("new"))
        self.clear_paste_btn = QPushButton("清空粘贴框")
        self.clear_paste_btn.clicked.connect(self.clear_content)
        paste_btn_row.addWidget(self.copy_old_btn)
        paste_btn_row.addWidget(self.copy_new_btn)
        paste_btn_row.addWidget(self.clear_paste_btn)
        paste_btn_row.addStretch(1)
        g3l.addLayout(paste_btn_row)

        # 文件夹对应关系表
        table_hint = QLabel("对应关系（第三列也可双击单独修改）")
        table_hint.setObjectName("hint")
        g3l.addWidget(table_hint)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["序号", "原文件夹名", "插入内容（可编辑）", "新文件夹名（预览）", "状态"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.EditKeyPressed)
        hh = self.table.horizontalHeader()
        # 只让「新文件夹名（预览）」列拉伸占满剩余空间，明显更宽
        hh.setSectionResizeMode(self.COL_NO, QHeaderView.Fixed)
        hh.setSectionResizeMode(self.COL_OLD, QHeaderView.Interactive)
        hh.setSectionResizeMode(self.COL_CONTENT, QHeaderView.Interactive)
        hh.setSectionResizeMode(self.COL_NEW, QHeaderView.Stretch)
        hh.setSectionResizeMode(self.COL_STATUS, QHeaderView.Fixed)
        self.table.setColumnWidth(self.COL_NO, 52)
        self.table.setColumnWidth(self.COL_OLD, 230)
        self.table.setColumnWidth(self.COL_CONTENT, 210)
        self.table.setColumnWidth(self.COL_STATUS, 130)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(self.on_item_changed)
        g3l.addWidget(self.table)

        btn_row = QHBoxLayout()
        self.preview_btn = QPushButton("🔄 刷新预览")
        self.preview_btn.clicked.connect(self.update_preview)
        btn_row.addWidget(self.preview_btn)
        btn_row.addStretch(1)
        g3l.addLayout(btn_row)
        main.addWidget(g3, 1)

        # 4. 执行
        g4 = QGroupBox("④ 执行")
        g4l = QHBoxLayout(g4)
        self.count_label = QLabel("已读取 0 个文件夹")
        self.rename_btn = QPushButton("✅ 开始批量改名")
        self.rename_btn.setObjectName("primary")
        self.rename_btn.clicked.connect(self.rename_all)
        self.undo_btn = QPushButton("↩ 撤销上次改名")
        self.undo_btn.clicked.connect(self.undo_last)
        self.undo_btn.setEnabled(False)
        g4l.addWidget(self.count_label)
        g4l.addStretch(1)
        g4l.addWidget(self.undo_btn)
        g4l.addWidget(self.rename_btn)
        main.addWidget(g4)

        self.setStatusBar(QStatusBar())

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow { background: #f5f7fa; }
            #title { font-size: 19px; font-weight: bold; color: #1f3a5f; padding: 2px 0 4px 2px; }
            QGroupBox { font-weight: bold; color: #244; border: 1px solid #d5dce6;
                        border-radius: 6px; margin-top: 10px; background: white; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
            #hint { color: #7a8699; font-size: 9px; padding-left: 4px; }
            QLineEdit, QSpinBox, QComboBox { border: 1px solid #c8d1dd; border-radius: 4px;
                        padding: 5px 7px; background: white; }
            QLineEdit:focus, QSpinBox:focus { border-color: #3b7ddd; }
            QPlainTextEdit { border: 1px solid #c8d1dd; border-radius: 4px;
                        padding: 6px 8px; background: white; color: #223;
                        selection-background-color: #cfe0ff; }
            QPlainTextEdit:focus { border-color: #3b7ddd; }
            QPushButton { border: 1px solid #c8d1dd; border-radius: 4px; padding: 6px 12px;
                        background: white; color: #223; }
            QPushButton:hover { background: #eef4ff; border-color: #9dbdf0; }
            QPushButton#primary { background: #2f7de1; color: white; border-color: #2f7de1;
                        font-weight: bold; padding: 7px 18px; }
            QPushButton#primary:hover { background: #1f6ccd; }
            QTableWidget { border: 1px solid #d5dce6; border-radius: 4px; background: white;
                        gridline-color: #e8edf3; }
            QHeaderView::section { background: #eef2f7; border: 0; border-bottom: 1px solid #d5dce6;
                        padding: 6px; font-weight: bold; color: #334; }
            QTableWidget::item { padding: 3px 6px; }
            QStatusBar { color: #556; }
        """)

    # ---------- 数据 ----------
    # ---------- 拖放文件夹 ----------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not event.mimeData().hasUrls():
            super().dropEvent(event)
            return
        paths = [os.path.normpath(u.toLocalFile()) for u in event.mimeData().urls()]
        dirs = [p for p in paths if os.path.isdir(p)]
        event.acceptProposedAction()
        if not dirs:
            QMessageBox.information(self, "提示", "请拖入文件夹（不是文件）。")
            return

        if len(dirs) == 1:
            self.explicit_names = None
            self.path_edit.setText(dirs[0])
        else:
            parent = os.path.commonpath(dirs)
            if not os.path.isdir(parent) or len(parent) <= 3:
                parent = os.path.dirname(dirs[0])
            names = [os.path.basename(d) for d in dirs if os.path.dirname(d) == parent]
            if len(names) < len(dirs):
                QMessageBox.warning(self, "提示", "拖入的文件夹不在同一层级，已忽略不在同一目录下的文件夹。")
            if not names:
                return
            self.explicit_names = names
            self.path_edit.setText(parent)

        self.load_folders()
        self.statusBar().showMessage(f"已拖入 {len(dirs)} 个文件夹，共加载 {self.table.rowCount()} 项")

    def browse_folder(self):
        self.explicit_names = None
        path = QFileDialog.getExistingDirectory(self, "请选择父文件夹", self.path_edit.text())
        if path:
            self.path_edit.setText(path)
            self.load_folders()

    def load_folders(self, reset_content=True):
        path = self.path_edit.text().strip()
        if not path or not os.path.isdir(path):
            self.table.setRowCount(0)
            self.count_label.setText("已读取 0 个文件夹")
            return
        self.parent_path = path
        old_contents = []
        if not reset_content:
            for r in range(self.table.rowCount()):
                it = self.table.item(r, self.COL_CONTENT)
                old_contents.append(it.text() if it else "")

        if self.explicit_names:
            names = [n for n in self.explicit_names if os.path.isdir(os.path.join(path, n))]
        else:
            names = [n for n in os.listdir(path) if os.path.isdir(os.path.join(path, n))]
        names.sort(key=natural_key)

        self.scroll_signals = False
        self.table.setRowCount(len(names))
        for r, name in enumerate(names):
            self._set_cell(r, self.COL_NO, str(r + 1), editable=False, align=Qt.AlignCenter)
            self._set_cell(r, self.COL_OLD, name, editable=False)
            content = old_contents[r] if r < len(old_contents) else ""
            self._set_cell(r, self.COL_CONTENT, content, editable=True)
            self._set_cell(r, self.COL_NEW, "", editable=False)
            self._set_cell(r, self.COL_STATUS, "", editable=False, align=Qt.AlignCenter)
        self.scroll_signals = True

        self.count_label.setText(f"已读取 {len(names)} 个文件夹")
        self.statusBar().showMessage(f"已读取 {len(names)} 个子文件夹：{path}")
        self.sync_paste_box_from_table()
        self.update_preview()

    def _set_cell(self, row, col, text, editable=True, align=None):
        item = QTableWidgetItem(text)
        if not editable:
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        if align is not None:
            item.setTextAlignment(align | Qt.AlignVCenter)
        self.table.setItem(row, col, item)

    def on_item_changed(self, item):
        if not self.scroll_signals:
            return
        if item.column() == self.COL_CONTENT:
            self.sync_paste_box_from_table()
        self.update_preview()

    @staticmethod
    def parse_paste_text(text):
        """按行拆分粘贴文本；从 Excel 整列粘贴时只取第一列。"""
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        lines = text.split('\n')
        if text.endswith('\n'):
            lines = lines[:-1]
        return [ln.split('\t')[0] for ln in lines]

    def apply_paste_lines(self, lines):
        self.scroll_signals = False
        for r in range(self.table.rowCount()):
            value = lines[r] if r < len(lines) else ""
            self._set_cell(r, self.COL_CONTENT, value, editable=True)
        self.scroll_signals = True
        self.update_count()

    def on_paste_box_changed(self):
        if self.syncing:
            return
        self.apply_paste_lines(self.parse_paste_text(self.paste_edit.toPlainText()))
        self.update_preview()

    def sync_paste_box_from_table(self):
        lines = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, self.COL_CONTENT)
            lines.append(it.text() if it else "")
        self.syncing = True
        self.paste_edit.setPlainText('\n'.join(lines).rstrip('\n'))
        self.syncing = False
        self.update_count()

    def update_count(self):
        lines = self.parse_paste_text(self.paste_edit.toPlainText())
        n = sum(1 for x in lines if x != "")  # 空格也算内容，只有完全空行不算
        total = self.table.rowCount()
        extra = "（超出部分已忽略）" if n > total else ""
        self.paste_count.setText(f"{n} 条 / {total} 个文件夹{extra}")
        self.paste_count.setStyleSheet(f"color: {'#c62828' if n > total else '#1b7f3a'};")

    def effective_content(self, row):
        if self.same_check.isChecked():
            return self.same_edit.text()
        it = self.table.item(row, self.COL_CONTENT)
        return it.text() if it else ""

    def compute_new_name(self, row):
        old_item = self.table.item(row, self.COL_OLD)
        if old_item is None:
            return "", "", "无数据", COLOR_ERR, BG_ERR
        old = old_item.text()

        if self.op_combo.currentData() == "delete":
            start = self.del_from_spin.value()
            end = self.del_to_spin.value()
            if end < start:
                return old, old, "起止位置错误", COLOR_ERR, BG_ERR
            new = delete_range(old, start, end)
            if not new:
                return old, old, "结果为空名称", COLOR_ERR, BG_ERR
            if new == old:
                return old, new, "超出长度-无变化", COLOR_WARN, BG_WARN
            return old, new, "可改名", COLOR_OK, None

        content = self.effective_content(row)
        if not content:
            return old, old, "未填内容-跳过", COLOR_INFO, None

        bad = sorted(set(content) & INVALID_CHARS)
        if bad:
            return old, old, "含非法字符 ×\\/:*?\"<>|", COLOR_ERR, BG_ERR

        new = insert_text(old, self.pos_spin.value(), content, self.mode_combo.currentData())
        if new == old:
            return old, new, "无变化", COLOR_WARN, BG_WARN
        return old, new, "可改名", COLOR_OK, None

    def update_preview(self):
        is_delete = self.op_combo.currentData() == "delete"
        self.insert_panel.setVisible(not is_delete)
        self.delete_panel.setVisible(is_delete)
        self.g3.setTitle("③ 删除模式（无需填写内容，可复制文件夹名）" if is_delete
                         else "③ 粘贴内容（每行一条，按行顺序对应下面的文件夹）")
        use_same = (not is_delete) and self.same_check.isChecked()
        self.same_edit.setEnabled(use_same)
        self.paste_edit.setDisabled(is_delete or use_same)
        self.clipboard_btn.setDisabled(is_delete or use_same)
        self.clear_paste_btn.setDisabled(is_delete or use_same)

        if not self.parent_path:
            return

        results = []
        for r in range(self.table.rowCount()):
            old, new, status, color, bg = self.compute_new_name(r)
            results.append((r, old, new, status, color, bg))

        # 检测新名称重复
        seen = {}
        for _, old, new, status, color, bg in results:
            if status == "可改名":
                seen[new] = seen.get(new, 0) + 1
        existing = set()
        try:
            existing = set(os.listdir(self.parent_path))
        except OSError:
            pass

        self.scroll_signals = False
        for r, old, new, status, color, bg in results:
            self._set_cell(r, self.COL_NEW, new, editable=False)
            st = status
            st_color, st_bg = color, bg
            if status == "可改名":
                if seen.get(new, 0) > 1:
                    st, st_color, st_bg = "新名称重复!", COLOR_ERR, BG_ERR
                elif new in existing and new != old:
                    st, st_color, st_bg = "目标已存在!", COLOR_ERR, BG_ERR
            it = self.table.item(r, self.COL_STATUS)
            it.setText(st)
            it.setForeground(st_color)
            if st_bg:
                it.setBackground(st_bg)
            else:
                it.setBackground(QColor("white"))
            ni = self.table.item(r, self.COL_NEW)
            ni.setForeground(st_color)
        self.scroll_signals = True

    def copy_names(self, which):
        """把某一列的文件夹名批量复制到剪贴板，每行一个。"""
        col = self.COL_OLD if which == "old" else self.COL_NEW
        names = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, col)
            names.append(it.text() if it else "")
        if not names:
            QMessageBox.information(self, "提示", "请先选择父文件夹并读取子文件夹。")
            return
        QApplication.clipboard().setText('\n'.join(names))
        label = "原" if which == "old" else "新"
        self.statusBar().showMessage(f"已复制 {len(names)} 个{label}文件夹名到剪贴板（每行一个）")

    def paste_from_clipboard(self):
        if self.table.rowCount() == 0:
            QMessageBox.information(self, "提示", "请先选择父文件夹并读取子文件夹。")
            return
        text = QApplication.clipboard().text()
        if text == "":
            QMessageBox.information(self, "提示", "剪贴板里没有内容。请先复制一列/多行文本。")
            return
        self.paste_edit.setPlainText(text)
        self.paste_edit.setFocus()
        n = len(self.parse_paste_text(text))
        if n > self.table.rowCount():
            QMessageBox.warning(self, "注意", f"剪贴板有 {n} 行，文件夹只有 {self.table.rowCount()} 个，多余内容已忽略。")
        else:
            self.statusBar().showMessage(f"已粘贴 {n} 条内容到粘贴框")

    def clear_content(self):
        self.same_edit.clear()
        self.syncing = True
        self.paste_edit.clear()
        self.syncing = False
        self.scroll_signals = False
        for r in range(self.table.rowCount()):
            self._set_cell(r, self.COL_CONTENT, "", editable=True)
        self.scroll_signals = True
        self.update_count()
        self.update_preview()

    # ---------- 改名 ----------
    def collect_plan(self):
        """返回 (待改列表, 跳过数)，待改元素为 (行号, 旧名, 新名, 完整旧路径, 完整新路径)"""
        plan, skipped = [], 0
        targets = {}
        existing = set(os.listdir(self.parent_path))
        for r in range(self.table.rowCount()):
            old, new, status, _, _ = self.compute_new_name(r)
            if status != "可改名":
                skipped += 1
                continue
            if targets.get(new) or (new in existing and new != old):
                skipped += 1
                continue
            targets[new] = True
            plan.append((r, old, new,
                         os.path.join(self.parent_path, old),
                         os.path.join(self.parent_path, new)))
        return plan, skipped

    def rename_all(self):
        if not self.parent_path or not os.path.isdir(self.parent_path):
            QMessageBox.warning(self, "提示", "请先选择有效的父文件夹。")
            return
        plan, skipped = self.collect_plan()
        if not plan:
            QMessageBox.information(self, "提示", "没有可执行的改名项。\n请检查是否已填写插入内容、位置是否正确。")
            return

        preview_text = "\n".join(f"{i + 1}. {old}  →  {new}" for i, (_, old, new, _, _) in enumerate(plan[:12]))
        if len(plan) > 12:
            preview_text += f"\n…… 还有 {len(plan) - 12} 项"
        msg = f"即将修改 {len(plan)} 个文件夹名称"
        if skipped:
            msg += f"，跳过 {skipped} 项（未填内容 / 非法字符 / 重名）"
        msg += f"。\n\n{preview_text}\n\n确定继续吗？"

        reply = QMessageBox.question(self, "确认批量改名", msg,
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return

        done, failed = [], []
        for _, old, new, old_path, new_path in plan:
            try:
                if not os.path.isdir(old_path):
                    failed.append((old, "原文件夹不存在"))
                    continue
                if os.path.exists(new_path):
                    failed.append((old, "目标名称已存在"))
                    continue
                os.rename(old_path, new_path)
                done.append((new_path, old, new))
            except OSError as e:
                failed.append((old, str(e)))

        self.last_renames = done
        self.undo_btn.setEnabled(bool(done))
        self.load_folders(reset_content=False)

        result = f"✅ 成功改名 {len(done)} 个文件夹"
        if failed:
            result += f"\n❌ 失败 {len(failed)} 个：\n" + "\n".join(
                f"   · {n}：{reason}" for n, reason in failed[:8])
        QMessageBox.information(self, "完成", result)
        self.statusBar().showMessage(result.replace("\n", "  "))

    def undo_last(self):
        if not self.last_renames:
            return
        reply = QMessageBox.question(
            self, "撤销改名",
            f"将上次改名的 {len(self.last_renames)} 个文件夹恢复为原名称，确定吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        done, failed = 0, []
        for new_path, old, new in reversed(self.last_renames):
            old_path = os.path.join(os.path.dirname(new_path), old)
            try:
                if not os.path.isdir(new_path):
                    failed.append(new)
                    continue
                if os.path.exists(old_path):
                    failed.append(new)
                    continue
                os.rename(new_path, old_path)
                done += 1
            except OSError:
                failed.append(new)
        self.last_renames = []
        self.undo_btn.setEnabled(False)
        self.load_folders(reset_content=False)
        msg = f"已恢复 {done} 个文件夹名称"
        if failed:
            msg += f"，{len(failed)} 个恢复失败（名称可能被占用）"
        QMessageBox.information(self, "撤销完成", msg)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
