"""截图教学自动化助手 — 程序入口。"""
from __future__ import annotations

import sys
from pathlib import Path

# 允许以源码方式运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from ui.main_window import MainWindow


def _selftest():
    """打包后自检：验证 OCR 与核心模块在打包环境中可用，结果写入文件。"""
    from pathlib import Path
    out = Path.home() / ".截图教学自动化助手" / "selftest.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s):
        lines.append(s)
        try:
            out.write_text("\n".join(lines), encoding="utf-8")
        except Exception:
            pass

    log("=== 自检开始 ===")
    try:
        from core.ocr import recognize
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (400, 120), "white")
        d = ImageDraw.Draw(img)
        d.text((20, 40), "Hello 123", fill="black")
        result = recognize(img)
        log(f"OCR 识别结果: {result}")
        assert result, "OCR 未识别出文字"
        log("OCR 自检通过")
    except Exception as e:
        log(f"OCR 自检失败: {repr(e)}")
        raise
    from core.model import Flow, Step
    f = Flow(name="自检")
    f.add_step(Step(type="click"))
    log("核心模块自检通过")
    log("=== 自检全部通过 ===")


def main():
    if "--selftest" in sys.argv:
        _selftest()
        return
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("截图教学自动化助手")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
