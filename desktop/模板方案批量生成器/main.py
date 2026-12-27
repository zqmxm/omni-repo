"""模板方案批量生成器 · Windows 桌面界面（PySide6）。

拖入模板文件/文件夹 + 替换规则表 → 按每组方案生成独立输出文件夹。
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QThread, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)

import generator
from rules import RuleError, Scheme, make_rule_template, parse_rules

APP_NAME = "模板方案批量生成器"
SUPPORTED_FILTER = "模板文件 (*.xls *.xlsx *.doc *.docx *.pdf);;所有文件 (*.*)"


def _url_paths(event) -> list[str]:
    out = []
    for url in event.mimeData().urls():
        if url.isLocalFile():
            out.append(url.toLocalFile())
    return out


class TemplateDropList(QListWidget):
    """模板拖入区：支持多文件、多文件夹混合拖放。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setMinimumHeight(90)
        self.setToolTip("可同时拖入多个 .xls/.xlsx/.doc/.docx/.pdf 文件与文件夹")

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent):
        paths = _url_paths(event)
        if paths:
            event.acceptProposedAction()
            self.window().add_templates(paths)
        else:
            super().dropEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            for item in self.selectedItems():
                self.takeItem(self.row(item))
            self.window().on_templates_changed()
        else:
            super().keyPressEvent(event)


