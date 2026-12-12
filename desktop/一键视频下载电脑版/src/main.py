"""一键视频下载电脑版 —— 粘贴网址，自动抓取并合成完整视频的 Windows 软件。

运行：python desktop/一键视频下载电脑版/src/main.py
打包：python desktop/一键视频下载电脑版/build.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QThread, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl

import video_core
from http_client import CancelToken, CanceledError

APP_TITLE = "一键视频下载电脑版"
APP_VERSION = "1.0.3"
SETTINGS_ORG = "zqmxm"
SETTINGS_APP = APP_TITLE


def default_download_dir() -> str:
    """默认保存到「下载」文件夹。"""
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    return str(downloads)


def make_output_path(folder: str) -> str:
    """用时间戳生成不重名的中文文件名。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return str(Path(folder) / f"一键视频下载_{stamp}.ts")


class DownloadWorker(QThread):
    """在后台线程执行下载，通过信号把进度安全地传回界面。"""

    status = Signal(str)
    progress = Signal(int, int, int)
    done = Signal(str, int)
    failed = Signal(str)

    def __init__(self, url: str, referer: str, output: str, token: CancelToken, parent=None) -> None:
        super().__init__(parent)
        self.url = url
        self.referer = referer
        self.output = output
        self.token = token

    class _Listener(video_core.DownloadListener):
        def __init__(self, worker: "DownloadWorker") -> None:
            self.worker = worker

        def on_status(self, text: str) -> None:
            self.worker.status.emit(text)

        def on_progress(self, done: int, total: int, bytes_written: int) -> None:
            self.worker.progress.emit(done, total, bytes_written)

        def on_done(self, path: str, bytes_written: int) -> None:
            self.worker.done.emit(path, bytes_written)

    def run(self) -> None:
        try:
            video_core.download_video(
                self.url, self.output, self.referer,
                listener=self._Listener(self), token=self.token,
            )
        except CanceledError:
            self.failed.emit("已取消下载")
        except Exception as exc:  # 把任何异常都显示给用户，不让界面卡死
            self.failed.emit(f"下载失败：{exc}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.token = CancelToken()
        self.worker: DownloadWorker | None = None
        self.last_output: str | None = None

        self.setWindowTitle(f"{APP_TITLE}  v{APP_VERSION}")
        self.resize(780, 560)
        self._build_ui()
        self._load_settings()

    # ---------- 界面 ----------
    def _build_ui(self) -> None:
        root = QWidget(self)
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel(APP_TITLE)
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)
        tip = QLabel("粘贴视频网页地址或 .m3u8 地址，点一下「一键下载」，剩下的全部自动完成。")
        tip.setStyleSheet("color: #666;")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        # 网址输入
        url_box = QGroupBox("① 粘贴网址")
        url_layout = QVBoxLayout(url_box)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("在这里粘贴网址，例如 https://.../index.m3u8 或视频网页地址")
        self.url_edit.returnPressed.connect(self.start_download)
        url_layout.addWidget(self.url_edit)
        layout.addWidget(url_box)

        # 保存位置
        save_box = QGroupBox("② 选择视频保存位置（可选）")
        save_layout = QHBoxLayout(save_box)
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("默认保存到「下载」文件夹")
        self.folder_edit.setReadOnly(True)
        self.btn_pick_folder = QPushButton("选择文件夹…")
        self.btn_pick_folder.clicked.connect(self.pick_folder)
        self.btn_default = QPushButton("恢复默认")
        self.btn_default.clicked.connect(self.reset_folder)
        save_layout.addWidget(self.folder_edit, 1)
        save_layout.addWidget(self.btn_pick_folder)
        save_layout.addWidget(self.btn_default)
        layout.addWidget(save_box)

        # 操作按钮
        btn_layout = QHBoxLayout()
        self.btn_start = QPushButton("一键下载")
        self.btn_start.setStyleSheet(
            "QPushButton{background:#2d7ff9;color:white;font-weight:700;padding:10px;"
            "border-radius:6px;font-size:15px;}"
            "QPushButton:hover{background:#1c6be0;}"
            "QPushButton:disabled{background:#b9c6d6;}"
        )
        self.btn_start.clicked.connect(self.start_download)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_download)
        self.chk_open = QCheckBox("下载完成后打开所在文件夹")
        btn_layout.addWidget(self.btn_start, 1)
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.chk_open)
        layout.addLayout(btn_layout)

        # 进度
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status_label = QLabel("就绪 —— 粘贴网址后点「一键下载」")
        self.status_label.setStyleSheet("color: #444;")
        layout.addWidget(self.status_label)

        # 日志
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("运行日志会显示在这里")
        layout.addWidget(self.log, 1)

        self._append_log(f"默认保存位置：{default_download_dir()}")

    # ---------- 设置 ----------
    def _load_settings(self) -> None:
        folder = self.settings.value("save_folder", "", type=str)
        self.folder_edit.setText(folder or default_download_dir())
        self.chk_open.setChecked(self.settings.value("open_after", False, type=bool))

    def _save_settings(self) -> None:
        self.settings.setValue("save_folder", self.folder_edit.text().strip())
        self.settings.setValue("open_after", self.chk_open.isChecked())

    def pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择视频保存文件夹", self.folder_edit.text())
        if folder:
            self.folder_edit.setText(folder)
            self._save_settings()
            self._append_log(f"保存位置已改为：{folder}")

    def reset_folder(self) -> None:
        self.folder_edit.setText(default_download_dir())
        self._save_settings()
        self._append_log(f"已恢复默认保存位置：{default_download_dir()}")

    # ---------- 下载控制 ----------
    def start_download(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, APP_TITLE, "正在下载中，请稍候。")
            return
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, APP_TITLE, "请先粘贴一个网址。")
            return
        if not (url.lower().startswith("http://") or url.lower().startswith("https://")):
            QMessageBox.warning(self, APP_TITLE, "网址需要以 http:// 或 https:// 开头。")
            return

        self._save_settings()
        folder = self.folder_edit.text().strip() or default_download_dir()
        output = make_output_path(folder)
        self.last_output = output

        self.token = CancelToken()
        self.worker = DownloadWorker(url, url, output, self.token, self)
        self.worker.status.connect(self.on_status)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)

        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.progress.setValue(0)
        self._append_log(f"开始下载：{url}")
        self._append_log(f"输出文件：{output}")
        self.worker.start()

    def cancel_download(self) -> None:
        self.token.cancel()
        self.status_label.setText("正在取消…")
        self._append_log("已发送取消请求")

    def on_status(self, text: str) -> None:
        self.status_label.setText(text)
        self._append_log(text)

    def on_progress(self, done: int, total: int, bytes_written: int) -> None:
        percent = int(done * 100 / total) if total else 0
        self.progress.setValue(percent)
        size_mb = bytes_written / 1024 / 1024
        self.status_label.setText(f"下载中：{done}/{total} 段（{size_mb:.1f} MB）")

    def on_done(self, path: str, bytes_written: int) -> None:
        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.progress.setValue(100)
        size_mb = bytes_written / 1024 / 1024
        self.status_label.setText(f"完成！共 {size_mb:.1f} MB")
        self._append_log(f"✅ 下载完成：{path}（{size_mb:.1f} MB）")
        QMessageBox.information(self, APP_TITLE, f"下载完成！\n\n文件已保存到：\n{path}")
        if self.chk_open.isChecked():
            self._open_folder(path)

    def on_failed(self, message: str) -> None:
        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.status_label.setText(message)
        self._append_log(f"❌ {message}")
        if message != "已取消下载":
            QMessageBox.warning(self, APP_TITLE, f"{message}\n\n（软件版本 v{APP_VERSION}）")

    def _open_folder(self, file_path: str) -> None:
        folder = str(Path(file_path).parent)
        try:
            if os.name == "nt":
                os.startfile(folder)  # noqa: S606 - Windows 资源管理器
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        except Exception as exc:
            self._append_log(f"打开文件夹失败：{exc}")

    def _append_log(self, text: str) -> None:
        self.log.append(text)

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            self.token.cancel()
            self.worker.wait(3000)
        self._save_settings()
        super().closeEvent(event)


def main() -> int:
    app = QApplication([])
    app.setApplicationName(APP_TITLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
