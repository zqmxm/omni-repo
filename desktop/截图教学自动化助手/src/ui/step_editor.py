"""步骤编辑面板：根据步骤类型显示不同参数，含截图教学入口。"""
from __future__ import annotations

import io
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QComboBox, QTextEdit, QCheckBox, QSpinBox, QDoubleSpinBox, QPushButton,
    QFileDialog, QListWidget, QGroupBox, QMessageBox,
)

from ..core.model import Step, STEP_TYPES, LOCATOR_STEPS
from .teach_dialog import TeachDialog


class StepEditor(QWidget):
    """编辑单个步骤。step_changed 信号在修改后发出。"""
    step_changed = Signal()
    teach_requested = Signal(object)  # 请求对某步骤做截图教学

    def __init__(self, parent=None):
        super().__init__(parent)
        self.step: Step | None = None
        self._build_ui()
        self.setEnabled(False)

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 基本信息
        form = QFormLayout()
        self.cmb_type = QComboBox()
        self.cmb_type.addItems([f"{k} | {v}" for k, v in STEP_TYPES.items()])
        self.cmb_type.currentIndexChanged.connect(self._on_type_changed)
        form.addRow("步骤类型：", self.cmb_type)

        self.txt_name = QLineEdit()
        self.txt_name.textChanged.connect(self._mark_changed)
        form.addRow("名称：", self.txt_name)

        self.chk_enabled = QCheckBox("启用此步骤")
        self.chk_enabled.setChecked(True)
        self.chk_enabled.toggled.connect(self._mark_changed)
        form.addRow("", self.chk_enabled)
        layout.addLayout(form)

        # 参数区（按类型显示/隐藏）
        self.param_group = QGroupBox("步骤参数")
        self.param_layout = QFormLayout(self.param_group)

        self.txt_url = QLineEdit()
        self.txt_url.setPlaceholderText("https://example.com")
        self.txt_url.textChanged.connect(self._mark_changed)
        self.param_layout.addRow("网址：", self.txt_url)

        self.txt_value = QLineEdit()
        self.txt_value.setPlaceholderText("要输入的文字 / 按键（如 Enter）")
        self.txt_value.textChanged.connect(self._mark_changed)
        self.param_layout.addRow("内容：", self.txt_value)

        # 文件列表
        file_widget = QWidget()
        fl = QVBoxLayout(file_widget)
        fl.setContentsMargins(0, 0, 0, 0)
        self.list_files = QListWidget()
        self.list_files.setMaximumHeight(90)
        fl.addWidget(self.list_files)
        file_btns = QHBoxLayout()
        self.btn_add_file = QPushButton("添加文件")
        self.btn_add_file.clicked.connect(self._add_files)
        self.btn_del_file = QPushButton("移除选中")
        self.btn_del_file.clicked.connect(self._del_file)
        file_btns.addWidget(self.btn_add_file)
        file_btns.addWidget(self.btn_del_file)
        fl.addLayout(file_btns)
        self.param_layout.addRow("上传文件：", file_widget)

        # 定位信息
        self.grp_locator = QGroupBox("定位信息（截图教学获取）")
        loc_layout = QVBoxLayout(self.grp_locator)
        self.lbl_locator = QLabel("尚未教学")
        self.lbl_locator.setWordWrap(True)
        self.lbl_locator.setStyleSheet("color:#555; font-size:11px;")
        loc_layout.addWidget(self.lbl_locator)
        self.btn_teach = QPushButton("📷 截图教学：框选此步骤要操作的位置")
        self.btn_teach.clicked.connect(self._on_teach)
        loc_layout.addWidget(self.btn_teach)
        self.param_layout.addRow(self.grp_locator)

        # 延时 / 超时 / 重试
        self.spin_delay = QDoubleSpinBox()
        self.spin_delay.setRange(0, 60)
        self.spin_delay.setSingleStep(0.5)
        self.spin_delay.valueChanged.connect(self._mark_changed)
        self.param_layout.addRow("步骤后延时(秒)：", self.spin_delay)

        self.spin_timeout = QDoubleSpinBox()
        self.spin_timeout.setRange(1, 300)
        self.spin_timeout.setSingleStep(1)
        self.spin_timeout.valueChanged.connect(self._mark_changed)
        self.param_layout.addRow("超时(秒)：", self.spin_timeout)

        self.spin_retry = QSpinBox()
        self.spin_retry.setRange(0, 10)
        self.spin_retry.valueChanged.connect(self._mark_changed)
        self.param_layout.addRow("失败重试次数：", self.spin_retry)

        self.txt_note = QTextEdit()
        self.txt_note.setMaximumHeight(60)
        self.txt_note.textChanged.connect(self._mark_changed)
        self.param_layout.addRow("备注：", self.txt_note)

        layout.addWidget(self.param_group)
        layout.addStretch()

    def set_step(self, step: Step | None):
        self.step = step
        if step is None:
            self.setEnabled(False)
            return
        self.setEnabled(True)
        # 阻止信号
        self._block(True)
        idx = list(STEP_TYPES.keys()).index(step.type) if step.type in STEP_TYPES else 0
        self.cmb_type.setCurrentIndex(idx)
        self.txt_name.setText(step.name)
        self.chk_enabled.setChecked(step.enabled)
        self.txt_url.setText(step.url)
        self.txt_value.setText(step.value)
        self.spin_delay.setValue(step.delay)
        self.spin_timeout.setValue(step.timeout)
        self.spin_retry.setValue(step.retry)
        self.txt_note.setPlainText(step.note)
        self.list_files.clear()
        self.list_files.addItems(step.files)
        self._update_locator_label()
        self._apply_visibility()
        self._block(False)

    def _block(self, value: bool):
        for w in (self.cmb_type, self.txt_name, self.chk_enabled, self.txt_url,
                  self.txt_value, self.spin_delay, self.spin_timeout, self.spin_retry,
                  self.txt_note):
            w.blockSignals(value)

    def _mark_changed(self, *args):
        if self.step is None:
            return
        self.step.name = self.txt_name.text().strip()
        self.step.enabled = self.chk_enabled.isChecked()
        self.step.url = self.txt_url.text().strip()
        self.step.value = self.txt_value.text().strip()
        self.step.delay = self.spin_delay.value()
        self.step.timeout = self.spin_timeout.value()
        self.step.retry = self.spin_retry.value()
        self.step.note = self.txt_note.toPlainText().strip()
        self.step.type = list(STEP_TYPES.keys())[self.cmb_type.currentIndex()]
        self.step.files = [self.list_files.item(i).text() for i in range(self.list_files.count())]
        self._apply_visibility()
        self.step_changed.emit()

    def _on_type_changed(self):
        self._mark_changed()

    def _apply_visibility(self):
        """按步骤类型显示/隐藏参数行。"""
        if self.step is None:
            return
        t = self.step.type
        # 通过 widget 的父级关系控制行显隐
        self._set_row_visible(self.txt_url, t in ("open_browser", "navigate"))
        self._set_row_visible(self.txt_value, t in ("input", "key"))
        self._set_row_visible(self.list_files.parentWidget(), t == "upload")
        self._set_row_visible(self.grp_locator, t in LOCATOR_STEPS)
        self._set_row_visible(self.spin_timeout, t in ("wait", "wait_download", "download_click"))

    def _set_row_visible(self, widget, visible: bool):
        # QFormLayout 中隐藏控件所在行
        widget.setVisible(visible)
        lbl = self.param_layout.labelForField(widget)
        if lbl:
            lbl.setVisible(visible)

    def _update_locator_label(self):
        if self.step is None:
            return
        loc = self.step.locator
        self.lbl_locator.setText("定位：" + loc.describe() if loc.describe() != "未定位" else "尚未教学")

    def _add_files(self):
        if self.step is None:
            return
        files, _ = QFileDialog.getOpenFileNames(self, "选择要上传的文件", "")
        for f in files:
            self.list_files.addItem(f)
        self._mark_changed()

    def _del_file(self):
        row = self.list_files.currentRow()
        if row >= 0:
            self.list_files.takeItem(row)
            self._mark_changed()

    def _on_teach(self):
        if self.step is None:
            QMessageBox.information(self, "提示", "请先在左侧选中一个步骤。")
            return
        self.teach_requested.emit(self.step)

    def set_locator(self, step: Step, locator):
        """由外部（截图教学）设置定位结果。"""
        if self.step is not step:
            return
        self.step.locator = locator
        self._block(True)
        self._update_locator_label()
        self._block(False)
        self.step_changed.emit()
