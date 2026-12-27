"""界面冒烟测试（无显示环境用 QT_QPA_PLATFORM=offscreen）。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication
import openpyxl

import generator
import main as app_main
from rules import make_rule_template


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_window_initializes_and_loads_rules(self):
        win = app_main.MainWindow()
        self.assertEqual(win.windowTitle(), "模板方案批量生成器")
        with tempfile.TemporaryDirectory() as td:
            rule = make_rule_template(Path(td) / "规则.xlsx")
            wb = openpyxl.load_workbook(rule)
            ws = wb["替换规则"]
            for r, vals in ((5, ("甲公司", "李四")), (6, ("乙公司", "王五")), (7, ("丙公司", "赵六"))):
                ws.cell(row=r, column=2, value=vals[0])
                ws.cell(row=r, column=3, value=vals[1])
            wb.save(rule)
            wb.close()
            win.load_rules(str(rule))
            self.assertEqual(len(win.schemes), 3)
            self.assertEqual([s.name for s in win.schemes], ["模板1", "模板2", "模板3"])
            self.assertEqual(win.preview.rowCount(), 3)
            win.add_templates([td])
            self.assertEqual(len(win.template_paths()), 1)
            self.assertTrue(win.out_edit.text().endswith("output"))
            opts = win.options()
            self.assertIsInstance(opts, generator.Options)
        win.close()

    def test_window_size_and_position_persist(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / "window.ini"
            s1 = QSettings(str(state), QSettings.IniFormat)
            win1 = app_main.MainWindow(s1)
            win1.resize(1200, 900)
            win1.move(60, 40)
            win1.close()
            s1.sync()

            s2 = QSettings(str(state), QSettings.IniFormat)
            win2 = app_main.MainWindow(s2)
            self.assertEqual(win2.size().width(), 1200)
            self.assertEqual(win2.size().height(), 900)
            self.assertEqual(win2.pos().x(), 60)
            self.assertEqual(win2.pos().y(), 40)
            win2.close()

    def test_clear_rules_and_rule_table_excluded_from_templates(self):
        with tempfile.TemporaryDirectory() as td:
            rule = make_rule_template(Path(td) / "规则.xlsx")
            wb = openpyxl.load_workbook(rule)
            ws = wb["替换规则"]
            ws["B5"] = "甲公司"
            wb.save(rule)
            wb.close()

            win = app_main.MainWindow()
            win.add_templates([str(rule)])
            self.assertEqual(len(win.template_paths()), 1)
            win.load_rules(str(rule))
            self.assertEqual(win.schemes[0].rules[0].new, "甲公司")
            self.assertEqual(win.template_paths(), [])  # 规则表自动从模板区移除
            win.clear_rules()
            self.assertEqual(win.schemes, [])
            self.assertEqual(win.rule_path, "")
            self.assertEqual(win.preview.rowCount(), 0)
            win.close()

    def test_default_output_follows_templates_and_space_preview(self):
        """程序自动回填默认输出路径不应把 output_manual 误置为 True。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            d1, d2 = td / "x" / "模板A", td / "y" / "模板B"
            d1.mkdir(parents=True)
            d2.mkdir(parents=True)
            win = app_main.MainWindow()
            win.add_templates([str(d1)])
            self.assertFalse(win.output_manual)
            self.assertEqual(Path(win.out_edit.text()).resolve(), (d1.parent / "output").resolve())
            win.clear_templates()
            win.add_templates([str(d2)])
            self.assertFalse(win.output_manual)
            self.assertEqual(Path(win.out_edit.text()).resolve(), (d2.parent / "output").resolve())
            self.assertFalse(win.cancel_btn.isEnabled())
            win.close()
        self.assertEqual(app_main.SchemeTable._visible(" "), "␣")
        self.assertEqual(app_main.SchemeTable._visible(" 甲 "), "␣甲␣")
        self.assertEqual(app_main.SchemeTable._visible("甲"), "甲")

    def test_naming_and_inspector_dialogs(self):
        import inspector
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / "win.ini"
            win = app_main.MainWindow(QSettings(str(state), QSettings.IniFormat))
            dlg = app_main.FolderNamingDialog(win.naming, [])
            dlg.pattern.setText("{日期:-}_{序号:3}_{方案名}")
            dlg.start.setValue(7)
            win.naming = dlg.result_naming()
            win._settings.setValue("folderPattern", win.naming.pattern)
            win._settings.setValue("folderStartAt", win.naming.start_at)
            win._settings.sync()
            self.assertEqual(win.options().naming.pattern, "{日期:-}_{序号:3}_{方案名}")
            win2 = app_main.MainWindow(QSettings(str(state), QSettings.IniFormat))
            self.assertEqual(win2.naming.pattern, "{日期:-}_{序号:3}_{方案名}")
            self.assertEqual(win2.naming.start_at, 7)
            win2.close()

            cands = [inspector.TextCandidate(text=f"原文{i}", count=40 - i) for i in range(40)]
            idlg = app_main.InspectorDialog(cands, {"原文0"}, win)
            checked = [idlg.table.item(r, 1).text() for r in range(idlg.table.rowCount())
                       if idlg.table.item(r, 0).checkState() == Qt.Checked]
            self.assertEqual(len(checked), 24)  # 前 25 条中排除已在表头的原文0
            idlg.search.setText("原文35")
            idlg._filter("原文35")
            self.assertEqual(sum(not idlg.table.isRowHidden(r)
                                 for r in range(idlg.table.rowCount())), 1)
            idlg._toggle_all(True)
            idlg._accept_selection()
            self.assertEqual(idlg.selected, ["原文35"])
            win.close()

    def test_small_saved_geometry_is_clamped_and_buttons_not_clipped(self):
        """旧版保存的 860x700 会挤掉按钮和预览表，恢复时必须钳制为完整可见尺寸。"""
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / "old.ini"
            s1 = QSettings(str(state), QSettings.IniFormat)
            s1.setValue("windowGeometry", [406, 28, 860, 700])
            s1.sync()

            win = app_main.MainWindow(QSettings(str(state), QSettings.IniFormat))
            win.show()
            self.app.processEvents()
            self.assertGreaterEqual(win.width(), 940)
            self.assertGreaterEqual(win.height(), 880)
            self.assertGreaterEqual(win.preview.height(), 160)
            self.assertGreaterEqual(win.log_view.height(), 120)
            self.assertLessEqual(win.start_btn.geometry().bottom(), win.height())
            self.assertLessEqual(win.log_view.geometry().bottom(), win.height())
            win.close()


if __name__ == "__main__":
    unittest.main()
