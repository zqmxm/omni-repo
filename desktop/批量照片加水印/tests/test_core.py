# -*- coding: utf-8 -*-
"""批量照片加水印 · 对照成品界面逐项自检（零第三方依赖）。"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import photo_watermark_core as m


class 水印内容(unittest.TestCase):
    def test_默认五行可改(self):
        rows = m.default_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual([r.label for r in rows], ["时间", "地点", "经纬度", "备注", "站址"])
        self.assertEqual(rows[0].text(), "时间：2026.08.24 11:46:21")

    def test_添加一行与上限(self):
        rows = m.add_row(m.default_rows(), "备注", "内容")
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[-1].text(), "备注：内容")
        big = [m.Row()] * 12
        with self.assertRaises(ValueError):
            m.add_row(big)

    def test_删除行(self):
        rows = m.remove_row(m.default_rows(), 2)
        self.assertEqual([r.label for r in rows], ["时间", "地点", "备注", "站址"])
        self.assertEqual(m.remove_row([m.Row()], 0), [m.Row()])
        with self.assertRaises(IndexError):
            m.remove_row(rows, 99)

    def test_字段名冒号内容都可改(self):
        rows = m.edit_row(m.default_rows(), 1, label="地址", colon=":", value="温州市")
        self.assertEqual(rows[1].text(), "地址:温州市")
        with self.assertRaises(IndexError):
            m.edit_row(rows, 99, label="x")

    def test_空行不画(self):
        rows = [m.Row("时间", "：", "2026.08.24"), m.Row(), m.Row("地点", "：", "温州市")]
        self.assertEqual(m.visible_lines(rows), ["时间：2026.08.24", "地点：温州市"])
        self.assertEqual(m.watermark_text(rows), "时间：2026.08.24\n地点：温州市")

    def test_时间自动填又允许手改(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.jpg"; p.write_bytes(b"x")
            rows = [m.Row("时间", "：", ""), m.Row("时间", "：", "我手改的")]
            out = m.fill_time(rows, str(p), "2026.08.24 11:46:21")
            self.assertEqual(out[0].value, "2026.08.24 11:46:21")
            self.assertEqual(out[1].value, "我手改的")
        self.assertRegex(m.date_value("/不存在xyz.jpg"), r"^\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2}$")


class 样式(unittest.TestCase):
    def test_默认与校验(self):
        s = m.Style()
        self.assertEqual((s.scale, s.shade, s.position, s.fmt, s.quality),
                         (1.0, 0.60, "右下", "JPG", 95))
        self.assertEqual(s.validate(), [])
        self.assertTrue(m.Style(scale=9).validate())
        self.assertTrue(m.Style(shade=2).validate())
        self.assertTrue(m.Style(position="随便").validate())
        self.assertTrue(m.Style(fmt="BMP").validate())
        self.assertTrue(m.Style(quality=0).validate())
        self.assertTrue(m.Style(drag=(1.5, 0.2)).validate())

    def test_底色越深越遮光(self):
        self.assertEqual(m.Style(shade=0.6).bg_alpha(), 153)
        self.assertEqual(m.Style(shade=0).bg_alpha(), 0)
        self.assertEqual(m.Style(shade=1).bg_alpha(), 255)

    def test_字号倍率越大越醒目(self):
        s = m.Style()
        a, b = s.font_size(1000, 800), m.Style(scale=2.0).font_size(1000, 800)
        self.assertEqual(b, a * 2)
        self.assertGreaterEqual(s.font_size(10, 10), 10)

    def test_水印块尺寸(self):
        w, h = m.block_size(["时间：2026.08.24 11:46:21", "地点：温州市"], 20)
        self.assertGreater(w, 100)
        self.assertGreater(h, 50)
        self.assertGreater(m.block_size(["长" * 20], 20)[0], m.block_size(["短"], 20)[0])

    def test_九宫格位置(self):
        s = m.Style(position="右下")
        self.assertEqual(m.anchor(s, 100, 100, 20, 10, 0), (80, 90))
        self.assertEqual(m.anchor(m.Style(position="中心"), 100, 100, 20, 10, 0), (40, 45))
        self.assertEqual(m.anchor(m.Style(position="左上"), 100, 100, 20, 10, 0), (0, 0))
        # 块比画布大也不越界
        self.assertEqual(m.anchor(s, 10, 10, 20, 10, 0), (0, 0))

    def test_预览拖动优先于下拉框(self):
        d = m.from_drag_px(40, 45, 100, 100, 20, 10)
        self.assertEqual(d, (0.5, 0.5))
        s = m.Style(position="右下", drag=d)
        self.assertEqual(m.anchor(s, 100, 100, 20, 10, 0), (40, 45))
        self.assertEqual(m.from_drag_px(999, -5, 100, 100, 20, 10), (1.0, 0.0))

    def test_今日水印标识(self):
        self.assertIn("今日水印", m.badge_text(m.Style()))
        self.assertEqual(m.badge_text(m.Style(badge=False)), "")


class 批量与输出(unittest.TestCase):
    def test_图片识别与格式(self):
        self.assertTrue(m.is_image("A.JPG"))
        self.assertFalse(m.is_image("a.txt"))
        self.assertEqual(m.output_ext("JPG"), ".jpg")
        self.assertEqual(m.output_ext("png"), ".png")

    def test_保留原文件名(self):
        self.assertEqual(m.output_path("C:/照片/IMG_001.jpg", "输出", m.Style()).name, "IMG_001.jpg")
        self.assertEqual(m.output_path("C:/照片/IMG_001.png", "输出", m.Style(fmt="PNG")).name, "IMG_001.png")
        self.assertEqual(m.clean_filename("a/b:c"), "a_b_c")

    def test_已存在自动跳过_不覆盖(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.jpg", Path(d) / "b.jpg"
            a.write_bytes(b"a"); b.write_bytes(b"b")
            out = Path(d) / "结果"; out.mkdir()
            (out / "a.jpg").write_bytes("已存在".encode("utf-8"))
            todo, skipped = m.plan([str(a), str(b), str(a), str(Path(d)/"x.txt")], str(out), m.Style())
            self.assertEqual(len(todo), 1)
            self.assertEqual(Path(todo[0][1]).name, "b.jpg")
            self.assertIn(str(a), skipped)
            self.assertEqual((out / "a.jpg").read_bytes(), "已存在".encode("utf-8"))

    def test_进度条(self):
        self.assertEqual(m.progress(0, 10), 0)
        self.assertEqual(m.progress(3, 10), 30)
        self.assertEqual(m.progress(10, 10), 100)
        self.assertEqual(m.progress(3, 0), 0)

    def test_存盘参数(self):
        self.assertEqual(m.save_kwargs(m.Style())["quality"], 95)
        self.assertNotIn("quality", m.save_kwargs(m.Style(fmt="PNG")))
        self.assertEqual(m.save_kwargs(m.Style(fmt="WEBP", quality=80))["quality"], 80)


class 界面模块(unittest.TestCase):
    def test_界面模块可加载(self):
        import main
        self.assertEqual(main.TITLE, "批量照片水印")
        self.assertIn("打卡相机风格", main.TIP)
        self.assertTrue(callable(main.draw_watermark))


if __name__ == "__main__":
    unittest.main()


class 界面字体(unittest.TestCase):
    """注意：测的是软件界面上的字，不是水印块里的字号滑杆。"""
    def test_默认值与范围(self):
        import main
        self.assertEqual(main.UI_FONT_DEFAULT, 12)   # 旧 Tk 默认约 10pt
        self.assertEqual((main.UI_FONT_MIN, main.UI_FONT_MAX), (9, 20))
        self.assertLess(main.UI_FONT_MIN, main.UI_FONT_DEFAULT)
        self.assertIsInstance(main.ui_family(), str)

    def test_设置往返与非法值回退(self):
        import main
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            old = main.SETTINGS_PATH
            main.SETTINGS_PATH = p
            try:
                main.save_ui_font_size(14)
                self.assertEqual(main.load_ui_font_size(), 14)
                p.write_text('{"ui_font_size": 999}', encoding="utf-8")
                self.assertEqual(main.load_ui_font_size(), main.UI_FONT_DEFAULT)
                p.write_text('{"ui_font_size": 3}', encoding="utf-8")
                self.assertEqual(main.load_ui_font_size(), main.UI_FONT_DEFAULT)
                p.write_text('坏掉的json', encoding="utf-8")
                self.assertEqual(main.load_ui_font_size(), main.UI_FONT_DEFAULT)
                # 不写死绝对路径：temp 目录随平台变化（Windows 也可能在 C:\）
                self.assertTrue(p.is_relative_to(Path(d)))
            finally:
                main.SETTINGS_PATH = old

    def test_界面有加减字号按钮(self):
        import main
        for fn in ("ui_font_up", "ui_font_down", "set_ui_font", "apply_ui_font"):
            self.assertTrue(callable(getattr(main.App if fn != "apply_ui_font" else main, fn, None)), fn)
        # 无图形环境时也不应抛异常（内部逐项 try/except）
        main.apply_ui_font(12)

    def test_界面字号与水印字号是两件事(self):
        import main
        self.assertEqual(m.Style().scale, 1.0)       # 水印字号滑杆仍是 1.0x
        self.assertNotEqual(main.UI_FONT_DEFAULT, m.Style().scale * 10)

