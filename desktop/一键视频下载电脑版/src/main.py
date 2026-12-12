"""一键视频下载电脑版 —— 粘贴网址，自动抓取并合成完整视频的 Windows 软件。

支持一次粘贴多个网址（每行一个），并行批量下载。
运行：python desktop/一键视频下载电脑版/src/main.py
打包：python desktop/一键视频下载电脑版/build.py
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PySide6.QtCore import QSettings, QThread, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl

import video_core
from batch_util import make_output_path, parse_urls
from http_client import CancelToken, CanceledError

APP_TITLE = "一键视频下载电脑版"
APP_VERSION = "1.0.6"
SETTINGS_ORG = "zqmxm"
SETTINGS_APP = APP_TITLE
MAX_PARALLEL = 3          # 同时下载的最大链接数
PER_LINK_CAP = 10         # 批量时每条链接的智能并发上限（3×10=30 路，避免打爆服务器）


def default_download_dir() -> str:
    """默认保存到「下载」文件夹。"""
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    return str(downloads)


class BatchDownloadWorker(QThread):
    """后台批量下载：多个链接并行，每个链接独立进度/失败，共享一个取消令牌。"""

    # 每条链接的状态/进度/完成/失败，第一个参数是链接序号（从 0 开始）
    status = Signal(int, str)
    progress = Signal(int, int, int, int)   # index, done, total, bytes_written
    done = Signal(int, str, int)            # index, path, bytes_written
    failed = Signal(int, str)               # index, message
    all_done = Signal(int, int)             # 成功数, 失败数

    def __init__(
        self,
        jobs: list[tuple[str, str, str]],  # (url, referer, output)
        token: CancelToken,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.jobs = jobs
        self.token = token
        self.concurrency_cap = PER_LINK_CAP

    class _Listener(video_core.DownloadListener):
        def __init__(self, worker: "BatchDownloadWorker", index: int) -> None:
            self.worker = worker
            self.index = index

        def on_status(self, text: str) -> None:
            self.worker.status.emit(self.index, text)

        def on_progress(self, done: int, total: int, bytes_written: int) -> None:
            self.worker.progress.emit(self.index, done, total, bytes_written)

        def on_done(self, path: str, bytes_written: int) -> None:
            self.worker.done.emit(self.index, path, bytes_written)

    def _run_one(self, index: int, job: tuple[str, str, str]) -> bool:
        url, referer, output = job
        self.status.emit(index, f"开始下载第 {index + 1} 个视频…")
        try:
            video_core.download_video(
                url, output, referer,
                listener=self._Listener(self, index),
                token=self.token,
                concurrency_cap=self.concurrency_cap,
            )
            return True
        except CanceledError:
            self.status.emit(index, "已取消")
            return False
        except Exception as exc:  # noqa: BLE001 - 单条失败不影响其它链接
            self.failed.emit(index, f"下载失败：{exc}")
            return False

    def run(self) -> None:
        ok = fail = 0
        workers = min(MAX_PARALLEL, len(self.jobs))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self._run_one, i, job): i
                for i, job in enumerate(self.jobs)
            }
            for fut in as_completed(futures):
                try:
                    success = fut.result()
                except Exception:  # noqa: BLE001 - 兜底，绝不让批量流程崩掉
                    success = False
                if success:
                    ok += 1
                else:
                    fail += 1
        self.all_done.emit(ok, fail)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.token = CancelToken()
        self.worker: BatchDownloadWorker | None = None
        self.job_total = 0
        self.job_done = 0
        self.job_failed = 0
        self.progress_text: dict[int, str] = {}

        self.setWindowTitle(f"{APP_TITLE}  v{APP_VERSION}")
        self.resize(820, 640)
        self._build_ui()
        self._load_settings()

    # ---------- 界面 ----------
    def _build_ui(self) -> None:
        root = QWidget(self)
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel(APP_TITLE)
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)
        tip = QLabel(
            f"每行粘贴一个网址，可一次添加多个，最多 {MAX_PARALLEL} 个同时下载；"
            "剩下的全部自动完成。"
        )
        tip.setStyleSheet("color: #666;")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        # 网址输入（多行，每行一个）
        url_box = QGroupBox("① 粘贴网址（每行一个）")
        url_layout = QVBoxLayout(url_box)
        self.url_edit = QPlainTextEdit()
        self.url_edit.setPlaceholderText(
            "每行一个网址，例如：\n"
            "https://www.example.com/watch/1.html\n"
            "https://www.example.com/watch/2.html\n"
            "或 https://.../index.m3u8"
        )
        self.url_edit.setMaximumHeight(150)
        url_layout.addWidget(self.url_edit)
        url_hint = QLabel("小提示：直接从网页复制多行链接粘贴进来即可，空行会自动忽略。")
        url_hint.setStyleSheet("color: #888; font-size: 12px;")
        url_layout.addWidget(url_hint)
        layout.addWidget(url_box)

        # 保存位置
        save_box = QGroupBox("② 选择视频保存位置（可选）")
        save_layout = QHBoxLayout(save_box)
        self.folder_edit = QPlainTextEdit()
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setMaximumHeight(32)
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
        self.btn_start = QPushButton("一键下载全部")
        self.btn_start.setStyleSheet(
            "QPushButton{background:#2d7ff9;color:white;font-weight:700;padding:10px;"
            "border-radius:6px;font-size:15px;}"
            "QPushButton:hover{background:#1c6be0;}"
            "QPushButton:disabled{background:#b9c6d6;}"
        )
        self.btn_start.clicked.connect(self.start_download)
        self.btn_cancel = QPushButton("取消全部")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_download)
        self.chk_open = QCheckBox("全部完成后打开所在文件夹")
        btn_layout.addWidget(self.btn_start, 1)
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.chk_open)
        layout.addLayout(btn_layout)

        # 进度（按已完成的链接数）
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status_label = QLabel("就绪 —— 每行粘贴一个网址，点「一键下载全部」")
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
        self.folder_edit.setPlainText(folder or default_download_dir())
        self.chk_open.setChecked(self.settings.value("open_after", False, type=bool))

    def _save_settings(self) -> None:
        self.settings.setValue("save_folder", self._folder_text())
        self.settings.setValue("open_after", self.chk_open.isChecked())

    def _folder_text(self) -> str:
        return self.folder_edit.toPlainText().strip()

    def pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择视频保存文件夹", self._folder_text())
        if folder:
            self.folder_edit.setPlainText(folder)
            self._save_settings()
            self._append_log(f"保存位置已改为：{folder}")

    def reset_folder(self) -> None:
        self.folder_edit.setPlainText(default_download_dir())
        self._save_settings()
        self._append_log(f"已恢复默认保存位置：{default_download_dir()}")

    # ---------- 下载控制 ----------
    def start_download(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, APP_TITLE, "正在下载中，请稍候。")
            return
        text = self.url_edit.toPlainText()
        urls, invalid = parse_urls(text)
        if invalid:
            self._append_log(f"⚠ 已忽略 {len(invalid)} 行无效网址（需以 http:// 或 https:// 开头）：")
            for line in invalid[:5]:
                self._append_log(f"    {line}")
        if not urls:
            QMessageBox.warning(self, APP_TITLE, "请先粘贴至少一个有效的网址。")
            return
        if len(urls) > MAX_PARALLEL:
            self._append_log(
                f"⚠ 共 {len(urls)} 个链接，将分 {(len(urls) + MAX_PARALLEL - 1) // MAX_PARALLEL} 批下载"
                f"（每批最多 {MAX_PARALLEL} 个）。"
            )

        self._save_settings()
        folder = self._folder_text() or default_download_dir()
        jobs: list[tuple[str, str, str]] = []
        for i, url in enumerate(urls):
            output = make_output_path(folder, i, len(urls))
            jobs.append((url, url, output))
            self._append_log(f"  [{i + 1}] {url}  →  {Path(output).name}")

        self.token = CancelToken()
        self.worker = BatchDownloadWorker(jobs, self.token, self)
        self.worker.status.connect(self.on_status)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.all_done.connect(self.on_all_done)

        self.job_total = len(jobs)
        self.job_done = 0
        self.job_failed = 0
        self.progress_text.clear()
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.progress.setValue(0)
        self.status_label.setText(f"准备下载 {self.job_total} 个视频…")
        self._append_log(f"开始批量下载，共 {self.job_total} 个链接，同时最多 {MAX_PARALLEL} 个。")
        self.worker.start()

    def cancel_download(self) -> None:
        self.token.cancel()
        self.status_label.setText("正在取消全部…")
        self._append_log("已发送取消请求，正在停止所有下载…")

    def on_status(self, index: int, text: str) -> None:
        self._append_log(f"[{index + 1}] {text}")
        self.status_label.setText(f"第 {index + 1}/{self.job_total} 个：{text}")

    def on_progress(self, index: int, done: int, total: int, bytes_written: int) -> None:
        percent = int(done * 100 / total) if total else 0
        size_mb = bytes_written / 1024 / 1024
        self.progress_text[index] = f"第 {index + 1} 个：{percent}%（{done}/{total} 段，{size_mb:.1f} MB）"
        # 总进度条 = 已完成链接数占比；当前链接的细进度显示在状态栏
        finished = self.job_done / self.job_total * 100 if self.job_total else 0
        self.progress.setValue(int(finished))
        self.status_label.setText("  |  ".join(self.progress_text.values()))

    def on_done(self, index: int, path: str, bytes_written: int) -> None:
        self.job_done += 1
        size_mb = bytes_written / 1024 / 1024
        self._append_log(f"✅ [{index + 1}] 下载完成：{path}（{size_mb:.1f} MB）")
        self.progress_text.pop(index, None)
        self._append_log(f"   已完成 {self.job_done}/{self.job_total} 个视频")

    def on_failed(self, index: int, message: str) -> None:
        self.job_failed += 1
        self._append_log(f"❌ [{index + 1}] {message}")
        self.progress_text.pop(index, None)

    def on_all_done(self, ok: int, fail: int) -> None:
        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.progress.setValue(100)
        summary = f"全部结束：成功 {ok} 个，失败 {fail} 个"
        self.status_label.setText(summary)
        self._append_log(f"✅ {summary}")
        self._append_log(f"   文件保存位置：{self._folder_text() or default_download_dir()}")
        QMessageBox.information(
            self, APP_TITLE,
            f"{summary}\n\n文件已保存到：\n{self._folder_text() or default_download_dir()}"
            f"\n\n（软件版本 v{APP_VERSION}）",
        )
        if ok and self.chk_open.isChecked():
            self._open_folder(self._folder_text() or default_download_dir())

    def _open_folder(self, folder: str) -> None:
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
