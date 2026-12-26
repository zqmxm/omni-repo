"""一键视频下载电脑版 —— 粘贴网址，自动抓取并合成完整视频的 Windows 软件。

支持一次粘贴多个网址（每行一个），并行批量下载。
运行：python desktop/一键视频下载电脑版/src/main.py
打包：python desktop/一键视频下载电脑版/build.py
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QSettings, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QSizePolicy,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl

import video_core
from batch_util import (
    dedupe_urls,
    extract_url_from_line,
    group_ts_urls,
    is_ts_segment,
    make_output_path,
    parse_urls,
    pick_best_ts_group,
    sort_ts_group,
    ts_quality,
)
from format_util import FORMATS, FORMAT_ORDER, normalize_format
from http_client import CancelToken, CanceledError
from urlkit import is_m3u8

APP_TITLE = "一键视频下载电脑版"
APP_VERSION = "1.0.21"
SETTINGS_ORG = "zqmxm"
SETTINGS_APP = APP_TITLE
MAX_PARALLEL = 3          # 同时下载的最大链接数
# 极速模式：单链接放开到满速（AUTO_MAX=64），多链接才按上限分摊避免打爆服务器。
# v1.0.7 无论几个链接都锁 10 路，单个链接也被拖慢，这是「下载慢」的主因。
PER_LINK_CAP = 24         # 多链接并行初期每条链接的并发上限（3×24=72 路）
SINGLE_LINK_CAP = 128     # 只有 1 个链接（或同批其它链接都下完）时跑满极速并发

# v1.0.16 界面现代化：卡片式分组、圆角、统一字体。全局 QSS，子控件不再用老式灰边框。
APP_STYLE = """
QWidget { font-family: "Microsoft YaHei", "微软雅黑", sans-serif; font-size: 13px; color: #1f2430; }
QMainWindow, QDialog { background: #f5f7fa; }
QLabel { background: transparent; }
QGroupBox {
    background: #ffffff; border: 1px solid #e6eaf0; border-radius: 10px;
    margin-top: 14px; padding: 16px 14px 12px 14px;
}
QGroupBox::title { subcontrol-origin: margin; left: 14px; top: 2px; padding: 0 6px;
                   color: #2d7ff9; font-weight: 700; }
QPlainTextEdit, QLineEdit, QTextEdit, QComboBox {
    background: #ffffff; border: 1px solid #d7dee8; border-radius: 6px; padding: 6px 8px;
    selection-background-color: #cfe0ff;
}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus { border-color: #2d7ff9; }
QPushButton {
    background: #ffffff; border: 1px solid #d7dee8; border-radius: 6px; padding: 7px 14px;
}
QPushButton:hover { background: #eef4ff; border-color: #9dc0ff; }
QPushButton:disabled { background: #f0f2f5; color: #a8b0bd; border-color: #e2e6ec; }
QCheckBox { spacing: 8px; }
QProgressBar {
    background: #eef1f6; border: 0px; border-radius: 7px; height: 16px; text-align: center;
    color: #33405a; font-size: 11px;
}
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                      stop:0 #2d7ff9, stop:1 #4a9bff); border-radius: 7px; }
QTableWidget {
    background: #ffffff; alternate-background-color: #f7f9fc; border: 1px solid #e6eaf0;
    border-radius: 8px; gridline-color: #edf0f5;
}
QHeaderView::section { background: #f0f3f8; border: 0; border-right: 1px solid #e6eaf0;
                       border-bottom: 1px solid #e6eaf0; padding: 7px 6px; font-weight: 700; }
QScrollBar:vertical { background: #f0f2f5; width: 10px; margin: 0; border-radius: 5px; }
QScrollBar::handle:vertical { background: #c8d0dc; border-radius: 5px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


class _LineNumberArea(QWidget):
    """网址输入框左侧的序号栏。"""

    def __init__(self, editor: "UrlPlainTextEdit"):
        super().__init__(editor)
        self._editor = editor

    def paintEvent(self, event) -> None:
        self._editor.paint_line_numbers()


class UrlPlainTextEdit(QPlainTextEdit):
    """网址输入框：左侧显示序号，粘贴一条后自动换到下一行，连续粘贴多条不用按回车。"""

    MIN_VISIBLE_LINES = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self._line_no = _LineNumberArea(self)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.blockCountChanged.connect(self._update_line_number_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._line_no.update)
        self._update_line_number_width()

    def _three_line_height(self) -> int:
        # 3 行正文 + 上下内边距，保证初始正好显示 3 条网址
        return self.fontMetrics().height() * self.MIN_VISIBLE_LINES + 24

    def sizeHint(self) -> QSize:
        size = super().sizeHint()
        line_height = self.fontMetrics().height()
        content_h = line_height * max(self.MIN_VISIBLE_LINES, self.blockCount()) + 24
        size.setHeight(content_h)
        return size

    def minimumSizeHint(self) -> QSize:
        size = super().minimumSizeHint()
        size.setHeight(self._three_line_height())
        return size

    def _line_number_width(self) -> int:
        digits = len(str(max(self.MIN_VISIBLE_LINES, self.blockCount())))
        width = 12 + self.fontMetrics().horizontalAdvance("9") * digits + 10
        self.setViewportMargins(width, 0, 0, 0)
        return width

    def _update_line_number_width(self, _new_count: int = 0) -> None:
        width = self._line_number_width()
        cr = self.contentsRect()
        self._line_no.setGeometry(QRect(cr.left(), cr.top(), width, cr.height()))
        self._line_no.update()
        self.updateGeometry()

    def _update_line_number_area(self, _rect: QRect, _dy: int) -> None:
        self._line_no.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_no.setGeometry(
            QRect(cr.left(), cr.top(), self._line_number_width(), cr.height())
        )

    def paint_line_numbers(self) -> None:
        painter = QPainter(self._line_no)
        painter.fillRect(self._line_no.rect(), QColor("#f5f7fa"))
        painter.setPen(QColor("#aeb8c7"))
        painter.setFont(self.font())
        line_height = self.fontMetrics().height()

        def draw_number(num: int, top: float, height: float) -> None:
            if top + height < 0 or top > self._line_no.height():
                return
            painter.drawText(
                QRect(0, int(top), self._line_no.width() - 8, int(height)),
                Qt.AlignRight | Qt.AlignVCenter,
                f"{num}.",
            )

        # 从首个可见块开始，滚动时序号与网址保持同步
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        while block.isValid() and 0 <= number < self.blockCount():
            if top > self._line_no.height():
                break
            draw_number(number + 1, top, bottom - top)
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            number += 1
        # 不足 3 行时补画占位序号，让序号栏铺满 3 行高度
        while number < self.MIN_VISIBLE_LINES and top <= self._line_no.height():
            draw_number(number + 1, top, line_height)
            top += line_height
            number += 1
        painter.end()

    def insertFromMimeData(self, source) -> None:
        pasted = source.text() if source.hasText() else ""
        super().insertFromMimeData(source)
        if not pasted.strip():
            return
        cursor = self.textCursor()
        # 只在末尾粘贴时自动补一行；中间选择性粘贴不改动用户已有排版。
        if cursor.position() != len(self.toPlainText()):
            return
        if not self.toPlainText().endswith("\n"):
            cursor.insertText("\n")
            self.setTextCursor(cursor)


def _fmt_speed(bytes_per_sec: float) -> str:
    """把每秒字节数格式化成人读的速度文本。"""
    if bytes_per_sec >= 1024 * 1024:
        return f"{bytes_per_sec / 1024 / 1024:.1f} MB/s"
    if bytes_per_sec >= 1024:
        return f"{bytes_per_sec / 1024:.0f} KB/s"
    return f"{max(0, bytes_per_sec):.0f} B/s"


def _fmt_eta(seconds: float) -> str:
    """格式化剩余时间：秒 / 分:秒 / 时:分:秒。"""
    if seconds <= 0:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}秒"
    if seconds < 3600:
        return f"{seconds // 60}:{seconds % 60:02d}"
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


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
    speed = Signal(int, float, float)       # index, bytes_per_sec, eta_seconds
    done = Signal(int, str, int)            # index, path, bytes_written
    failed = Signal(int, str)               # index, message
    all_done = Signal(int, int)             # 成功数, 失败数
    retry_ready = Signal(int)               # index：重试按钮应在这一行显示

    def __init__(
        self,
        jobs: list[tuple[str, str, str]],  # (url, referer, output)
        token: CancelToken,
        output_format: str = "ts",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.jobs = jobs
        self.token = token
        self.output_format = normalize_format(output_format)
        # 单个链接跑满极速；多链接并行时按上限分摊，避免总请求数过高被限流。
        # 关键：这个上限是「动态」的——只要有链接下完，剩下的立刻放开到单链接满速，
        # 不再被初始的多链接上限拖住（v1.0.10 及以前是启动时一次性锁死）。
        self._active_links = len(jobs)
        self._link_lock = threading.Lock()
        self.concurrency_cap = SINGLE_LINK_CAP if len(jobs) <= 1 else PER_LINK_CAP

    def _cap(self) -> int:
        """按当前仍在下载的链接数动态返回并发上限。"""
        with self._link_lock:
            active = self._active_links
        return SINGLE_LINK_CAP if active <= 1 else PER_LINK_CAP

    def _link_finished(self) -> None:
        """一条链接结束（成功/失败/取消），活跃数减一，其余链接即可提速。"""
        with self._link_lock:
            self._active_links = max(0, self._active_links - 1)

    class _Listener(video_core.DownloadListener):
        def __init__(self, worker: "BatchDownloadWorker", index: int) -> None:
            self.worker = worker
            self.index = index
            self._last_bytes = 0
            self._last_time = time.monotonic()
            self._smooth_speed = 0.0

        def on_status(self, text: str) -> None:
            self.worker.status.emit(self.index, text)

        def on_progress(self, done: int, total: int, bytes_written: int) -> None:
            self.worker.progress.emit(self.index, done, total, bytes_written)
            # 实时速度：用一段时间窗口内的字节增量算，并做指数平滑，避免跳变。
            now = time.monotonic()
            dt = now - self._last_time
            if dt >= 0.35:  # 每 0.35 秒更新一次速度读数
                delta = max(0, bytes_written - self._last_bytes)
                instant = delta / dt
                self._smooth_speed = (
                    instant if self._smooth_speed <= 0
                    else self._smooth_speed * 0.6 + instant * 0.4
                )
                remaining = max(0, total - done)
                avg_per_seg = bytes_written / done if done else 0
                eta = remaining * avg_per_seg / self._smooth_speed if self._smooth_speed > 0 else 0
                self.worker.speed.emit(self.index, self._smooth_speed, eta)
                self._last_bytes = bytes_written
                self._last_time = now

        def on_done(self, path: str, bytes_written: int) -> None:
            self.worker.done.emit(self.index, path, bytes_written)

    def _run_one(self, index: int, job: tuple) -> bool:
        url, referer, output = job[0], job[1], job[2]
        ts_list = job[3] if len(job) > 3 else None
        if ts_list:
            self.status.emit(index, f"识别为 {len(ts_list)} 个 TS 分段，正在按序下载合并…")
        elif is_m3u8(url):
            self.status.emit(index, "识别为 M3U8 直链，正在解析播放列表…")
        elif url.lower().split("?", 1)[0].endswith("_play"):
            self.status.emit(index, "识别为播放接口，正在解析视频地址…")
        else:
            self.status.emit(index, f"开始下载第 {index + 1} 个视频…")
        try:
            if ts_list:
                video_core.download_ts_list(
                    ts_list, output, referer,
                    listener=self._Listener(self, index),
                    token=self.token,
                    concurrency_cap=self.concurrency_cap,
                    output_format=self.output_format,
                    cap_provider=self._cap,
                )
            else:
                video_core.download_video(
                    url, output, referer,
                    listener=self._Listener(self, index),
                    token=self.token,
                    concurrency_cap=self.concurrency_cap,
                    output_format=self.output_format,
                    cap_provider=self._cap,
                )
            return True
        except CanceledError:
            self.status.emit(index, "已取消")
            return False
        except Exception as exc:  # noqa: BLE001 - 单条失败不影响其它链接
            self.failed.emit(index, f"下载失败：{exc}")
            return False
        finally:
            # 本链接结束，立刻让其它仍在下载的链接放开到满速
            self._link_finished()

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
        self.job_bars: dict[int, QProgressBar] = {}
        self.job_seg: dict[int, tuple[int, int]] = {}   # index -> (done, total) 分段进度
        self._retry_buttons: dict[int, QPushButton] = {}  # index -> 失败行的重试按钮
        self._jobs: list[tuple] = []       # 当前任务清单，供单独重试

        self.setWindowTitle(f"{APP_TITLE}  v{APP_VERSION}")
        self.setStyleSheet(APP_STYLE)
        self.resize(880, 700)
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
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #1f2430; padding: 2px 0;")
        layout.addWidget(title)
        tip = QLabel(
            f"每行粘贴一个网址，可一次添加多个，最多 {MAX_PARALLEL} 个同时下载；"
            "支持网页、M3U8 直链、MP4 直链，断点续传。"
        )
        tip.setStyleSheet("color: #7a8496;")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        # 网址输入（多行，每行一个）
        url_box = QGroupBox("① 粘贴网址 / M3U8 地址（每行一个）")
        url_layout = QVBoxLayout(url_box)
        self.url_edit = UrlPlainTextEdit()
        self.url_edit.setPlaceholderText(
            "粘贴一条后会自动换到下一行，直接继续粘贴即可：\n"
            "https://www.example.com/watch/1.html\n"
            "或 https://.../index.m3u8（也可粘贴一堆 .ts 分段）"
        )
        self.url_edit.setMaximumHeight(160)
        url_layout.addWidget(self.url_edit)
        m3u8_row = QHBoxLayout()
        self.btn_add_m3u8 = QPushButton("＋ 添加 M3U8 链接")
        self.btn_add_m3u8.clicked.connect(self.add_m3u8_link)
        self.btn_add_share = QPushButton("＋ 添加分享链接")
        self.btn_add_share.clicked.connect(self.add_share_link)
        self.btn_add_ts = QPushButton("＋ 添加 TS 分段")
        self.btn_add_ts.clicked.connect(self.add_ts_list)
        m3u8_row.addWidget(self.btn_add_m3u8)
        m3u8_row.addWidget(self.btn_add_share)
        m3u8_row.addWidget(self.btn_add_ts)
        m3u8_row.addStretch(1)
        url_layout.addLayout(m3u8_row)
        url_hint = QLabel(
            "小提示：粘贴第一条后会自动跳到下一行，直接粘贴第二条即可；分享口令整段粘进来会自动提取；"
            "抓包复制的一堆 .ts 分段会自动按序号合并成一个视频。"
        )
        url_hint.setStyleSheet("color: #888; font-size: 12px;")
        url_layout.addWidget(url_hint)
        layout.addWidget(url_box)

        # 保存位置 + 格式
        save_box = QGroupBox("② 视频保存位置与格式（可选）")
        save_layout = QVBoxLayout(save_box)
        folder_row = QHBoxLayout()
        folder_label = QLabel("保存到：")
        folder_label.setStyleSheet("color: #5b6678;")
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        self.folder_edit.setMinimumHeight(32)
        self.folder_edit.setToolTip("视频保存目录（点右侧按钮选择）")
        self.btn_pick_folder = QPushButton("选择文件夹…")
        self.btn_pick_folder.clicked.connect(self.pick_folder)
        self.btn_default = QPushButton("恢复默认")
        self.btn_default.clicked.connect(self.reset_folder)
        self.btn_open_folder = QPushButton("打开目录")
        self.btn_open_folder.clicked.connect(self.open_current_folder)
        folder_row.addWidget(folder_label)
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(self.btn_pick_folder)
        folder_row.addWidget(self.btn_default)
        folder_row.addWidget(self.btn_open_folder)
        save_layout.addLayout(folder_row)

        fmt_layout = QHBoxLayout()
        fmt_layout.addWidget(QLabel("保存格式："))
        self.fmt_combo = QComboBox()
        for key in FORMAT_ORDER:
            self.fmt_combo.addItem(FORMATS[key]["label"], key)
        fmt_layout.addWidget(self.fmt_combo, 1)
        save_layout.addLayout(fmt_layout)
        self.fmt_hint = QLabel(
            "MP4/MKV/MOV/FLV 为无损封装（画质不变、速度很快，几秒完成）；"
            "TS 为原始分段、无需转换。"
        )
        self.fmt_hint.setStyleSheet("color: #888; font-size: 12px;")
        self.fmt_hint.setWordWrap(True)
        save_layout.addWidget(self.fmt_hint)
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

        # 卡片式容器：把总进度、状态、每条链接表格放在一起
        prog_card = QFrame()
        prog_card.setStyleSheet(
            "QFrame{background:#ffffff;border:1px solid #e6eaf0;border-radius:10px;}"
        )
        pc_layout = QVBoxLayout(prog_card)
        pc_layout.setContentsMargins(14, 12, 14, 12)
        pc_layout.setSpacing(8)
        layout.addWidget(prog_card)

        # 总进度（按所有链接的分段进度加权平均，平滑推进）
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        pc_layout.addWidget(self.progress)
        self.status_label = QLabel("就绪 —— 每行粘贴一个网址，点「一键下载全部」")
        self.status_label.setStyleSheet("color: #5b6678;")
        self.status_label.setWordWrap(True)
        pc_layout.addWidget(self.status_label)

        # 每条链接独立进度：# / 网址 / 状态 / 进度 / 速度 / 剩余 / 大小
        self.job_table = QTableWidget(0, 7)
        self.job_table.setHorizontalHeaderLabels(
            ["#", "网址", "状态", "进度", "速度", "剩余", "大小"]
        )
        header = self.job_table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)  # 网址列占满剩余宽度
        self.job_table.setColumnWidth(0, 34)
        self.job_table.setColumnWidth(2, 150)
        self.job_table.setColumnWidth(3, 96)
        self.job_table.setColumnWidth(4, 92)
        self.job_table.setColumnWidth(5, 62)
        self.job_table.setColumnWidth(6, 82)
        self.job_table.setMaximumHeight(200)
        self.job_table.setAlternatingRowColors(True)
        self.job_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.job_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.job_table.verticalHeader().setVisible(False)
        pc_layout.addWidget(self.job_table)

        # 日志
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("运行日志会显示在这里")
        layout.addWidget(self.log, 1)

        self._append_log(f"默认保存位置：{default_download_dir()}")

    # ---------- M3U8 直链 ----------
    def append_m3u8_url(self, url: str) -> bool:
        """把一条 M3U8 地址加入网址框；返回是否添加成功。"""
        cleaned = " ".join(str(url).split()).strip().strip('"\'“”‘’')
        if not cleaned.lower().startswith(("http://", "https://")):
            QMessageBox.warning(self, APP_TITLE, "请输入以 http:// 或 https:// 开头的 M3U8 地址。")
            return False
        if not is_m3u8(cleaned):
            QMessageBox.warning(self, APP_TITLE, "这个地址不像 M3U8：应该包含 .m3u8。")
            return False

        current = self.url_edit.toPlainText().strip()
        existing = [line.strip() for line in current.splitlines() if line.strip()]
        if cleaned in existing:
            self._append_log(f"M3U8 地址已在列表中：{cleaned}")
            return True
        self.url_edit.setPlainText(current + ("\n" if current else "") + cleaned)
        self._append_log(f"已添加 M3U8 直链：{cleaned}")
        self.status_label.setText("已添加 M3U8 直链，点「一键下载全部」开始下载")
        return True

    def add_m3u8_link(self) -> None:
        """按钮入口：弹窗粘贴 M3U8 地址，加入批量列表。"""
        text, ok = QInputDialog.getText(
            self,
            "添加 M3U8 链接",
            "粘贴以 http:// 或 https:// 开头的 .m3u8 地址：",
        )
        if ok and text:
            self.append_m3u8_url(text)

    def append_any_url(self, text: str) -> bool:
        """从一整段分享口令里提取链接并加入列表（抖音/快手/微博等通用）。"""
        url = extract_url_from_line(text)
        if not url:
            QMessageBox.warning(self, APP_TITLE, "没有在分享文本里找到 http:// 或 https:// 链接。")
            return False
        current = self.url_edit.toPlainText().strip()
        existing = [line.strip() for line in current.splitlines() if line.strip()]
        if url in existing:
            self._append_log(f"分享链接已在列表中：{url}")
            return True
        self.url_edit.setPlainText(current + ("\n" if current else "") + url)
        self._append_log(f"已添加分享链接：{url}")
        self.status_label.setText("已添加分享链接，点「一键下载全部」开始抓取视频")
        return True

    def add_share_link(self) -> None:
        """按钮入口：粘贴带口令的分享文本，自动提取其中链接。"""
        text, ok = QInputDialog.getText(
            self,
            "添加分享链接",
            "粘贴分享文本或链接（会自动提取 http(s) 地址）：",
        )
        if ok and text:
            self.append_any_url(text)

    def append_ts_list(self, text: str) -> bool:
        """把一批 TS 分段链接加入网址框（每行一条，自动去重）。"""
        ts_urls, _ = parse_urls(text)
        ts_urls = [u for u in ts_urls if is_ts_segment(u)]
        if not ts_urls:
            QMessageBox.warning(self, APP_TITLE, "没有找到 .ts 分段链接（每行一条 http(s) 地址）。")
            return False
        current = self.url_edit.toPlainText().strip()
        existing = {line.strip() for line in current.splitlines() if line.strip()}
        added = [u for u in ts_urls if u not in existing]
        if not added:
            self._append_log("这些 TS 分段都已在列表中。")
            return True
        merged = current + ("\n" if current else "") + "\n".join(added)
        self.url_edit.setPlainText(merged)
        self._append_log(f"已添加 {len(added)} 个 TS 分段，下载时会自动按序号合并成一个视频。")
        self.status_label.setText("已添加 TS 分段，点「一键下载全部」开始下载")
        return True

    def add_ts_list(self) -> None:
        """按钮入口：从抓包工具复制一整批 .ts 分段链接（多行）。"""
        text, ok = QInputDialog.getMultiLineText(
            self,
            "添加 TS 分段",
            "粘贴从抓包工具复制的分段链接（每行一条 .ts 地址）：",
        )
        if ok and text:
            self.append_ts_list(text)

    # ---------- 设置 ----------
    def _load_settings(self) -> None:
        folder = self.settings.value("save_folder", "", type=str)
        self.folder_edit.setText(folder or default_download_dir())
        self.chk_open.setChecked(self.settings.value("open_after", False, type=bool))
        saved_fmt = normalize_format(self.settings.value("output_format", "mp4", type=str))
        idx = self.fmt_combo.findData(saved_fmt)
        self.fmt_combo.setCurrentIndex(idx if idx >= 0 else 0)
        # 恢复窗口大小和位置（v1.0.16）
        geometry = self.settings.value("window_geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def _save_settings(self) -> None:
        self.settings.setValue("save_folder", self._folder_text())
        self.settings.setValue("open_after", self.chk_open.isChecked())
        self.settings.setValue("output_format", self._fmt_key())
        self.settings.setValue("window_geometry", self.saveGeometry())

    def _fmt_key(self) -> str:
        return normalize_format(self.fmt_combo.currentData())

    def _folder_text(self) -> str:
        return self.folder_edit.text().strip()

    def pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择视频保存文件夹", self._folder_text())
        if folder:
            self.folder_edit.setText(folder)
            self._save_settings()
            self._append_log(f"保存位置已改为：{folder}")

    def reset_folder(self) -> None:
        self.folder_edit.setText(default_download_dir())
        self._save_settings()
        self._append_log(f"已恢复默认保存位置：{default_download_dir()}")

    def open_current_folder(self) -> None:
        """随时打开当前保存目录（不依赖下载完成）。"""
        folder = self._folder_text() or default_download_dir()
        Path(folder).mkdir(parents=True, exist_ok=True)
        self._open_folder(folder)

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
        urls, duplicates = dedupe_urls(urls)
        if duplicates:
            self._append_log(f"⚠ 已自动去掉 {duplicates} 个重复网址，避免重复下载。")
        m3u8_count = sum(1 for u in urls if is_m3u8(u))
        if m3u8_count:
            self._append_log(
                f"已识别 {m3u8_count} 条 M3U8 直链：跳过网页抓取，直接解析播放列表。"
            )
        if not urls:
            QMessageBox.warning(self, APP_TITLE, "请先粘贴至少一个有效的网址。")
            return
        if len(urls) > MAX_PARALLEL:
            self._append_log(
                f"⚠ 共 {len(urls)} 个链接，将分 {(len(urls) + MAX_PARALLEL - 1) // MAX_PARALLEL} 批下载"
                f"（每批最多 {MAX_PARALLEL} 个）。"
            )

        # 把成组的 TS 分段合并成一个「任务」：抓包工具里全选复制会得到
        # 一堆 xxx_720p_001.ts ...，它们属于同一个视频，应合并成一个文件而非
        # 各自下载。非 TS 的普通链接仍按原样一条一个任务。
        ts_urls = [u for u in urls if is_ts_segment(u)]
        normal_urls = [u for u in urls if not is_ts_segment(u)]
        ts_groups = group_ts_urls(ts_urls)
        if ts_groups:
            best = sort_ts_group(pick_best_ts_group(ts_groups))
            quality = ts_quality(best[0]) if best else 0
            self._append_log(
                f"已识别 {len(ts_groups)} 组 TS 分段，自动选用 "
                f"{len(best)} 段、{quality}p 画质的一组，合并为一个视频。"
                if quality else
                f"已识别 {len(ts_groups)} 组 TS 分段，自动选用段数最多的一组（{len(best)} 段）合并为一个视频。"
            )
            # 同一组里被舍弃的其它清晰度给出提示
            dropped = sum(len(g) for g in ts_groups) - len(best)
            if dropped > 0:
                self._append_log(f"  （已忽略其它清晰度的 {dropped} 个分段，避免混拼损坏视频）")

        # 任务清单：普通链接 + 一个 TS 分段组任务。每项为 (display_url, referer, output, ts_list)
        tasks: list[tuple[str, str, str, list[str] | None]] = [
            (u, u, "", None) for u in normal_urls
        ]
        if ts_groups:
            best = sort_ts_group(pick_best_ts_group(ts_groups))
            tasks.append((best[0], best[0], "", best))

        self._save_settings()
        folder = self._folder_text() or default_download_dir()
        fmt = self._fmt_key()
        jobs: list[tuple] = []
        self.job_table.setRowCount(0)
        self.job_bars.clear()
        self.job_seg.clear()
        self._retry_buttons.clear()
        for i, (url, referer, _, ts_list) in enumerate(tasks):
            output = make_output_path(folder, i, len(tasks), fmt=fmt)
            jobs.append((url, referer, output, ts_list))
            self._table_setup_row(i, url)
            label = f"  [{i + 1}] {len(ts_list)} 个 TS 分段" if ts_list else f"  [{i + 1}] {url}"
            self._append_log(f"{label}  →  {Path(output).name}")

        self._append_log(f"输出格式：{fmt.upper()}" + ("（下载后无损封装）" if fmt != "ts" else "（原始分段）"))
        self.token = CancelToken()
        self.worker = BatchDownloadWorker(jobs, self.token, output_format=fmt, parent=self)
        self.worker.status.connect(self.on_status)
        self.worker.progress.connect(self.on_progress)
        self.worker.speed.connect(self.on_speed)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.all_done.connect(self.on_all_done)
        self.worker.retry_ready.connect(self.on_retry_ready)

        self._jobs = jobs  # 保存任务清单，供失败行「重试」使用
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
        self._table_set(index, 2, text if len(text) <= 36 else text[:33] + "...")

    def _refresh_overall_progress(self) -> None:
        """总进度 = 各链接分段进度之和 / 各链接分段总数之和，平滑推进。"""
        if not self.job_seg:
            return
        done_sum = sum(d for d, _ in self.job_seg.values())
        total_sum = sum(t for _, t in self.job_seg.values())
        percent = int(done_sum * 100 / total_sum) if total_sum else 0
        self.progress.setValue(min(100, percent))

    def on_progress(self, index: int, done: int, total: int, bytes_written: int) -> None:
        percent = int(done * 100 / total) if total else 0
        size_mb = bytes_written / 1024 / 1024
        self.progress_text[index] = f"第 {index + 1} 个：{percent}%（{done}/{total} 段）"
        self.job_seg[index] = (done, total)
        self._refresh_overall_progress()
        self.status_label.setText("  |  ".join(self.progress_text.values()))
        bar = self.job_bars.get(index)
        if bar:
            bar.setValue(percent)
        self._table_set(index, 6, f"{size_mb:.1f} MB")

    def on_speed(self, index: int, bytes_per_sec: float, eta_seconds: float) -> None:
        """更新某条链接的实时速度与剩余时间。"""
        self._table_set(index, 4, _fmt_speed(bytes_per_sec))
        self._table_set(index, 5, _fmt_eta(eta_seconds))
        label = self._table_set(index, 2, "下载中")
        if label is not None:
            label.setForeground(self._status_color("#1f7a3d"))
        if index in self.progress_text:
            self.status_label.setText("  |  ".join(self.progress_text.values()))

    def on_done(self, index: int, path: str, bytes_written: int) -> None:
        self.job_done += 1
        size_mb = bytes_written / 1024 / 1024
        self._append_log(f"✅ [{index + 1}] 下载完成：{path}（{size_mb:.1f} MB）")
        self.progress_text.pop(index, None)
        total = self.job_seg.get(index, (0, 1))[1]
        self.job_seg[index] = (total, total)
        label = self._table_set(index, 2, "完成")
        if label is not None:
            label.setForeground(self._status_color("#1f7a3d"))
        self._table_set(index, 4, "—")
        self._table_set(index, 5, "—")
        bar = self.job_bars.get(index)
        if bar:
            bar.setValue(100)
        self._table_set(index, 6, f"{size_mb:.1f} MB")
        self._refresh_overall_progress()
        self._append_log(f"   已完成 {self.job_done}/{self.job_total} 个视频")

    def on_failed(self, index: int, message: str) -> None:
        self.job_failed += 1
        self._append_log(f"❌ [{index + 1}] {message}")
        self.progress_text.pop(index, None)
        label = self._table_set(index, 2, "失败")
        if label is not None:
            label.setForeground(self._status_color("#c0392b"))
        self._table_set(index, 4, "—")
        self._table_set(index, 5, "—")
        # 失败行显示「重试」按钮（v1.0.16）
        self._add_retry_button(index)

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

    # ---------- 每条链接的进度表格 ----------
    def _status_color(self, hex_color: str) -> QBrush:
        return QBrush(QColor(hex_color))

    def _table_setup_row(self, index: int, url: str) -> None:
        if self.job_table.rowCount() <= index:
            self.job_table.setRowCount(index + 1)
        url_text = url if len(url) <= 70 else url[:67] + "..."
        values = [str(index + 1), url_text, "排队中", "", "—", "—", "0.0 MB"]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setTextAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
            self.job_table.setItem(index, col, item)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setFormat("%p%")
        self.job_table.setCellWidget(index, 3, bar)
        self.job_bars[index] = bar
        self.job_seg[index] = (0, 1)

    def _table_set(self, index: int, column: int, text: str):
        """设置单元格文字，返回该单元格 item（便于进一步设置颜色）。"""
        if index < 0 or index >= self.job_table.rowCount():
            return None
        item = self.job_table.item(index, column)
        if item is None:
            item = QTableWidgetItem("")
            self.job_table.setItem(index, column, item)
        item.setText(text)
        return item

    def _add_retry_button(self, index: int) -> None:
        """在失败行的「状态」列放一个重试按钮，只重下这一条。"""
        btn = self._retry_buttons.get(index)
        if btn is None:
            btn = QPushButton("↻ 重试这一条")
            btn.setStyleSheet(
                "QPushButton{background:#fff0ed;color:#c0392b;border:1px solid #f0b7af;"
                "border-radius:5px;padding:3px 8px;font-size:12px;}"
                "QPushButton:hover{background:#ffe0da;}"
            )
            btn.clicked.connect(lambda _, i=index: self.retry_one(i))
            self._retry_buttons[index] = btn
        self.job_table.setCellWidget(index, 2, btn)

    def on_retry_ready(self, index: int) -> None:
        """worker 通知某行可重试（保留接口，当前在 on_failed 内直接加按钮）。"""
        self._add_retry_button(index)

    def retry_one(self, index: int) -> None:
        """单独重下一条失败的链接，不影响其它行；断点续传只补缺失分段。"""
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, APP_TITLE, "还有任务正在进行，请等全部结束后再单独重试。")
            return
        if index < 0 or index >= len(getattr(self, "_jobs", [])):
            return
        url, referer, output = self._jobs[index][0], self._jobs[index][1], self._jobs[index][2]
        ts_list = self._jobs[index][3] if len(self._jobs[index]) > 3 else None
        fmt = self._fmt_key()
        self.job_failed = max(0, self.job_failed - 1)
        self.job_seg[index] = (0, 1)
        # 移除失败行的按钮，让状态文字能正常显示
        old_btn = self._retry_buttons.pop(index, None)
        if old_btn is not None:
            self.job_table.removeCellWidget(index, 2)
            old_btn.deleteLater()
        self._table_set(index, 2, "重试中…")
        self._table_set(index, 4, "—")
        self._table_set(index, 5, "—")
        bar = self.job_bars.get(index)
        if bar:
            bar.setValue(0)
        self._append_log(f"↻ 正在单独重试第 {index + 1} 个（已下载分段会自动续传）：{url}")

        self.token = CancelToken()
        self.worker = BatchDownloadWorker(
            [(url, referer, output, ts_list)], self.token, output_format=fmt, parent=self
        )
        self.worker.status.connect(self.on_status)
        self.worker.progress.connect(self.on_progress)
        self.worker.speed.connect(self.on_speed)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.all_done.connect(self.on_all_done)
        self.worker.retry_ready.connect(self.on_retry_ready)
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.worker.start()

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


def _run_packed_selftest() -> int:
    """打包后自检：验证内置 ffmpeg 可用且能把 TS 封装成 mp4。

    通过环境变量 PYVID_SELFTEST=<输出文件> 触发，不启动界面；结果写入该文件。
    仅用于发布前验证打包产物，普通用户不会触发。
    """
    import json
    import subprocess
    import tempfile
    from pathlib import Path

    import format_util

    result_path = Path(os.environ["PYVID_SELFTEST"])
    info: dict = {"version": APP_VERSION}
    try:
        ffmpeg = format_util.find_ffmpeg()
        info["ffmpeg"] = ffmpeg
        if not ffmpeg:
            raise RuntimeError("exe 内找不到内置 ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            ts = Path(tmp) / "s.ts"
            mp4 = Path(tmp) / "s.mp4"
            subprocess.run(
                [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                 "-f", "lavfi", "-i", "testsrc=duration=1:size=128x96:rate=10",
                 "-f", "lavfi", "-i", "sine=duration=1",
                 "-c:v", "mpeg2video", "-c:a", "mp2", "-f", "mpegts", str(ts)],
                check=True, capture_output=True,
            )
            format_util.remux(ts, mp4, "mp4")
            head = mp4.read_bytes()[4:8]
            info["mp4_head"] = head.decode("latin1")
            info["mp4_size"] = mp4.stat().st_size
            if head != b"ftyp":
                raise RuntimeError("封装产物不是标准 mp4")
        info["ok"] = True
    except Exception as exc:  # noqa: BLE001
        info["ok"] = False
        info["error"] = str(exc)
    result_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return 0 if info.get("ok") else 1


def main() -> int:
    if os.environ.get("PYVID_SELFTEST"):
        return _run_packed_selftest()
    app = QApplication([])
    app.setApplicationName(APP_TITLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