class RuleDropBox(QFrame):
    """替换规则表拖入区。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("ruleDropBox")
        self.setMinimumHeight(66)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent):
        paths = _url_paths(event)
        if paths:
            event.acceptProposedAction()
            self.window().load_rules(paths[0])
        else:
            super().dropEvent(event)


class Worker(QThread):
    log = Signal(str)
    progress = Signal(int, int, str)
    item_progress = Signal(int, int, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, templates, schemes, output_root, options, parent=None):
        super().__init__(parent)
        self.templates = templates
        self.schemes = schemes
        self.output_root = output_root
        self.options = options
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            res = generator.generate(
                self.templates, self.schemes, self.output_root, self.options,
                log=self.log.emit, progress=self.progress.emit,
                cancel=lambda: self._cancelled,
                item_progress=self.item_progress.emit,
            )
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(f"{exc}\n\n{traceback.format_exc(limit=3)}")


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("替换规则表 · 填写说明")
        self.resize(800, 560)
        layout = QVBoxLayout(self)
        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml("""
        <h3>替换规则表怎么填？</h3>
        <p style="background:#FEF3C7;padding:10px;border-radius:6px;color:#92400E;">
        <b>第一行横着列原内容，第一列竖着列方案；一行 = 一个输出文件夹。</b><br>
        模板已预置 <b>10 列</b>原内容（AAAA～EEEE + 5 列空白）和 <b>20 行方案名</b>（模板1～模板20）；
        同一行所有非空交叉格一起放进这一个文件夹，交叉格全空的行自动跳过。
        </p>
        <p>只填工作簿第一个工作表「<b>替换规则</b>」，第 4 行蓝色列填各处原内容，第 5 行起每行一个方案（示例）：</p>
        <table border="1" cellspacing="0" cellpadding="4" style="border-collapse:collapse;font-size:12px;">
          <tr style="background:#2563EB;color:#fff;">
            <th>方案名↓ / 原内容→</th><th>AAAA</th><th>BBBB</th><th>CCCC</th><th>适用范围</th>
          </tr>
          <tr style="background:#EFF6FF;">
            <td><b>模板1</b></td><td>甲公司</td><td>李四</td><td>…</td><td>两者</td>
          </tr>
          <tr style="background:#ECFDF5;">
            <td><b>模板2</b></td><td>乙公司</td><td>王五</td><td>…</td><td>两者</td>
          </tr>
          <tr style="background:#FFFBEB;">
            <td><b>模板3</b></td><td>丙公司</td><td>赵六</td><td>…</td><td>两者</td>
          </tr>
        </table>
        <p style="font-size:12px;color:#4B5563;">
        上表会生成 <code>01_模板1</code>、<code>02_模板2</code>、<code>03_模板3</code> 三个文件夹：
        每个文件夹里，文件名和内容中的各处原文都被替换成<b>同一行</b>的文字，三套结果各不相同。
        </p>
        <ul>
          <li><b>替换很多条不同原文</b>：第 4 行 B~F 预置 AAAA～EEEE 占位，G~K 留空；
              把 B~F 改成你的真实原文，超过 10 条在 L 列前插入新列继续填，数量不限。</li>
          <li><b>生成很多套不同结果</b>：A5~A24 已预置「模板1～模板20」，在哪行填交叉格就生成哪套；
              不够继续往下加行，行数不限；没填的行自动跳过，不用删。</li>
          <li><b>交叉格留空</b>：该方案不替换这一处原文；要删除原文请填一个空格。</li>
          <li><b>适用范围</b>：<code>两者</code>（默认，文件名+内容）／
              <code>文件名</code>／<code>内容</code>；对本行所有替换生效，同一行按列从左到右依次执行。</li>
          <li><b>文件支持</b>：.xls、.xlsx、.doc、.docx、.pdf；PDF 仅替换可编辑文本，
              扫描图片文字无法替换；结果不覆盖原模板，同名自动加序号。</li>
        </ul>
        <p>点击主界面「<b>生成规则表模板</b>」即可获得带「填写示例」和「填写说明」的现成 xlsx。</p>
        """)
        layout.addWidget(text)
        btn = QPushButton("知道了")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, alignment=Qt.AlignRight)


class MainWindow(QWidget):
    def __init__(self, settings: QSettings | None = None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1020, 820)
        self.setMinimumWidth(860)
        self.setMinimumHeight(700)
        self._settings = settings if settings is not None else QSettings("omni-repo", "template-batch-generator")
        self._restore_geometry()
        self.setAcceptDrops(True)
        self.schemes: list[Scheme] = []
        self.rule_path = ""
        self.output_manual = False
        self._updating_output = False
        self.worker: Worker | None = None

        self._build_ui()
        self._set_empty_schemes()

    # ---------- 窗口大小记忆 ----------
    def _restore_geometry(self):
        """恢复上次关闭时的窗口大小和位置；首次运行使用默认尺寸。"""
        geo = self._settings.value("windowGeometry")
        if isinstance(geo, (list, tuple)) and len(geo) == 4:
            try:
                x, y, w, h = (int(v) for v in geo)
                self.resize(w, h)
                self.move(x, y)
            except (TypeError, ValueError):
                pass
        if self._settings.value("maximized", False, type=bool):
            self.showMaximized()

    def closeEvent(self, event):
        if not self.isMaximized():
            pos = self.pos()
            self._settings.setValue(
                "windowGeometry", [pos.x(), pos.y(), self.width(), self.height()]
            )
        self._settings.setValue("maximized", self.isMaximized())
        self._settings.sync()
        super().closeEvent(event)

    # ---------- 界面 ----------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)

        title = QLabel(APP_NAME)
        title.setObjectName("titleLabel")
        sub = QLabel("按「替换规则表」中的多组方案，批量生成文件名与文件内容均已替换的完整文件夹")
        sub.setObjectName("subLabel")
        root.addWidget(title)
        root.addWidget(sub)

        # 一、模板输入区
        card1 = QFrame()
        card1.setObjectName("card")
        v1 = QVBoxLayout(card1)
        h1 = QHBoxLayout()
        h1.addWidget(QLabel("一、模板输入区"))
        h1.addStretch()
        for text, slot in (("添加文件", self.pick_template_files),
                           ("添加文件夹", self.pick_template_dir),
                           ("清空", self.clear_templates)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h1.addWidget(b)
        v1.addLayout(h1)
        self.tpl_list = TemplateDropList()
        self.tpl_list.addItem(QListWidgetItem("把 .xls / .xlsx / .doc / .docx / .pdf 文件或整个文件夹拖到这里（可混合、可批量）"))
        self.tpl_list.itemChanged.connect(lambda _: None)
        v1.addWidget(self.tpl_list)
        root.addWidget(card1)

        # 二、替换规则区
        card2 = QFrame()
        card2.setObjectName("card")
        v2 = QVBoxLayout(card2)
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("二、替换规则区"))
        h2.addStretch()
        for text, slot in (("清空规则表", self.clear_rules),
                           ("选择规则表", self.pick_rules),
                           ("生成规则表模板", self.export_template),
                           ("填写说明", self.show_help)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h2.addWidget(b)
        v2.addLayout(h2)
        self.rule_box = RuleDropBox()
        rb = QVBoxLayout(self.rule_box)
        self.rule_label = QLabel("把 .xlsx 替换规则表拖到这里，或点击「选择规则表」")
        self.rule_label.setObjectName("dropHint")
        rb.addWidget(self.rule_label)
        v2.addWidget(self.rule_box)
        self.preview = SchemeTable()
        v2.addWidget(self.preview)
        root.addWidget(card2)

        # 三、输出设置与批量生成
        card3 = QFrame()
        card3.setObjectName("card")
        v3 = QVBoxLayout(card3)
        h3 = QHBoxLayout()
        h3.addWidget(QLabel("三、输出根目录"))
        h3.addStretch()
        v3.addLayout(h3)
        row = QHBoxLayout()
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("留空则默认放在模板同级的 output 文件夹")
        self.out_edit.textChanged.connect(self._on_output_edited)
        row.addWidget(self.out_edit)
        b_browse = QPushButton("浏览…")
        b_browse.clicked.connect(self.pick_output)
        row.addWidget(b_browse)
        b_open = QPushButton("打开输出目录")
        b_open.clicked.connect(self.open_output)
        row.addWidget(b_open)
        v3.addLayout(row)

        opts = QGridLayout()
        self.cb_name = QCheckBox("替换文件名")
        self.cb_content = QCheckBox("替换文件内容")
        self.cb_subdir = QCheckBox("同时替换子文件夹名")
        self.cb_pdf_meta = QCheckBox("替换 PDF 文档属性")
        self.cb_case = QCheckBox("区分英文大小写")
        self.cb_other = QCheckBox("文件夹内其他格式原样复制")
        for cb in (self.cb_name, self.cb_content, self.cb_subdir,
                   self.cb_pdf_meta, self.cb_case, self.cb_other):
            cb.setChecked(True)
        opts.addWidget(self.cb_name, 0, 0)
        opts.addWidget(self.cb_content, 0, 1)
        opts.addWidget(self.cb_subdir, 0, 2)
        opts.addWidget(self.cb_pdf_meta, 1, 0)
        opts.addWidget(self.cb_case, 1, 1)
        opts.addWidget(self.cb_other, 1, 2)
        v3.addLayout(opts)

        run_row = QHBoxLayout()
        self.start_btn = QPushButton("开始批量生成")
        self.start_btn.setObjectName("startButton")
        self.start_btn.clicked.connect(self.start_generate)
        run_row.addWidget(self.start_btn)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_generate)
        run_row.addWidget(self.cancel_btn)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        run_row.addWidget(self.progress, 1)
        v3.addLayout(run_row)
        root.addWidget(card3)

        root.addWidget(QLabel("运行日志"))
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(105)
        root.addWidget(self.log_view)

    def log(self, msg: str):
        self.log_view.append(msg)

    # ---------- 模板 ----------
    def add_templates(self, paths: list[str]):
        existing = set()
        for i in range(self.tpl_list.count()):
            existing.add(self.tpl_list.item(i).data(Qt.UserRole))
        # 清空占位提示项
        if self.tpl_list.count() == 1 and not self.tpl_list.item(0).data(Qt.UserRole):
            self.tpl_list.clear()
        added = 0
        for raw in paths:
            p = str(Path(raw).resolve())
            if p in existing:
                continue
            if not os.path.exists(p):
                self.log(f"⚠ 路径不存在：{p}")
                continue
            item = QListWidgetItem(("📁 " if os.path.isdir(p) else "📄 ") + os.path.basename(p))
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self.tpl_list.addItem(item)
            existing.add(p)
            added += 1
        self.on_templates_changed()
        if added:
            self.log(f"已添加 {added} 个模板项")

    def template_paths(self) -> list[str]:
        return [self.tpl_list.item(i).data(Qt.UserRole)
                for i in range(self.tpl_list.count())
                if self.tpl_list.item(i).data(Qt.UserRole)]

    def _on_output_edited(self, _text: str):
        # 程序自动回填默认输出路径时，不应把「手动指定」标记为 True
        if not self._updating_output:
            self.output_manual = True

    def on_templates_changed(self):
        if not self.output_manual:
            items = self._safe_collect()
            if items:
                self._updating_output = True
                try:
                    self.out_edit.setText(str(generator.default_output_root(items)))
                finally:
                    self._updating_output = False

    def _safe_collect(self):
        try:
            return generator.collect_templates(self.template_paths())
        except Exception:
            return []

    def pick_template_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择模板文件", "", SUPPORTED_FILTER)
        if paths:
            self.add_templates(paths)

    def pick_template_dir(self):
        p = QFileDialog.getExistingDirectory(self, "选择模板文件夹")
        if p:
            self.add_templates([p])

    def clear_templates(self):
        self.tpl_list.clear()
        self.tpl_list.addItem(QListWidgetItem("把 .xls / .xlsx / .doc / .docx / .pdf 文件或整个文件夹拖到这里（可混合、可批量）"))
        self.on_templates_changed()

    # ---------- 规则表 ----------
    def load_rules(self, path: str):
        try:
            schemes, sheet = parse_rules(path)
        except RuleError as exc:
            QMessageBox.critical(self, "规则表读取失败", str(exc))
            self.log("✗ 规则表读取失败：" + str(exc).replace("\n", " "))
            return
        except Exception as exc:
            msg = f"读取规则表时发生意外错误：\n{exc}"
            QMessageBox.critical(self, "规则表读取失败", msg)
            self.log("✗ 规则表读取失败：" + str(exc).replace("\n", " "))
            return
        self.schemes = schemes
        self.rule_path = path
        # 规则表本身不应当被当作模板参与生成
        target = Path(path).resolve()
        for i in range(self.tpl_list.count() - 1, -1, -1):
            p = self.tpl_list.item(i).data(Qt.UserRole)
            if p and Path(p).resolve() == target:
                self.tpl_list.takeItem(i)
        total_rules = sum(len(s.rules) for s in schemes)
        self.rule_label.setText(
            f"已加载：{os.path.basename(path)}　（工作表：{sheet}，"
            f"共 {len(schemes)} 组方案 / {total_rules} 条规则）"
        )
        self.preview.set_schemes(schemes)
        self.log(f"✓ 已读取规则表：{path}，共 {len(schemes)} 组方案、{total_rules} 条规则")
        named = [s.name for s in schemes if s.name]
        dup = sorted({n for n in named if named.count(n) > 1})
        if dup:
            self.log("⚠ 方案名重复，已按行顺序自动编号区分：" + "、".join(dup))

    def clear_rules(self):
        self.schemes = []
        self.rule_path = ""
        self.rule_label.setText("把 .xlsx 替换规则表拖到这里，或点击「选择规则表」")
        self.preview.set_schemes([])
        self.log("✓ 已清空规则表")

    def pick_rules(self):
        p, _ = QFileDialog.getOpenFileName(self, "选择替换规则表", "", "Excel 规则表 (*.xlsx)")
        if p:
            self.load_rules(p)

    def export_template(self):
        default = str(Path.home() / "Desktop" / "替换规则表模板.xlsx")
        p, _ = QFileDialog.getSaveFileName(self, "保存规则表模板", default, "Excel 文件 (*.xlsx)")
        if not p:
            return
        try:
            make_rule_template(p)
            self.log(f"✓ 已生成规则表模板：{p}")
            QMessageBox.information(
                self, "已生成",
                f"规则表模板已保存到：\n{p}\n\n"
                "打开后按「替换规则」表中的示例行填写即可，"
                "「填写说明」工作表里有详细说明。"
            )
        except Exception as exc:
            QMessageBox.critical(self, "生成失败", str(exc))

    def show_help(self):
        HelpDialog(self).exec()

    def _set_empty_schemes(self):
        self.preview.set_schemes([])

    # ---------- 输出与执行 ----------
    def pick_output(self):
        p = QFileDialog.getExistingDirectory(self, "选择输出根目录", self.out_edit.text())
        if p:
            self.out_edit.setText(p)
            self.output_manual = True

    def open_output(self):
        p = self.out_edit.text().strip()
        if not p:
            items = self._safe_collect()
            if items:
                p = str(generator.default_output_root(items))
        if p and os.path.isdir(p):
            os.startfile(p)
        else:
            QMessageBox.information(self, "提示", "输出目录还不存在，请先点击「开始批量生成」。")

    def options(self) -> generator.Options:
        return generator.Options(
            replace_name=self.cb_name.isChecked(),
            replace_content=self.cb_content.isChecked(),
            replace_subdirs=self.cb_subdir.isChecked(),
            replace_pdf_metadata=self.cb_pdf_meta.isChecked(),
            case_sensitive=self.cb_case.isChecked(),
            copy_other_files=self.cb_other.isChecked(),
        )

    def start_generate(self):
        if self.worker and self.worker.isRunning():
            return
        try:
            templates = generator.collect_templates(self.template_paths())
        except generator.GeneratorError as exc:
            QMessageBox.warning(self, "模板有误", str(exc))
            return
        if not templates:
            QMessageBox.warning(self, "请先添加模板", "请拖入至少一个模板文件或文件夹。")
            return
        if not self.schemes:
            QMessageBox.warning(self, "请先导入规则表", "请拖入或选择一份 .xlsx 替换规则表。")
            return
        out = self.out_edit.text().strip()
        if not out:
            out = str(generator.default_output_root(templates))
            self._updating_output = True
            try:
                self.out_edit.setText(out)
            finally:
                self._updating_output = False
        out_path = Path(out).expanduser().resolve()
        if out_path == Path(templates[0].path.parent).resolve() or any(
            t.is_dir and (out_path == t.path or t.path in out_path.parents)
            for t in templates
        ):
            QMessageBox.warning(
                self, "输出目录不安全",
                "输出根目录不能与模板放在同一文件夹，也不能放在模板文件夹内部，请另选一个目录。"
            )
            return

        self.log("=" * 60)
        self.log(f"开始生成：{len(templates)} 个模板项 × {len(self.schemes)} 组方案")
        self.start_btn.setEnabled(False)
        self.start_btn.setText("生成中…")
        self.cancel_btn.setEnabled(True)
        self.progress.setValue(0)
        self.worker = Worker(templates, self.schemes, out, self.options(), self)
        self.worker.log.connect(self.log)
        self.worker.progress.connect(self._on_progress)
        self.worker.item_progress.connect(self._on_item_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def cancel_generate(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.log("⚠ 正在取消，等当前文件处理完即停止…")

    def _restore_run_buttons(self):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("开始批量生成")
        self.cancel_btn.setEnabled(False)

    def _on_progress(self, cur: int, total: int, label: str):
        self.progress.setValue(int(cur * 100 / max(1, total)))

    def _on_item_progress(self, cur: int, total: int, label: str):
        # 按文件平滑推进，最多到 99%，最后一步由 _on_done 置 100%
        self.progress.setValue(min(99, int(cur * 99 / max(1, total))))

    def _on_failed(self, msg: str):
        self._restore_run_buttons()
        self.log("✗ " + msg.splitlines()[0])
        QMessageBox.critical(self, "生成失败", msg)

    def _on_done(self, res: generator.GenerateResult):
        self._restore_run_buttons()
        self.progress.setValue(100)
        cancelled = any("已按用户要求取消" in w for w in res.warnings)
        self.log(f"{'已取消' if cancelled else '完成'}：共 {len(res.scheme_dirs)} 套方案、"
                 f"{res.files_written} 个文件、{res.replacements} 处内容替换")
        for w in res.warnings:
            self.log("⚠ " + w)
        for e in res.errors:
            self.log("✗ " + e)
        msg = (f"{'已取消生成' if cancelled else '批量生成完成！'}\n\n"
               f"方案套数：{len(res.scheme_dirs)}\n"
               f"输出文件：{res.files_written} 个\n"
               f"内容替换：{res.replacements} 处\n"
               f"输出目录：{res.output_root}")
        if res.warnings:
            msg += f"\n\n提示 {len(res.warnings)} 条，详见运行日志。"
        if res.errors:
            msg += f"\n\n失败 {len(res.errors)} 个文件，详见运行日志。"
        box = QMessageBox(self)
        box.setWindowTitle("已取消生成" if cancelled else
                           ("生成完成（有失败）" if res.errors else "生成完成"))
        box.setIcon(QMessageBox.Warning if res.errors or cancelled else QMessageBox.Information)
        box.setText(msg)
        open_btn = box.addButton("打开输出目录", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Ok)
        box.exec()
        if box.clickedButton() == open_btn:
            os.startfile(str(res.output_root))

    # ---------- 窗口级拖放 ----------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = _url_paths(event)
        if paths:
            event.acceptProposedAction()
            self.add_templates(paths)


class SchemeTable(QTableWidget):
    """方案预览表。"""

    def __init__(self, parent=None):
        super().__init__(0, 4, parent)
        self.setHorizontalHeaderLabels(["序号", "方案名", "输出文件夹", "规则预览"])
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectRows)
        self.setMinimumHeight(130)
        self.setMaximumHeight(190)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(30)
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)

    @staticmethod
    def _visible(s: str) -> str:
        """把首尾空格显示为可见符号，方便确认「填空格清空原文」确实生效。"""
        if not s:
            return s
        if not s.strip():
            return "␣" * min(len(s), 4)  # 纯空格：一个空格显示一个 ␣
        return ("␣" if s[:1].isspace() else "") + s.strip() + ("␣" if s[-1:].isspace() else "")

    def set_schemes(self, schemes: list[Scheme]):
        self.setRowCount(len(schemes))
        for r, s in enumerate(schemes):
            preview = "；".join(f"{self._visible(x.old)} → {self._visible(x.new)}"
                               for x in s.rules[:3])
            if len(s.rules) > 3:
                preview += f" …（共 {len(s.rules)} 条）"
            for c, val in enumerate((str(s.index), s.label, s.folder_name, preview)):
                self.setItem(r, c, QTableWidgetItem(val))


STYLE = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 12px; color: #1F2937; }
#titleLabel { font-size: 21px; font-weight: bold; color: #1E3A8A; }
#subLabel { color: #6B7280; font-size: 12px; margin-bottom: 4px; }
#card { background: #FFFFFF; border: 1px solid #DCE3F0; border-radius: 10px; }
#ruleDropBox { background: #F8FAFF; border: 1.5px dashed #93B4F5; border-radius: 8px; }
#dropHint { color: #1E40AF; padding: 8px 12px; }
QPushButton { background: #F3F4F6; border: 1px solid #D1D5DB; border-radius: 6px;
              padding: 6px 12px; min-height: 26px; }
QPushButton:hover { background: #E5E7EB; }
#startButton { background: #2563EB; color: white; border: none; font-weight: bold;
               font-size: 14px; padding: 10px 26px; min-height: 38px; }
#startButton:hover { background: #1D4ED8; }
#startButton:disabled { background: #93C5FD; }
QLineEdit, QListWidget, QTableWidget, QTextEdit { border: 1px solid #D1D5DB;
              border-radius: 6px; background: #FFFFFF; padding: 4px; }
QListWidget::item { padding: 5px 6px; border-bottom: 1px solid #F3F4F6; }
QListWidget::item:selected { background: #DBEAFE; color: #1E3A8A; }
QProgressBar { border: 1px solid #D1D5DB; border-radius: 6px; text-align: center; height: 18px; }
QProgressBar::chunk { background: #3B82F6; border-radius: 5px; }
"""


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
