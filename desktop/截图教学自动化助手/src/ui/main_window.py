"""主窗口：步骤列表 + 步骤编辑 + 运行控制 + 日志 + 教学。"""
from __future__ import annotations

import io
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QObject
from PySide6.QtGui import QPixmap, QIcon, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QListWidget,
    QListWidgetItem, QPushButton, QLabel, QLineEdit, QFileDialog, QMessageBox,
    QInputDialog, QCheckBox, QSpinBox, QGroupBox, QTextEdit, QComboBox, QMenuBar, QToolBar,
)

from ..core.config import APP_NAME, APP_VERSION, load_config, save_config, writable_root
from ..core.model import Flow, Step, default_flow, STEP_TYPES
from ..core.logger import EventLogger
from ..core.runner import FlowRunner
from ..automation import cdp as cdp_mod
from ..healing.engine import HealingEngine
from .step_editor import StepEditor
from .teach_dialog import TeachDialog


class RunWorker(QObject):
    """在后台线程执行流程，通过信号更新 UI。"""
    finished = Signal(dict)
    progress = Signal(int, int, object, str, str)
    log = Signal(str)

    def __init__(self, flow: Flow, cdp, logger: EventLogger, healing,
                 download_dir: str, loop_count: int, stop_flag):
        super().__init__()
        self.flow = flow
        self.cdp = cdp
        self.logger = logger
        self.healing = healing
        self.download_dir = download_dir
        self.loop_count = loop_count
        self.stop_flag = stop_flag

    def run(self):
        def prog(i, total, step, status, message=""):
            self.progress.emit(i, total, step, status, message)

        runner = FlowRunner(
            self.cdp, logger=self.logger, healing=self.healing,
            download_dir=self.download_dir, progress=prog, stop_flag=self.stop_flag,
        )
        try:
            stats = runner.run(self.flow, loop_count=self.loop_count)
        except Exception as e:
            self.logger.log("ERROR", "run_crashed", error=str(e))
            stats = {"loops": 0, "steps": 0, "success": 0, "failed": 1,
                     "healed": 0, "failure_details": [{"step": "执行器", "error": str(e)}]}
        self.finished.emit(stats)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1180, 820)
        self.cfg = load_config()
        self.logger = EventLogger(webhook=self.cfg.get("webhook_url", ""))
        self.flow = default_flow()
        self.flow_path: Path | None = None
        self.cdp = None
        self.browser_proc = None
        self._stop_flag = False
        self._thread = None
        self._worker = None

        self._build_ui()
        self._refresh_step_list()
        self._load_settings()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        # 菜单栏
        menubar = self.menuBar()
        fmenu = menubar.addMenu("流程")
        fmenu.addAction("新建", self.new_flow)
        fmenu.addAction("打开...", self.open_flow)
        fmenu.addAction("保存", self.save_flow)
        fmenu.addAction("另存为...", self.save_flow_as)
        hmenu = menubar.addMenu("帮助")
        hmenu.addAction("使用说明", self.show_help)
        hmenu.addAction("关于", self.show_about)

        # 工具栏
        toolbar = QToolBar()
        self.addToolBar(toolbar)
        toolbar.addAction("启动浏览器", self.launch_browser)
        toolbar.addAction("截取当前页面", self.capture_page)
        toolbar.addSeparator()
        toolbar.addAction("开始运行", self.start_run)
        toolbar.addAction("停止", self.stop_run)
        toolbar.addSeparator()
        toolbar.addAction("导出日志", self.export_logs)
        toolbar.addAction("检查更新", self.check_update)

        # 中央部件
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # 顶部信息
        top = QHBoxLayout()
        top.addWidget(QLabel("流程名称："))
        self.txt_flow_name = QLineEdit(self.flow.name)
        self.txt_flow_name.textChanged.connect(self._on_flow_name_changed)
        top.addWidget(self.txt_flow_name)
        top.addWidget(QLabel("循环次数："))
        self.spin_loop = QSpinBox()
        self.spin_loop.setRange(1, 999)
        self.spin_loop.setValue(int(self.cfg.get("loop_count", 1)))
        top.addWidget(self.spin_loop)
        top.addWidget(QLabel("下载目录："))
        self.txt_download = QLineEdit(self.cfg.get("download_dir", ""))
        top.addWidget(self.txt_download)
        btn_dl = QPushButton("选择...")
        btn_dl.clicked.connect(self.choose_download_dir)
        top.addWidget(btn_dl)
        root.addLayout(top)

        # 主体：左步骤列表 + 右编辑器
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("步骤列表（按顺序执行，可上下移动）："))
        self.list_steps = QListWidget()
        self.list_steps.currentRowChanged.connect(self.on_step_selected)
        ll.addWidget(self.list_steps)
        step_btns = QHBoxLayout()
        for text, slot in [
            ("+ 添加", self.add_step), ("删除", self.del_step),
            ("↑ 上移", self.move_up), ("↓ 下移", self.move_down),
        ]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            step_btns.addWidget(b)
        ll.addLayout(step_btns)
        split.addWidget(left)

        self.editor = StepEditor()
        self.editor.step_changed.connect(self._on_step_changed)
        self.editor.teach_requested.connect(self.teach_step)
        split.addWidget(self.editor)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)
        root.addWidget(split, stretch=3)

        # 底部日志
        log_group = QGroupBox("运行日志")
        log_layout = QVBoxLayout(log_group)
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumHeight(180)
        log_layout.addWidget(self.txt_log)
        root.addWidget(log_group, stretch=1)

        # 状态栏
        self.status = self.statusBar()
        self.status.showMessage("就绪 — 请先启动浏览器，再添加步骤并截图教学")

    # ---------- 流程操作 ----------
    def _on_flow_name_changed(self, text):
        self.flow.name = text

    def _refresh_step_list(self):
        self.list_steps.blockSignals(True)
        self.list_steps.clear()
        for i, step in enumerate(self.flow.steps, start=1):
            item = QListWidgetItem(f"{i}. {step.display_name()}" + ("" if step.enabled else "（已禁用）"))
            if not step.enabled:
                item.setForeground(Qt.gray)
            self.list_steps.addItem(item)
        self.list_steps.blockSignals(False)
        if self.flow.steps:
            self.list_steps.setCurrentRow(0)

    def on_step_selected(self, row):
        if 0 <= row < len(self.flow.steps):
            self.editor.set_step(self.flow.steps[row])
        else:
            self.editor.set_step(None)

    def _on_step_changed(self):
        row = self.list_steps.currentRow()
        self._refresh_step_list()
        if 0 <= row < len(self.flow.steps):
            self.list_steps.setCurrentRow(row)

    def add_step(self):
        types = list(STEP_TYPES.keys())
        items = [f"{k} | {v}" for k, v in STEP_TYPES.items()]
        choice, ok = QInputDialog.getItem(self, "添加步骤", "选择步骤类型：", items, 0, False)
        if not ok:
            return
        t = types[items.index(choice)]
        step = Step(type=t, name=STEP_TYPES[t])
        if t == "navigate":
            step.url = "https://www.example.com"
        self.flow.add_step(step)
        self._refresh_step_list()
        self.list_steps.setCurrentRow(len(self.flow.steps) - 1)
        self._log(f"已添加步骤：{step.display_name()}")

    def del_step(self):
        row = self.list_steps.currentRow()
        if row < 0:
            return
        step = self.flow.steps[row]
        if QMessageBox.question(self, "确认", f"删除步骤「{step.display_name()}」？") == QMessageBox.Yes:
            self.flow.remove_step(step.id)
            self._refresh_step_list()

    def move_up(self):
        row = self.list_steps.currentRow()
        if row > 0 and self.flow.move_step(self.flow.steps[row].id, -1):
            self._refresh_step_list()
            self.list_steps.setCurrentRow(row - 1)

    def move_down(self):
        row = self.list_steps.currentRow()
        if row >= 0 and self.flow.move_step(self.flow.steps[row].id, 1):
            self._refresh_step_list()
            self.list_steps.setCurrentRow(row + 1)

    def new_flow(self):
        self.flow = default_flow()
        self.flow_path = None
        self.txt_flow_name.setText(self.flow.name)
        self._refresh_step_list()
        self._log("已新建流程")

    def open_flow(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开流程", str(writable_root()), "JSON 流程 (*.json)")
        if not path:
            return
        try:
            self.flow = Flow.load(path)
            self.flow_path = Path(path)
            self.txt_flow_name.setText(self.flow.name)
            self.txt_download.setText(self.flow.download_dir)
            self._refresh_step_list()
            self._log(f"已打开流程：{path}")
        except Exception as e:
            QMessageBox.warning(self, "打开失败", str(e))

    def save_flow(self):
        if self.flow_path is None:
            self.save_flow_as()
            return
        self.flow.download_dir = self.txt_download.text().strip()
        self.flow.save(self.flow_path)
        self._log(f"已保存：{self.flow_path}")

    def save_flow_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "另存为", str(writable_root() / "我的流程.json"), "JSON 流程 (*.json)")
        if not path:
            return
        self.flow_path = Path(path)
        self.save_flow()

    def choose_download_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择下载目录", self.txt_download.text() or str(Path.home() / "Downloads"))
        if d:
            self.txt_download.setText(d)

    # ---------- 浏览器与教学 ----------
    def launch_browser(self):
        try:
            port = int(self.cfg.get("port", 9333))
            # 若已连接，先关闭
            if self.cdp:
                try:
                    self.cdp.close()
                except Exception:
                    pass
                self.cdp = None
            browser = self.cfg.get("browser_path", "")
            proc = cdp_mod.launch_browser(
                browser, "", port,
                writable_root() / "browser_profile", headless=False,
            )
            self.browser_proc = proc
            self.cdp = cdp_mod.CDPClient(port=port).connect()
            self.cdp.set_download_behavior(self.txt_download.text() or str(Path.home() / "Downloads"))
            self._log(f"浏览器已启动（端口 {port}）")
            self.status.showMessage("浏览器已就绪 — 可以在浏览器里打开网页，然后截取页面进行教学")
            QMessageBox.information(self, "浏览器已启动", "独立浏览器窗口已打开。\n请先在浏览器里打开你要操作的网页，然后点「截取当前页面」开始教学。")
        except Exception as e:
            QMessageBox.warning(self, "启动失败", str(e))
            self._log(f"浏览器启动失败：{e}")

    def capture_page(self):
        if self.cdp is None:
            QMessageBox.information(self, "提示", "请先点「启动浏览器」。")
            return
        try:
            data = self.cdp.screenshot_bytes()
            # 保存一份作为教学截图记录
            shots = writable_root() / "teach_shots"
            shots.mkdir(parents=True, exist_ok=True)
            shot_path = shots / f"页面_{time.strftime('%Y%m%d_%H%M%S')}.png"
            shot_path.write_bytes(data)
            row = self.list_steps.currentRow()
            if row < 0 or row >= len(self.flow.steps):
                QMessageBox.information(self, "提示", "请先在左侧选中一个要教学的步骤。")
                return
            step = self.flow.steps[row]
            step.screenshot_path = str(shot_path)
            dlg = TeachDialog(data, cdp=self.cdp, parent=self)
            if dlg.exec() == TeachDialog.Accepted:
                loc = dlg.get_locator()
                self.editor.set_locator(step, loc)
                self._log(f"步骤 {row+1} 教学完成：{loc.describe()}")
                self.status.showMessage(f"步骤 {row+1} 已记住定位：{loc.describe()}")
        except Exception as e:
            QMessageBox.warning(self, "截图失败", str(e))
            self._log(f"截图/教学失败：{e}")

    def teach_step(self, step: Step):
        """由步骤编辑器的「截图教学」按钮触发。"""
        if self.cdp is None:
            QMessageBox.information(self, "提示", "请先点「启动浏览器」，打开网页后再教学。")
            return
        # 确保当前页就是教学页
        try:
            data = self.cdp.screenshot_bytes()
        except Exception as e:
            QMessageBox.warning(self, "截图失败", str(e))
            return
        dlg = TeachDialog(data, cdp=self.cdp, parent=self)
        if dlg.exec() == TeachDialog.Accepted:
            loc = dlg.get_locator()
            self.editor.set_locator(step, loc)
            self._log(f"步骤教学完成：{loc.describe()}")

    # ---------- 运行 ----------
    def start_run(self):
        if self.cdp is None:
            QMessageBox.information(self, "提示", "请先点「启动浏览器」。")
            return
        if not self.flow.steps:
            QMessageBox.information(self, "提示", "流程里还没有步骤。")
            return
        self.flow.download_dir = self.txt_download.text().strip()
        self._stop_flag = False
        self.txt_log.clear()
        healing = HealingEngine(enabled=bool(self.cfg.get("auto_heal", True)))
        healing.reset()
        self._thread = QThread(self)
        self._worker = RunWorker(
            self.flow, self.cdp, self.logger, healing,
            self.flow.download_dir, self.spin_loop.value(),
            lambda: self._stop_flag,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.on_progress)
        self._worker.finished.connect(self.on_run_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()
        self.status.showMessage("正在运行流程...")
        self._log("=== 开始运行 ===")

    def stop_run(self):
        self._stop_flag = True
        self.status.showMessage("已请求停止（当前步骤完成后生效）")
        self._log("用户请求停止")

    def on_progress(self, i, total, step, status, message):
        labels = {
            "running": "执行中", "success": "成功", "failed": "失败",
            "skipped": "跳过", "healed": "已自愈",
        }
        self._log(f"[{i}/{total}] {step.display_name()} — {labels.get(status, status)}" + (f"：{message}" if message else ""))

    def on_run_finished(self, stats):
        self.status.showMessage(
            f"运行结束：成功 {stats['success']} / 失败 {stats['failed']} / 自愈 {stats['healed']}"
        )
        self._log(f"=== 运行结束：成功 {stats['success']}，失败 {stats['failed']}，自愈 {stats['healed']}，循环 {stats['loops']} 次 ===")
        if stats.get("failure_details"):
            self.show_failure_dialog(stats["failure_details"])

    def show_failure_dialog(self, details):
        lines = ["以下步骤执行失败，点「导出日志」把诊断包发给我修改：", ""]
        for d in details:
            lines.append(f"第 {d.get('step_index','?')} 步：{d.get('step','')}")
            lines.append(f"  动作：{d.get('action','')}")
            lines.append(f"  原因：{d.get('error','')}")
            lines.append("")
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("执行失败")
        msg.setText("\n".join(lines))
        export = msg.addButton("立即导出日志", QMessageBox.ActionRole)
        msg.addButton("知道了", QMessageBox.RejectRole)
        msg.exec()
        if msg.clickedButton() == export:
            self.export_logs()

    # ---------- 日志 / 更新 / 设置 ----------
    def _log(self, text):
        self.txt_log.append(text)

    def export_logs(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出诊断包", str(writable_root() / "诊断包.zip"), "ZIP 文件 (*.zip)")
        if not path:
            return
        import json
        try:
            self.logger.export_zip(path, flow=self.flow.to_dict(), rules={"auto_heal": self.cfg.get("auto_heal", True)})
            QMessageBox.information(self, "已导出", f"诊断包已保存到：\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    def check_update(self):
        try:
            from ..updater.updater import Updater, version_tuple
            from ..core.config import APP_VERSION
            upd = Updater({**self.cfg, "github_repo": "zqmxm/omni-repo", "github_app_name": "截图教学自动化助手"}, self.logger)
            info = upd.check()
            if info is None:
                QMessageBox.information(self, "检查更新", f"当前已是最新版本 v{APP_VERSION}")
            else:
                if QMessageBox.question(self, "发现新版本", f"发现 v{info.version}，是否下载更新？\n\n{info.notes[:200]}") == QMessageBox.Yes:
                    result = upd.apply(info)
                    QMessageBox.information(self, "更新完成", f"已更新到 v{result['version']}，请重启软件。")
        except Exception as e:
            QMessageBox.warning(self, "检查失败", str(e))

    def _load_settings(self):
        self.cfg = load_config()

    def show_help(self):
        QMessageBox.information(self, "使用说明", (
            "【快速上手】\n"
            "1. 点「启动浏览器」，软件会打开一个独立的 Chrome/Edge 窗口。\n"
            "2. 在浏览器里打开你要操作的网站。\n"
            "3. 在左侧添加步骤（打开浏览器 → 输入网址 → 点击 → 输入 → 上传 → 下载…）。\n"
            "4. 选中一个步骤，点「截图教学」，在弹出来的截图上框选要操作的位置，软件会自动识别文字和定位。\n"
            "5. 上传步骤：点「添加文件」选择要上传的文件。\n"
            "6. 点「开始运行」，软件会按步骤自动执行。\n\n"
            "【提示】\n"
            "· 教学时请先在浏览器里打开对应页面再截图。\n"
            "· 执行时优先按文字定位，找不到再用坐标，最稳。\n"
            "· 失败会弹窗显示第几步及原因，点「导出日志」发给我修改。"
        ))

    def show_about(self):
        QMessageBox.about(self, "关于", f"{APP_NAME} v{APP_VERSION}\n\n截图教学、按步骤执行的网页自动化工具。")

    def closeEvent(self, event):
        try:
            if self.browser_proc:
                self.browser_proc.terminate()
        except Exception:
            pass
        save_config(self.cfg)
        event.accept()
