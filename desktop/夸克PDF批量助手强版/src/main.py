from __future__ import annotations

import sys
from pathlib import Path

try:
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
        QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
        QProgressBar, QPushButton, QSpinBox, QTextEdit, QVBoxLayout, QWidget,
    )
except ImportError as exc:  # pragma: no cover
    raise SystemExit("缺少 PySide6，请先执行 python -m pip install -r requirements.txt") from exc

from core import APP_NAME, APP_VERSION, FUNCTIONS, SUPPORTED_EXTS
from worker import ProcessWorker


class FileListWidget(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.ExtendedSelection)

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.exists():
                self.addItem(str(path))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} · 16 种批量处理")
        self.resize(1020, 760)
        self.settings = QSettings("omni-repo", APP_NAME)
        self.worker: ProcessWorker | None = None
        self._build_ui()
        self._load_settings()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        title = QLabel(f"{APP_NAME} · 16 种批量处理")
        title.setStyleSheet("font-size:20px;font-weight:600;padding:8px 0;")
        root.addWidget(title)

        # 文件区
        file_box = QGroupBox("1. 选择文件或文件夹（支持拖拽）")
        file_layout = QVBoxLayout(file_box)
        self.file_list = FileListWidget()
        file_layout.addWidget(self.file_list)
        buttons = QHBoxLayout()
        self.btn_add_files = QPushButton("添加文件")
        self.btn_add_dir = QPushButton("添加文件夹")
        self.btn_clear = QPushButton("清空列表")
        for btn in (self.btn_add_files, self.btn_add_dir, self.btn_clear):
            buttons.addWidget(btn)
        buttons.addStretch(1)
        file_layout.addLayout(buttons)
        root.addWidget(file_box, 3)

        # 功能与选项
        option_box = QGroupBox("2. 选择功能与参数")
        option_layout = QFormLayout(option_box)
        self.func_combo = QComboBox()
        for item in FUNCTIONS:
            self.func_combo.addItem(item.name, item.key)
        option_layout.addRow("处理功能", self.func_combo)
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        option_layout.addRow("说明", self.hint_label)

        out_layout = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("留空则输出到桌面/夸克PDF处理结果")
        self.btn_output = QPushButton("浏览...")
        out_layout.addWidget(self.output_edit, 1)
        out_layout.addWidget(self.btn_output)
        option_layout.addRow("输出目录", out_layout)

        self.crypt_combo = QComboBox()
        self.crypt_combo.addItem("加密", "encrypt")
        self.crypt_combo.addItem("解密", "decrypt")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.watermark_edit = QLineEdit()
        self.watermark_edit.setPlaceholderText("例如：内部资料；留空则尝试浅灰水印修复")
        self.page_range_edit = QLineEdit()
        self.page_range_edit.setPlaceholderText("例如 1-3,5,8-；留空为全部页面")
        self.rect_edit = QLineEdit()
        self.rect_edit.setPlaceholderText("例如 40,80,550,300（PDF 坐标）")
        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(72, 300)
        self.dpi_spin.setValue(150)
        self.image_format_combo = QComboBox()
        self.image_format_combo.addItems(["png", "jpg"])
        self.ocr_check = QCheckBox("扫描件启用 OCR（需安装中文语言包）")

        option_layout.addRow("加密/解密", self.crypt_combo)
        option_layout.addRow("密码", self.password_edit)
        option_layout.addRow("水印文字", self.watermark_edit)
        option_layout.addRow("页码范围", self.page_range_edit)
        option_layout.addRow("消除区域", self.rect_edit)
        option_layout.addRow("图片精度 DPI", self.dpi_spin)
        option_layout.addRow("导出图片格式", self.image_format_combo)
        option_layout.addRow("", self.ocr_check)
        root.addWidget(option_box, 4)

        # 执行区
        run_box = QGroupBox("3. 开始处理")
        run_layout = QVBoxLayout(run_box)
        action_layout = QHBoxLayout()
        self.btn_start = QPushButton("开始批量处理")
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setEnabled(False)
        action_layout.addWidget(self.btn_start)
        action_layout.addWidget(self.btn_stop)
        action_layout.addStretch(1)
        run_layout.addLayout(action_layout)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        run_layout.addWidget(self.progress)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        run_layout.addWidget(self.log)
        root.addWidget(run_box, 4)

        self.btn_add_files.clicked.connect(self.add_files)
        self.btn_add_dir.clicked.connect(self.add_dir)
        self.btn_clear.clicked.connect(self.file_list.clear)
        self.btn_output.clicked.connect(self.choose_output)
        self.btn_start.clicked.connect(self.start)
        self.btn_stop.clicked.connect(self.stop)
        self.func_combo.currentIndexChanged.connect(self.on_function_changed)
        self.on_function_changed()

    def _load_settings(self) -> None:
        out = self.settings.value("output_dir", "", type=str)
        self.output_edit.setText(out)
        key = self.settings.value("function_key", "", type=str)
        index = self.func_combo.findData(key)
        if index >= 0:
            self.func_combo.setCurrentIndex(index)
        self.dpi_spin.setValue(int(self.settings.value("dpi", 150, type=int)))

    def _save_settings(self) -> None:
        self.settings.setValue("output_dir", self.output_edit.text().strip())
        self.settings.setValue("function_key", self.func_combo.currentData())
        self.settings.setValue("dpi", self.dpi_spin.value())

    def on_function_changed(self) -> None:
        key = self.func_combo.currentData()
        item = next((x for x in FUNCTIONS if x.key == key), None)
        self.hint_label.setText(item.hint if item else "")
        self.crypt_combo.setEnabled(key == "encrypt_decrypt")
        self.password_edit.setEnabled(key == "encrypt_decrypt")
        self.watermark_edit.setEnabled(key == "remove_watermark")
        self.page_range_edit.setEnabled(key in {"split_pdf", "smart_erase"})
        self.rect_edit.setEnabled(key == "smart_erase")
        self.image_format_combo.setEnabled(key == "pdf_to_images")
        self.ocr_check.setEnabled(key in {"pdf_to_word", "extract_text"})

    def add_files(self) -> None:
        pattern = "支持文件 (" + " ".join("*" + ext for ext in sorted(SUPPORTED_EXTS)) + ")"
        paths, _ = QFileDialog.getOpenFileNames(self, "选择文件", "", pattern)
        for path in paths:
            self.file_list.addItem(path)

    def add_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if path:
            self.file_list.addItem(path)

    def choose_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_edit.text())
        if path:
            self.output_edit.setText(path)

    def _output_dir(self) -> Path:
        raw = self.output_edit.text().strip()
        if raw:
            return Path(raw).expanduser()
        return Path.home() / "Desktop" / "夸克PDF处理结果"

    def options(self) -> dict:
        return {
            "dpi": self.dpi_spin.value(),
            "ocr": self.ocr_check.isChecked(),
            "password": self.password_edit.text(),
            "mode": self.crypt_combo.currentData(),
            "watermark": self.watermark_edit.text().strip(),
            "page_range": self.page_range_edit.text().strip(),
            "rect": self.rect_edit.text().strip(),
            "image_format": self.image_format_combo.currentText(),
            "recursive": True,
        }

    def start(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        paths = [self.file_list.item(i).text() for i in range(self.file_list.count())]
        if not paths:
            QMessageBox.warning(self, "提示", "请先添加文件或文件夹。")
            return
        out = self._output_dir()
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "错误", f"无法创建输出目录：{exc}")
            return
        self._save_settings()
        self.log.clear()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.worker = ProcessWorker(paths, self.func_combo.currentData(), str(out), self.options(), self)
        self.worker.progress.connect(self.on_progress)
        self.worker.log.connect(self.on_log)
        self.worker.itemDone.connect(self.on_item_done)
        self.worker.allDone.connect(self.on_all_done)
        self.worker.start()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.on_log(f"输出目录：{out}")

    def stop(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.on_log("已请求停止，当前文件处理完后退出。")

    def on_progress(self, current: int, total: int, message: str) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(min(current, total))
        self.statusBar().showMessage(message)

    def on_log(self, message: str) -> None:
        self.log.append(message)

    def on_item_done(self, name: str, success: bool, message: str) -> None:
        flag = "成功" if success else "失败"
        self.on_log(f"[{flag}] {name} → {message}")

    def on_all_done(self, ok: int, fail: int) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.statusBar().showMessage("")
        QMessageBox.information(self, "处理完成", f"成功 {ok} 项，失败 {fail} 项。")

    def closeEvent(self, event) -> None:  # noqa: D102
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
