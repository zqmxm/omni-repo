# -*- coding: utf-8 -*-
"""批量照片加水印 · 核心自检（纯标准库，Windows/Linux CI 均可跑）"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import photo_watermark_core as core


class Rows(unittest.TestCase):
    def test_01_default_rows(self):
        self.assertEqual(len(core.DEFAULT_ROWS), 5)
        labels = [r[0] for r in core.DEFAULT_ROWS]
        self.assertIn("时 间", labels); self.assertIn("站 址", labels)

    def test_02_normalize_rows(self):
        r = core.normalize_rows([("a", "", "v"), {"label": "b", "sep": "/", "value": "w"}])
        self.assertEqual(r, [("a", "：", "v"), ("b", "/", "w")])

    def test_03_normalize_strips_control_chars(self):
        r = core.normalize_rows([("a\x01", "：", "v\x02")])
        self.assertEqual(r[0], ("a", "：", "v"))

    def test_04_max_rows(self):
        r = core.add_row([("x", "：", "y")] * core.MAX_ROWS)
        self.assertEqual(len(r), core.MAX_ROWS)

    def test_05_add_row(self):
        r = core.add_row(core.DEFAULT_ROWS, "新字段", "：", "内容")
        self.assertEqual(r[-1], ("新字段", "：", "内容"))

    def test_06_remove_row(self):
        r = core.remove_row(core.DEFAULT_ROWS, 0)
        self.assertEqual(len(r), 4); self.assertEqual(r[0][0], "地 点")

    def test_07_remove_invalid(self):
        self.assertEqual(len(core.remove_row(core.DEFAULT_ROWS, 99)), 5)

    def test_08_build_lines(self):
        lines = core.build_lines(core.DEFAULT_ROWS)
        self.assertTrue(lines[0].startswith("时 间："))
        self.assertIn("33030300000068", lines)

    def test_09_build_lines_multiline(self):
        lines = core.build_lines([("备 注", "：", "第一行\n第二行")])
        self.assertEqual(lines, ["备 注：第一行", "第二行"])


class Geometry(unittest.TestCase):
    def test_10_block_size_scale(self):
        a = core.watermark_block_size(1920, 1080, ["时 间：2026"], 1.0)
        b = core.watermark_block_size(1920, 1080, ["时 间：2026"], 2.0)
        self.assertGreater(b[0], a[0]); self.assertGreater(b[1], a[1])

    def test_11_block_size_more_lines(self):
        a = core.watermark_block_size(800, 600, ["a"], 1.0)
        b = core.watermark_block_size(800, 600, ["a"] * 6, 1.0)
        self.assertGreater(b[1], a[1])

    def test_12_anchor_four_corners(self):
        W, H, bw, bh = 1000, 800, 200, 100
        rec = {k: core.anchor_rect(W, H, bw, bh, k) for _, k in core.POSITIONS}
        self.assertEqual(rec["left_top"][:2], (20, 20))
        self.assertEqual(rec["right_top"][0], W - bw - 20)
        self.assertEqual(rec["left_bottom"][1], H - bh - 20)
        self.assertEqual(rec["right_bottom"][:2], (W - bw - 20, H - bh - 20))

    def test_13_anchor_clamped(self):
        x, y, w, h = core.anchor_rect(100, 100, 400, 400, "left_top")
        self.assertEqual((x, y), (0, 0))

    def test_14_drag_overrides_anchor(self):
        r = core.anchor_rect(1000, 800, 200, 100, "left_top", (0.5, 0.5))
        self.assertEqual(r[:2], (400, 350))

    def test_15_clamp_drag(self):
        self.assertEqual(core.clamp_drag(-1, 2), (0.0, 1.0))


class Output(unittest.TestCase):
    def test_16_output_name(self):
        self.assertEqual(core.output_name("C:/x/IMG_001.JPG", "JPG"), "IMG_001.jpg")
        self.assertEqual(core.output_name("a.jpeg", "PNG"), "a.png")

    def test_17_is_image(self):
        self.assertTrue(core.is_image("a.JPG"))
        self.assertTrue(core.is_image("a.webp"))
        self.assertFalse(core.is_image("a.exe"))

    def test_18_should_skip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.jpg"
            self.assertFalse(core.should_skip(p))
            p.write_bytes(b"x")
            self.assertTrue(core.should_skip(p))

    def test_19_collect_images(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("a.jpg", "b.PNG", "c.txt"):
                (Path(d) / n).write_bytes(b"x")
            sub = Path(d) / "sub"; sub.mkdir()
            (sub / "d.webp").write_bytes(b"x")
            got = core.collect_images(d)
            self.assertEqual(len(got), 3)
            self.assertTrue(all(Path(x).is_relative_to(Path(d)) for x in got))


class Assets(unittest.TestCase):
    def test_20_font_path(self):
        p = core.font_path()
        self.assertTrue(p.name.endswith("msyh.ttc"))
        self.assertFalse(str(p).startswith("C:\\\\") or "C:\\" in str(p)[:3])

    def test_21_font_exists(self):
        self.assertTrue(core.font_exists(), "内置微软雅黑字体应随源码/打包存在")

    def test_22_qss_interface_words(self):
        """界面关键文案按原版对齐（取自原版主脚本字节码常量）。"""
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        for w in ("批量添加水印", "添加图片", "添加文件夹", "移除选中", "水印内容",
                  "添加一行", "字号（越大越醒目）",
                  "水印位置（也可在预览里直接拖动水印块）", "今日水印", "相机真实可验", "保留原文件名",
                  "已存在自动跳过", "格式", "质量", "停止", "拖拽导入", "就绪",
                  "导入图片后显示预览", "实时更新", "exif_transpose", "--selftest"):
            self.assertIn(w, src, f"缺界面文案：{w}")

    def test_23_ui_font_size_memory(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            with patch.object(core, "settings_path", return_value=p):
                self.assertEqual(core.read_ui_font_size(), core.UI_FS_DEFAULT)
                self.assertEqual(core.write_ui_font_size(18), 18)
                self.assertEqual(core.read_ui_font_size(), 18)
                p.write_text("坏数据", encoding="utf-8")
                self.assertEqual(core.read_ui_font_size(), core.UI_FS_DEFAULT)


    def test_24_pyqt5_import_correct(self):
        """防止再犯：QDesktopServices 属于 QtGui，不能写在 QtWidgets 导入块。"""
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn("QCursor, QDesktopServices", src)
        self.assertNotIn("QTextEdit, QDesktopServices", src)


    def test_25_qss_scales_with_font(self):
        """界面字体放大时，控件行高/滑块/列表项也同步放大，不只是字。"""
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn("min-height:{min_h}px", src)
        self.assertIn("QListWidget::item", src)
        self.assertIn("QCheckBox::indicator", src)
        self.assertGreaterEqual(core.UI_FS_DEFAULT, 20)
        self.assertGreaterEqual(core.UI_FS_MAX, 32)


    def test_26_adaptive_layout(self):
        """三栏可等比缩放、右侧可滚动、行编辑框高度随内容自适应。"""
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        for w in ("QSplitter(Qt.Horizontal)", "setStretchFactor(0, 2)", "setWidgetResizable(True)",
                  "_init_geometry", "_fit_screen", "Key_F11", "_auto_height",
                  "setVerticalScrollBarPolicy", "QScrollArea"):
            self.assertIn(w, src, f"缺布局能力：{w}")
        self.assertNotIn("setFixedHeight(max(46, int(self.ui_fs * 3.0)))", src)


    def test_27_badge_is_original_style(self):
        """角标按原版：整图右下角小标识，不再是水印块右上角金色大字。"""
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        for w in ("_draw_badge", "真实可验", "相机 ", "min(w, h) * 0.024",
                  "相机真实可验"):
            self.assertIn(w, src, f"缺原版角标实现：{w}")
        self.assertNotIn('"今日水印", font=bf', src)
        self.assertNotIn("(255, 199, 51, 245)", src)


    def test_27_badge_original_asset(self):
        """标识原件是透明 RGBA 叠加层，且资源路径同时覆盖源码与打包形态。"""
        p = core.badge_asset_path()
        self.assertTrue(p.exists(), f"缺标识原件：{p}")
        head = p.read_bytes()[:26]
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n", "应为 PNG")
        self.assertEqual(head[12:16], b"IHDR", "应有 IHDR")
        import struct
        w, h = struct.unpack(">II", head[16:24])
        self.assertGreaterEqual(w, 1000)
        self.assertGreaterEqual(h, 1000)
        self.assertEqual(head[25], 6, "应为 RGBA（color type 6）")
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn("_badge_layer", src)
        self.assertIn("Image.alpha_composite(overlay, layer)", src)
        self.assertIn("if badge:", src)
        self.assertIn("badge_on_off_diff_pixels", src)
        # 勾选与不勾选必须真正做到「加/不加」
        seg = src[src.index("def draw_watermark"):src.index("def _badge_layer")]
        self.assertIn("out = Image.alpha_composite(img.convert(\"RGBA\"), overlay)", seg)


    def test_28_no_dark_background_and_no_drag_text(self):
        """v1.6.0：不要黑底色块、不要预览上的「拖动调整位置」大字，但拖动能力仍在。"""
        src = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("d.rounded_rectangle([x, y, x + bw, y + bh]", src)
        self.assertNotIn("sld_alpha", src)
        self.assertNotIn("水印底色（越深越遮光）", src)
        self.assertNotIn("拖动调整位置", src)
        self.assertNotIn("p.fillRect", src)
        # 拖动命中逻辑保留，只是不再往预览上叠字/叠色块
        for w in ("mousePressEvent", "mouseMoveEvent", "self.wm_rect", "可直接用鼠标拖动预览中的水印块调整位置"):
            self.assertIn(w, src, f"拖动能力被误删：{w}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
