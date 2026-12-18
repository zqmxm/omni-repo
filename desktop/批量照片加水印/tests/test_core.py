# -*- coding: utf-8 -*-
"""批量照片加水印 v1.6.0 · 核心算法自检（零第三方依赖）。

覆盖新版 API：DEFAULT_ROWS / normalize_rows / build_lines / add_row /
remove_row / output_name / unique_output_name / should_skip / collect_images /
watermark_block_size / anchor_rect / clamp_drag / 字体与角标路径解析。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import photo_watermark_core as m


class 水印内容(unittest.TestCase):
    def test_默认4行(self):
        rows = m.normalize_rows(m.DEFAULT_ROWS)
        self.assertEqual(len(rows), 4)
        self.assertEqual([r[0] for r in rows], ["时 间", "地 点", "经纬度", "备 注"])
        self.assertEqual(rows[0][1], "：")

    def test_默认行绘制(self):
        lines = m.build_lines(m.DEFAULT_ROWS)
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[0].startswith("时 间："))
        self.assertIn("温州理工学院", lines[1])
        self.assertIn("27.803992", lines[2])
        # 备注已去掉多余数字串
        self.assertNotIn("33030300000068", lines[3])

    def test_新增行不显示新字段(self):
        rows = m.add_row(m.DEFAULT_ROWS)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1], ("", "：", ""))
        # 空行不绘制
        self.assertEqual(m.build_lines(rows), m.build_lines(m.DEFAULT_ROWS))

    def test_删除行(self):
        rows = m.remove_row(m.DEFAULT_ROWS, 1)
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[0] for r in rows], ["时 间", "经纬度", "备 注"])
        self.assertEqual(m.remove_row(m.DEFAULT_ROWS, 99), m.normalize_rows(m.DEFAULT_ROWS))

    def test_行数上限(self):
        rows = m.normalize_rows(m.DEFAULT_ROWS)
        for _ in range(20):
            rows = m.add_row(rows, label="X", value="Y")
        self.assertLessEqual(len(rows), m.MAX_ROWS)

    def test_规范化与多行内容(self):
        rows = m.normalize_rows([("字段", "", "第一行\n第二行")])
        self.assertEqual(rows[0][1], "：")  # 空分隔符回退冒号
        self.assertEqual(m.build_lines(rows), ["字段：第一行", "第二行"])


class 坐标与拖动(unittest.TestCase):
    def test_默认位置左下(self):
        self.assertEqual(m.DEFAULT_POSITION, "left_bottom")

    def test_锚点限幅(self):
        x, y, bw, bh = m.anchor_rect(800, 600, 200, 100, "right_bottom")
        self.assertGreaterEqual(x, 0)
        self.assertLessEqual(x + bw, 800)
        self.assertLessEqual(y + bh, 600)

    def test_拖动归一化限幅(self):
        self.assertEqual(m.clamp_drag(-1, 2), (0.0, 1.0))
        self.assertEqual(m.clamp_drag(0.3, 0.7), (0.3, 0.7))

    def test_块宽不超过图宽(self):
        lines = ["这是一段很长的水印文字" * 5]
        w, h = m.watermark_block_size(400, 900, lines, 1.0)
        self.assertLessEqual(w, 400 - 2)


class 输出与文件(unittest.TestCase):
    def test_保留原名换扩展名(self):
        self.assertEqual(m.output_name("a/b/照片.png", "JPG"), "照片.jpg")
        self.assertEqual(m.output_name("照片.JPEG", "png"), "照片.png")

    def test_同名去重(self):
        used = set()
        self.assertEqual(m.unique_output_name("x/a.jpg", "JPG", used), "a.jpg")
        self.assertEqual(m.unique_output_name("y/a.jpg", "JPG", used), "a_2.jpg")
        self.assertEqual(m.unique_output_name("z/A.jpg", "JPG", used), "A_3.jpg")

    def test_已存在跳过(self):
        self.assertTrue(m.should_skip(Path(__file__)))
        self.assertFalse(m.should_skip(str(Path(__file__)) + ".none"))


class 字体与角标(unittest.TestCase):
    def test_8款字体选项(self):
        self.assertEqual(len(m.WATERMARK_FONTS), 8)
        names = {f for _l, f in m.WATERMARK_FONTS}
        self.assertIn("msyhbd.ttc", names)
        self.assertIn("Deng.ttf", names)

    def test_字体解析(self):
        for _label, f in m.WATERMARK_FONTS:
            self.assertTrue(m.resolve_font_path(f).name, f)

    def test_角标独立大小默认值(self):
        self.assertEqual(m.BADGE_TOP_DEFAULT, 22)
        self.assertEqual(m.BADGE_BOTTOM_DEFAULT, 26)
        self.assertEqual((m.BADGE_PCT_MIN, m.BADGE_PCT_MAX), (10, 60))

    def test_角标素材存在(self):
        top, bottom = m.badge_corner_paths()
        self.assertTrue(top.exists(), top)
        self.assertTrue(bottom.exists(), bottom)


if __name__ == "__main__":
    unittest.main(verbosity=2)
