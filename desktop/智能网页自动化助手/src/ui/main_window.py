from __future__ import annotations

import json
import threading
from pathlib import Path

from PySide6.QtCore import QThread, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QSpinBox, QTabWidget, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from automation.cdp import CDPClient, launch_browser
from automation.recorder import events_to_steps
from automation.runner import FlowRunner
from automation.steps import ACTIONS, Flow, Step
from config import APP_NAME, APP_VERSION, flows_dir, load_config, rules_path, save_config, writable_root
from healing.engine import HealingEngine
from healing.rules import load_rules
from logger import EventLogger
from updater.updater import Updater


class RunWorker(QThread):
    progress = Signal(int, int, int, int, str)
    message = Signal(str)
    finishedRun = Signal(dict)

    def __init__(self, cdp, flow: Flow, logger: EventLogger, healing: HealingEngine,
                 config: dict, parent=None):
        super().__init__(parent)
        self.cdp = cdp
        self.flow = flow
        self.logger = logger
        self.healing = healing
        self.config = config
        self.stop_event = threading.Event()

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:  # noqa: D102
        def progress(loop, loops, index, total, message):
            self.progress.emit(loop, loops, index, total, message)

        runner = FlowRunner(self.cdp, self.logger, self.healing,
                            str(self.config.get("download_dir") or ""))
        stats = runner.run(
            self.flow,
            loop_count=int(self.config.get("loop_count", 1)),
            loop_start=int(self.config.get("loop_start", 0)),
            stop_event=self.stop_event,
            progress=progress,
        )
        self.finishedRun.emit(stats)


class UpdateWorker(QThread):
    finishedUpdate = Signal(dict)

    def __init__(self, updater: Updater, force: bool = False, parent=None):
        super().__init__(parent)
        self.updater = updater
        self.force = force

    def run(self) -> None:  # noqa: D102
        try:
            result = self.updater.maybe_auto_update(force=self.force)
            self.finishedUpdate.emit(result or {"ok": True, "message": "已是最新版本"})
        except Exception as exc:
            self.finishedUpdate.emit({"ok": False, "error": str(exc)})


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = load_config()
        self.logger = EventLogger(self.config)
        self.cdp: CDPClient | None = None
        self.browser_proc = None
        self.flow = Flow(name="未命名流程")
        self.worker: RunWorker | None = None
        self.update_worker: UpdateWorker | None = None
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1180, 820)
        self._build_ui()
        self._load_config_to_ui()
        self.flow_to_table(self.flow)
        self.logger.log("INFO", "app_start", version=APP_VERSION)
        self.startup_worker = None
        if self.config.get("auto_update", True):
            QTimer.singleShot(1200, self.startup_update)

    def _build_ui(self) -> None:
        tabs = QTabWidget()
        self.setCentralWidget(tabs)
        tabs.addTab(self._flow_tab(), "流程编辑")
        tabs.addTab(self._run_tab(), "运行监控")
        tabs.addTab(self._rule_tab(), "自愈规则")
        tabs.addTab(self._setting_tab(), "设置")
        self.tabs = tabs

    def _flow_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)

        top = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("录制时先打开的网址，可留空")
        self.btn_open_browser = QPushButton("打开录制浏览器")
        self.btn_record = QPushButton("开始录制")
        self.btn_stop_record = QPushButton("结束并导入")
        top.addWidget(QLabel("网址"))
        top.addWidget(self.url_edit, 1)
        top.addWidget(self.btn_open_browser)
        top.addWidget(self.btn_record)
        top.addWidget(self.btn_stop_record)
        root.addLayout(top)

        mid = QHBoxLayout()
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["序号", "动作", "名称", "主定位器", "值", "前置延时ms", "重试", "启用"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        mid.addWidget(self.table, 1)
        side = QVBoxLayout()
        for text, fn in (
            ("新增步骤", self.add_step), ("删除步骤", self.remove_step),
            ("上移", self.move_up), ("下移", self.move_down),
            ("新建流程", self.new_flow), ("保存流程", self.save_flow),
            ("加载流程", self.load_flow),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(fn)
            side.addWidget(btn)
        side.addStretch(1)
        mid.addLayout(side)
        root.addLayout(mid, 1)

        loop = QHBoxLayout()
        self.loop_count = QSpinBox()
        self.loop_count.setRange(1, 10000)
        self.loop_start = QSpinBox()
        self.loop_start.setRange(0, 10000)
        self.btn_run = QPushButton("开始运行流程")
        self.btn_run_all = QPushButton("检查并应用更新")
        loop.addWidget(QLabel("循环次数"))
        loop.addWidget(self.loop_count)
        loop.addWidget(QLabel("循环起点序号"))
        loop.addWidget(self.loop_start)
        loop.addWidget(self.btn_run)
        loop.addWidget(self.btn_run_all)
        loop.addStretch(1)
        root.addLayout(loop)

        self.btn_open_browser.clicked.connect(self.open_browser)
        self.btn_record.clicked.connect(self.start_record)
        self.btn_stop_record.clicked.connect(self.stop_record)
        self.btn_run.clicked.connect(self.start_run)
        self.btn_run_all.clicked.connect(self.check_update)
        return page

    def _run_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress_label = QLabel("尚未运行")
        self.run_log = QTextEdit()
        self.run_log.setReadOnly(True)
        root.addWidget(self.progress_label)
        root.addWidget(self.progress)
        root.addWidget(self.run_log, 1)
        return page

    def _rule_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        self.rule_edit = QPlainTextEdit()
        self.rule_edit.setPlaceholderText("错误规则库 JSON")
        btn = QPushButton("保存规则")
        btn.clicked.connect(self.save_rules)
        root.addWidget(self.rule_edit)
        root.addWidget(btn)
        self.rule_edit.setPlainText(Path(rules_path()).read_text(encoding="utf-8"))
        return page

    def _setting_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        box = QGroupBox("浏览器与运行")
        form = QFormLayout(box)
        self.browser_path = QLineEdit()
        self.debug_port = QSpinBox()
        self.debug_port.setRange(1024, 65535)
        self.download_dir = QLineEdit()
        self.headless = QCheckBox("无头模式（录制时建议关闭）")
        self.loop_count_setting = QSpinBox()
        self.loop_count_setting.setRange(1, 10000)
        form.addRow("浏览器路径", self.browser_path)
        form.addRow("调试端口", self.debug_port)
        form.addRow("下载目录", self.download_dir)
        form.addRow("", self.headless)
        form.addRow("默认循环次数", self.loop_count_setting)
        root.addWidget(box)

        box2 = QGroupBox("日志、自愈与更新")
        form2 = QFormLayout(box2)
        self.webhook = QLineEdit()
        self.github_repo = QLineEdit()
        self.github_app = QLineEdit()
        self.custom_patch = QLineEdit()
        self.auto_heal = QCheckBox("启用自动自愈")
        self.unattended = QCheckBox("无人值守自动修复 / 自动应用补丁")
        self.auto_update = QCheckBox("启动时自动检查更新")
        form2.addRow("日志 Webhook", self.webhook)
        form2.addRow("GitHub 仓库", self.github_repo)
        form2.addRow("仓库软件名", self.github_app)
        form2.addRow("自定义补丁地址", self.custom_patch)
        form2.addRow("", self.auto_heal)
        form2.addRow("", self.unattended)
        form2.addRow("", self.auto_update)
        root.addWidget(box2)

        btn_save = QPushButton("保存设置")
        btn_save.clicked.connect(self.save_settings)
        root.addWidget(btn_save)
        root.addStretch(1)
        return page

    def _load_config_to_ui(self) -> None:
        self.browser_path.setText(str(self.config.get("browser_path") or ""))
        self.debug_port.setValue(int(self.config.get("debug_port", 9222)))
        self.download_dir.setText(str(self.config.get("download_dir") or ""))
        self.headless.setChecked(bool(self.config.get("headless", False)))
        self.loop_count.setValue(int(self.config.get("loop_count", 1)))
        self.loop_count_setting.setValue(int(self.config.get("loop_count", 1)))
        self.loop_start.setValue(int(self.config.get("loop_start", 0)))
        self.webhook.setText(str(self.config.get("webhook_url") or ""))
        self.github_repo.setText(str(self.config.get("github_repo") or ""))
        self.github_app.setText(str(self.config.get("github_app_name") or ""))
        self.custom_patch.setText(str(self.config.get("custom_patch_url") or ""))
        self.auto_heal.setChecked(bool(self.config.get("auto_heal", True)))
        self.unattended.setChecked(bool(self.config.get("unattended", True)))
        self.auto_update.setChecked(bool(self.config.get("auto_update", True)))

    def save_settings(self) -> None:
        self.config.update({
            "browser_path": self.browser_path.text().strip(),
            "debug_port": self.debug_port.value(),
            "download_dir": self.download_dir.text().strip(),
            "headless": self.headless.isChecked(),
            "loop_count": self.loop_count_setting.value(),
            "webhook_url": self.webhook.text().strip(),
            "github_repo": self.github_repo.text().strip(),
            "github_app_name": self.github_app.text().strip(),
            "custom_patch_url": self.custom_patch.text().strip(),
            "auto_heal": self.auto_heal.isChecked(),
            "unattended": self.unattended.isChecked(),
            "auto_update": self.auto_update.isChecked(),
        })
        save_config(self.config)
        self.loop_count.setValue(self.loop_count_setting.value())
        self.logger = EventLogger(self.config)
        QMessageBox.information(self, "已保存", "设置已保存。")

    def table_to_flow(self) -> Flow:
        steps = []
        for row in range(self.table.rowCount()):
            def cell(col: int) -> str:
                item = self.table.item(row, col)
                return item.text().strip() if item else ""

            locators = [x.strip() for x in cell(3).split("|") if x.strip()]
            steps.append(Step(
                action=cell(1) or "click",
                name=cell(2),
                locators=locators,
                value=cell(4),
                delay_ms=int(cell(5) or 0),
                retries=int(cell(6) or 0),
                enabled=cell(7) != "否",
            ))
        self.flow.steps = steps
        return self.flow

    def flow_to_table(self, flow: Flow) -> None:
        self.flow = flow
        self.table.setRowCount(len(flow.steps))
        for row, step in enumerate(flow.steps):
            values = [
                str(row + 1), step.action, step.name, " | ".join(step.locators),
                step.value, str(step.delay_ms), str(step.retries),
                "是" if step.enabled else "否",
            ]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
            self.table.item(row, 1).setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)

    def add_step(self) -> None:
        flow = self.table_to_flow()
        flow.steps.append(Step())
        self.flow_to_table(flow)

    def remove_step(self) -> None:
        flow = self.table_to_flow()
        row = self.table.currentRow()
        if row >= 0 and row < len(flow.steps):
            flow.steps.pop(row)
        self.flow_to_table(flow)

    def move_up(self) -> None:
        self._move(-1)

    def move_down(self) -> None:
        self._move(1)

    def _move(self, delta: int) -> None:
        flow = self.table_to_flow()
        row = self.table.currentRow()
        target = row + delta
        if 0 <= row < len(flow.steps) and 0 <= target < len(flow.steps):
            flow.steps[row], flow.steps[target] = flow.steps[target], flow.steps[row]
        self.flow_to_table(flow)

    def new_flow(self) -> None:
        self.flow_to_table(Flow(name="未命名流程"))

    def save_flow(self) -> None:
        flow = self.table_to_flow()
        target, _ = QFileDialog.getSaveFileName(
            self, "保存流程", str(flows_dir() / f"{flow.name or '未命名流程'}.json"), "JSON (*.json)")
        if target:
            flow.save(target)
            QMessageBox.information(self, "已保存", target)

    def load_flow(self) -> None:
        target, _ = QFileDialog.getOpenFileName(self, "加载流程", str(flows_dir()), "JSON (*.json)")
        if target:
            self.flow_to_table(Flow.load(target))

    def _ensure_cdp(self) -> CDPClient:
        if self.cdp:
            return self.cdp
        port = int(self.config.get("debug_port", 9222))
        self.cdp = CDPClient(port).connect(self.url_edit.text().strip())
        return self.cdp

    def open_browser(self) -> None:
        try:
            udd = writable_root() / "browser_profile"
            self.browser_proc = launch_browser(
                str(self.config.get("browser_path") or ""),
                self.url_edit.text().strip(),
                int(self.config.get("debug_port", 9222)),
                udd,
                bool(self.config.get("headless", False)),
            )
            self.cdp = CDPClient(int(self.config.get("debug_port", 9222))).connect(self.url_edit.text().strip())
            QMessageBox.information(self, "已打开", "录制浏览器已启动并连接。")
        except Exception as exc:
            QMessageBox.critical(self, "失败", str(exc))

    def start_record(self) -> None:
        try:
            self._ensure_cdp().start_recording()
            self.statusBar().showMessage("正在录制，请在打开的浏览器里正常操作。")
        except Exception as exc:
            QMessageBox.critical(self, "失败", str(exc))

    def stop_record(self) -> None:
        try:
            events = self._ensure_cdp().stop_recording()
            flow = self.table_to_flow()
            flow.steps.extend(events_to_steps(events))
            self.flow_to_table(flow)
            self.statusBar().showMessage(f"已导入 {len(events)} 个录制事件。")
        except Exception as exc:
            QMessageBox.critical(self, "失败", str(exc))

    def start_run(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        flow = self.table_to_flow()
        if not flow.steps:
            QMessageBox.warning(self, "提示", "流程为空。")
            return
        self.config["loop_count"] = self.loop_count.value()
        self.config["loop_start"] = self.loop_start.value()
        try:
            cdp = self._ensure_cdp()
            rules = load_rules(rules_path())
            healing = HealingEngine(rules, self.logger, bool(self.config.get("unattended", True)))
            self.worker = RunWorker(cdp, flow, self.logger, healing, self.config, self)
            self.worker.progress.connect(self.on_progress)
            self.worker.message.connect(self.append_run_log)
            self.worker.finishedRun.connect(self.on_run_finished)
            self.worker.start()
            self.btn_run.setEnabled(False)
        except Exception as exc:
            QMessageBox.critical(self, "失败", str(exc))

    def stop_run(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.stop()

    def on_progress(self, loop, loops, index, total, message) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(min(index, total))
        self.progress_label.setText(f"第 {loop}/{loops} 轮，第 {index}/{total} 步：{message}")

    def append_run_log(self, message: str) -> None:
        self.run_log.append(message)

    def on_run_finished(self, stats: dict) -> None:
        self.btn_run.setEnabled(True)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.append_run_log(json.dumps(stats, ensure_ascii=False))
        QMessageBox.information(self, "运行完成", str(stats))

    def save_rules(self) -> None:
        try:
            data = json.loads(self.rule_edit.toPlainText())
            target = writable_root() / "rules/errors.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            QMessageBox.information(self, "已保存", str(target))
        except Exception as exc:
            QMessageBox.critical(self, "规则格式错误", str(exc))

    def startup_update(self) -> None:
        if self.update_worker and self.update_worker.isRunning():
            return
        updater = Updater(self.config, self.logger)
        self.startup_worker = UpdateWorker(updater, force=False, parent=self)
        self.startup_worker.finishedUpdate.connect(self.on_startup_update_finished)
        self.startup_worker.start()

    def on_startup_update_finished(self, result: dict) -> None:
        if result.get("ok"):
            self.logger.log("INFO", "startup_update", result=str(result)[:300])
            if result.get("version"):
                QMessageBox.information(self, "自动更新", f"已自动应用补丁：{result.get('version')}")
        else:
            self.logger.log("WARN", "startup_update_failed", error=result.get("error", ""))

    def check_update(self) -> None:
        if self.update_worker and self.update_worker.isRunning():
            return
        updater = Updater(self.config, self.logger)
        self.update_worker = UpdateWorker(updater, force=True, parent=self)
        self.update_worker.finishedUpdate.connect(self.on_update_finished)
        self.update_worker.start()

    def on_update_finished(self, result: dict) -> None:
        QMessageBox.information(self, "更新检查", json.dumps(result, ensure_ascii=False, indent=2))

    def closeEvent(self, event) -> None:  # noqa: D102
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        if self.cdp:
            self.cdp.close()
        self.logger.flush()
        event.accept()
