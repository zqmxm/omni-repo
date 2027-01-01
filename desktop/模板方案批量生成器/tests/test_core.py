"""核心引擎回归测试：规则表、方案分组、目录结构、文件名与内容替换。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import docx
import openpyxl
import pymupdf
import xlwt

import doc_engine
import generator
import pdf_engine
from rules import SCOPE_BOTH, Rule, RuleError, Scheme, make_rule_template, parse_rules, sanitize_name


def make_docx(path: Path, text: str) -> None:
    d = docx.Document()
    d.add_paragraph(text)
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).text = text
    d.save(path)


def make_xlsx(path: Path, text: str) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "数据表"
    ws["A1"] = text
    wb.save(path)


def make_pdf(path: Path, text: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 80), text, fontsize=14)
    doc.set_metadata({"title": text})
    doc.save(path)
    doc.close()


def make_xls(path: Path, text: str) -> None:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sheet1")
    ws.write(0, 0, text)
    wb.save(path)


class RuleTableTests(unittest.TestCase):
    def test_template_parse_transposed_layout(self):
        with tempfile.TemporaryDirectory() as td:
            p = make_rule_template(Path(td) / "替换规则表模板.xlsx")
            wb = openpyxl.load_workbook(p)
            self.assertIn("填写示例", wb.sheetnames)
            self.assertIn("填写说明", wb.sheetnames)
            ws = wb["替换规则"]
            self.assertEqual(ws["A4"].value, "方案名↓ / 原内容→")
            # 预置 10 列原内容列（B~F 为 AAAA~EEEE 占位、G~K 留空），辅助列在 L/M
            self.assertEqual([ws.cell(row=4, column=c).value for c in range(2, 12)],
                             ["AAAA", "BBBB", "CCCC", "DDDD", "EEEE", *([None] * 5)])
            self.assertEqual(ws["L4"].value, "适用范围（选填）")
            self.assertEqual(ws["M4"].value, "说明（可不填）")
            # 预置 20 行方案名（模板1~模板20），交叉格全空
            self.assertEqual([ws.cell(row=r, column=1).value for r in range(5, 25)],
                             [f"模板{i}" for i in range(1, 21)])
            for r in range(5, 25):
                self.assertEqual([ws.cell(row=r, column=c).value for c in range(2, 14)],
                                 [None] * 12)
            # 空模板不会解析出方案（给出清晰提示）
            with self.assertRaises(RuleError) as cm:
                parse_rules(p)
            self.assertIn("没有任何有效替换规则", str(cm.exception))

            # 只在模板1、模板2 的交叉格填内容，其余 18 个预置行自动跳过
            ws["B5"], ws["C5"] = "甲公司", "李四"
            ws["B6"], ws["C6"] = "乙公司", "王五"
            wb.save(p)
            wb.close()
            schemes, sheet = parse_rules(p)
            self.assertEqual(sheet, "替换规则")
            self.assertEqual(len(schemes), 2)
            self.assertEqual([s.name for s in schemes], ["模板1", "模板2"])
            self.assertEqual([s.folder_name for s in schemes], ["01_模板1", "02_模板2"])
            for s in schemes:
                self.assertEqual([r.old for r in s.rules], ["AAAA", "BBBB"])
            self.assertEqual([r.new for r in schemes[0].rules], ["甲公司", "李四"])
            self.assertEqual([r.new for r in schemes[1].rules], ["乙公司", "王五"])

    def test_many_old_columns_end_to_end(self):
        """用户场景：原内容可能有十几条甚至更多，每个方案行的替换都完整生效。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            olds = [f"OLD_{i:02d}" for i in range(1, 13)]
            src = td / "合同_OLD_01.docx"
            make_docx(src, " / ".join(olds))

            rule_path = td / "many.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名↓ / 原内容→", *olds, "适用范围（选填）", "说明（可不填）"])
            for idx, name in enumerate(("甲公司版", "乙公司版", "丙公司版"), 1):
                ws.append([name, *[f"{name}_{i:02d}" for i in range(1, 13)], "两者", ""])
            wb.save(rule_path)

            schemes, _ = parse_rules(rule_path)
            self.assertEqual(len(schemes), 3)
            for s in schemes:
                self.assertEqual(len(s.rules), 12)
            res = generator.generate(generator.collect_templates([src]), schemes, td / "output")
            self.assertEqual(len(res.errors), 0, res.errors)
            for d, name in zip(res.scheme_dirs, ("甲公司版", "乙公司版", "丙公司版")):
                self.assertEqual(d.name, f"{d.name[:2]}_{name}")
                out = d / f"合同_{name}_01.docx"
                self.assertTrue(out.is_file(), str(out))
                text = docx.Document(out).paragraphs[0].text
                self.assertIn(f"{name}_01", text)
                self.assertIn(f"{name}_12", text)
                self.assertNotIn("OLD_01", text)
                self.assertNotIn("OLD_12", text)

    def test_date_formatted_old_cell(self):
        """用户场景：Excel/WPS 把「2026年12月」自动转成日期，应按显示文本读取并替换。"""
        import datetime
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "AAAA-竣工技术资料.docx"
            make_docx(src, "编制日期：2026年12月；编号：18957722573")

            rule_path = td / "date.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名↓ / 原内容→", 18957722573,
                       datetime.datetime(2026, 12, 1), "适用范围（选填）", "说明（可不填）"])
            ws["C1"].number_format = 'yyyy"年"m"月"'
            ws.append(["模板1", "哈哈哈哈哈哈", "哈哈哈红红火火恍恍惚惚", "两者", ""])
            wb.save(rule_path)

            schemes, _ = parse_rules(rule_path)
            self.assertEqual(len(schemes), 1)
            self.assertEqual([r.old for r in schemes[0].rules],
                             ["18957722573", "2026年12月"])
            res = generator.generate(generator.collect_templates([src]), schemes, td / "output")
            self.assertEqual(len(res.errors), 0, res.errors)
            out = res.scheme_dirs[0] / "AAAA-竣工技术资料.docx"
            self.assertTrue(out.is_file(), str(out))
            text = docx.Document(out).paragraphs[0].text
            self.assertNotIn("2026年12月", text)
            self.assertNotIn("18957722573", text)
            self.assertIn("哈哈哈红红火火恍恍惚惚", text)
            self.assertIn("哈哈哈哈哈哈", text)

    def test_transposed_blank_cell_scope_and_errors(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名↓ / 原内容→", "111", "张三", "适用范围", "备注（软件忽略）"])
            ws.append(["甲方案", "AAA", None, "两者", "不替换张三"])
            ws.append(["乙方案", None, "王五", "文件名", ""])
            wb.save(p)
            schemes, _ = parse_rules(p)
            self.assertEqual([s.folder_name for s in schemes], ["01_甲方案", "02_乙方案"])
            self.assertEqual([(r.old, r.new, r.scope) for r in schemes[0].rules],
                             [("111", "AAA", "两者")])
            self.assertEqual([(r.old, r.new, r.scope) for r in schemes[1].rules],
                             [("张三", "王五", "文件名")])

            # 手写横表头（A1 只写「方案名」，右侧直接列原文）也能识别
            hand = Path(td) / "hand.xlsx"
            wb1 = openpyxl.Workbook()
            ws1 = wb1.active
            ws1.append(["方案名", "111", "张三"])
            ws1.append(["甲公司版", "甲公司", "李四"])
            wb1.save(hand)
            s1, _ = parse_rules(hand)
            self.assertEqual([(r.old, r.new) for r in s1[0].rules],
                             [("111", "甲公司"), ("张三", "李四")])

            # 重复原文、空方案行给出清晰报错
            bad = Path(td) / "bad.xlsx"
            wb2 = openpyxl.Workbook()
            ws2 = wb2.active
            ws2.append(["方案名↓ / 原内容→", "111", "111"])
            ws2.append(["甲方案", "AAA", "BBB"])
            wb2.save(bad)
            with self.assertRaises(RuleError) as cm:
                parse_rules(bad)
            self.assertIn("重复", str(cm.exception))

            # 预置了方案名但交叉格全空的行自动跳过，不会报错或生成空文件夹
            empty_row = Path(td) / "empty_row.xlsx"
            wb3 = openpyxl.Workbook()
            ws3 = wb3.active
            ws3.append(["方案名↓ / 原内容→", "111", "张三"])
            ws3.append(["模板1", None, None])
            ws3.append(["模板2", "AAA", None])
            wb3.save(empty_row)
            s3, _ = parse_rules(empty_row)
            self.assertEqual(len(s3), 1)
            self.assertEqual(s3[0].name, "模板2")
            self.assertEqual(s3[0].folder_name, "01_模板2")
            # 交叉格填了内容但表头该列没填原内容 → 清晰报错
            bad3 = Path(td) / "bad3.xlsx"
            wb4 = openpyxl.Workbook()
            ws4 = wb4.active
            ws4.append(["方案名↓ / 原内容→", "111", "张三"])
            ws4.append(["模板1", "AAA", None, "BBB"])
            wb4.save(bad3)
            with self.assertRaises(RuleError) as cm3:
                parse_rules(bad3)
            self.assertIn("第 2 行", str(cm3.exception))
            self.assertIn("没有填写「原内容」", str(cm3.exception))

    def test_matrix_blank_cell_scope_and_errors(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["原内容", "甲方案", "乙方案", "适用范围", "备注（软件忽略）"])
            ws.append(["111", "AAA", None, "两者", "乙方案不改这处"])
            ws.append(["张三", "李四", "王五", "文件名", ""])
            wb.save(p)
            schemes, _ = parse_rules(p)
            self.assertEqual([s.folder_name for s in schemes], ["01_甲方案", "02_乙方案"])
            self.assertEqual([(r.old, r.new, r.scope) for r in schemes[0].rules],
                             [("111", "AAA", "两者"), ("张三", "李四", "文件名")])
            self.assertEqual([(r.old, r.new, r.scope) for r in schemes[1].rules],
                             [("张三", "王五", "文件名")])

            bad = Path(td) / "bad_matrix.xlsx"
            wb2 = openpyxl.Workbook()
            ws2 = wb2.active
            ws2.title = "替换规则"
            ws2.append(["原内容", "甲方案", "乙方案", "适用范围"])
            ws2.append([None, "AAA", "BBB", "两者"])
            wb2.save(bad)
            with self.assertRaises(RuleError) as cm:
                parse_rules(bad)
            self.assertIn("第 2 行", str(cm.exception))
            self.assertIn("原内容", str(cm.exception))

    def test_blank_scheme_auto_named_and_scope(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名", "原内容", "替换为", "适用范围"])
            ws.append([None, "111", "222", None])
            ws.append([None, "AAA", "BBB", "文件名"])
            ws.append(["第二批", "111", "333", "内容"])
            wb.save(p)
            schemes, _ = parse_rules(p)
            self.assertEqual([s.folder_name for s in schemes], ["01", "02_第二批"])
            self.assertEqual(schemes[0].rules[0].scope, SCOPE_BOTH)
            self.assertEqual(schemes[0].rules[1].scope, "文件名")
            self.assertEqual(schemes[1].rules[0].scope, "内容")

    def test_clear_errors(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["方案名", "原内容", "替换为", "适用范围"])
            ws.append(["方案1", "111", "222", "错误范围"])
            wb.save(p)
            with self.assertRaises(RuleError) as cm:
                parse_rules(p)
            self.assertIn("第 2 行", str(cm.exception))
            self.assertIn("适用范围", str(cm.exception))

            p2 = Path(td) / "empty.xlsx"
            wb2 = openpyxl.Workbook()
            wb2.active.title = "替换规则"
            wb2.active.append(["方案名", "原内容", "替换为", "适用范围"])
            wb2.save(p2)
            with self.assertRaises(RuleError) as cm2:
                parse_rules(p2)
            self.assertIn("没有任何有效替换规则", str(cm2.exception))

            with self.assertRaises(RuleError) as cm3:
                parse_rules(Path(td) / "not_exist.xlsx")
            self.assertIn("找不到替换规则表", str(cm3.exception))

    def test_sanitize_name(self):
        self.assertEqual(sanitize_name('a/b:c*?"<>|'), "a_b_c______")
        self.assertEqual(sanitize_name("   "), "未命名")
        self.assertEqual(sanitize_name("CON"), "_CON")


class NameTests(unittest.TestCase):
    def test_sequential_name_rules_and_scope(self):
        rules = [
            Rule("111", "222", "两者"),
            Rule("222", "333", "文件名"),
            Rule("111", "999", "内容"),
        ]
        self.assertEqual(generator.apply_name_rules("合同111", rules), "合同333")
        self.assertEqual(generator.apply_name_rules("合同222", [Rule("222", "内容专用", "内容")]), "合同222")

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.docx"
            p.write_text("x")
            self.assertEqual(generator.unique_path(p).name, "a_2.docx")
            (Path(td) / "a_2.docx").write_text("x")
            self.assertEqual(generator.unique_path(p).name, "a_3.docx")


class ContentTests(unittest.TestCase):
    def test_docx_xlsx_xls_pdf_content(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cases = {
                "a.docx": (make_docx, "合同111号"),
                "b.xlsx": (make_xlsx, "编号111"),
                "c.xls": (make_xls, "编号111"),
                "d.pdf": (make_pdf, "编号111"),
            }
            pairs = [("111", "222")]
            opts = generator.Options()
            for name, (factory, text) in cases.items():
                src = td / "src" / name
                src.parent.mkdir(parents=True, exist_ok=True)
                factory(src, text)
                dst = td / "out" / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                res = generator.GenerateResult(output_root=td / "out")
                generator._apply_content(src, dst, src.suffix.lower(), pairs, opts, res)
                self.assertTrue(dst.exists(), name)
                self.assertGreater(res.replacements, 0, name)
                if name.endswith(".pdf"):
                    doc = pymupdf.open(dst)
                    self.assertIn("222", doc[0].get_text())
                    self.assertEqual(doc.metadata.get("title"), "编号222")
                    doc.close()
                elif name.endswith(".xlsx"):
                    self.assertEqual(openpyxl.load_workbook(dst).active["A1"].value, "编号222")
                elif name.endswith(".docx"):
                    self.assertIn("222", docx.Document(dst).paragraphs[0].text)

    def test_legacy_doc_rtf_content(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.doc"
            dst = Path(td) / "out.doc"
            src.write_bytes(r"{\rtf1\ansi\ansicpg936 编号111 测试}".encode("gbk"))
            res = generator.GenerateResult(output_root=Path(td))
            generator._apply_content(src, dst, ".doc", [("111", "222")], generator.Options(), res)
            self.assertEqual(res.replacements, 1)
            self.assertIn("编号222", dst.read_bytes().decode("gbk", errors="replace"))

    def test_pdf_direct(self):
        with tempfile.TemporaryDirectory() as td:
            src, dst = Path(td) / "s.pdf", Path(td) / "d.pdf"
            make_pdf(src, "甲方111与乙方111")
            n = pdf_engine.replace_pdf(src, dst, [("111", "222"), ("222", "333")])
            self.assertGreaterEqual(n, 2)
            doc = pymupdf.open(dst)
            self.assertIn("333", doc[0].get_text())
            self.assertNotIn("111", doc[0].get_text())
            doc.close()


class GenerationTests(unittest.TestCase):
    def test_folder_structure_and_schemes(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tpl = td / "模板库"
            (tpl / "子目录").mkdir(parents=True)
            (tpl / "空子目录").mkdir(parents=True)
            make_docx(tpl / "合同111.docx", "客户111签字")
            make_xlsx(tpl / "子目录" / "清单111.xlsx", "品名111")
            (tpl / "备注.txt").write_text("说明111", encoding="utf-8")

            rule_path = td / "规则.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名", "原内容", "替换为", "适用范围"])
            ws.append(["111替换为222", "111", "222", "两者"])
            ws.append(["111替换为333", "111", "333", "两者"])
            wb.save(rule_path)

            schemes, _ = parse_rules(rule_path)
            templates = generator.collect_templates([tpl])
            out = td / "output"
            res = generator.generate(templates, schemes, out)
            self.assertEqual(len(res.scheme_dirs), 2)
            self.assertEqual(res.scheme_dirs[0].name, "01_111替换为222")
            self.assertEqual(res.scheme_dirs[1].name, "02_111替换为333")
            self.assertEqual(len(res.errors), 0, res.errors)

            d1 = res.scheme_dirs[0]
            self.assertTrue((d1 / "合同222.docx").is_file())
            self.assertTrue((d1 / "子目录" / "清单222.xlsx").is_file())
            self.assertTrue((d1 / "空子目录").is_dir())
            self.assertTrue((d1 / "备注.txt").is_file())
            self.assertIn("客户222", docx.Document(d1 / "合同222.docx").paragraphs[0].text)
            self.assertEqual(openpyxl.load_workbook(d1 / "子目录" / "清单222.xlsx").active["A1"].value, "品名222")
            # 原始模板未被改动
            self.assertTrue((tpl / "合同111.docx").is_file())
            self.assertIn("客户111", docx.Document(tpl / "合同111.docx").paragraphs[0].text)

            d2 = res.scheme_dirs[1]
            self.assertTrue((d2 / "合同333.docx").is_file())
            self.assertIn("客户333", docx.Document(d2 / "合同333.docx").paragraphs[0].text)

            # 再次运行不覆盖，自动加序号
            res2 = generator.generate(templates, schemes, out)
            self.assertEqual(res2.scheme_dirs[0].name, "01_111替换为222_2")

    def test_multiple_loose_files_and_scope(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            f1 = td / "报告111.docx"
            f2 = td / "表111.xlsx"
            make_docx(f1, "主题111")
            make_xlsx(f2, "111")
            rule = Path(td) / "r.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "替换规则"
            ws.append(["方案名", "原内容", "替换为", "适用范围"])
            ws.append(["只改文件名", "111", "888", "文件名"])
            wb.save(rule)
            schemes, _ = parse_rules(rule)
            res = generator.generate(generator.collect_templates([f1, f2]), schemes, td / "out")
            self.assertEqual(len(res.errors), 0, res.errors)
            d = res.scheme_dirs[0]
            self.assertTrue((d / "报告888.docx").is_file())
            self.assertTrue((d / "表888.xlsx").is_file())
            self.assertIn("主题111", docx.Document(d / "报告888.docx").paragraphs[0].text)

    def test_multi_rules_per_scheme_and_multi_schemes(self):
        """用户场景：一个原文件，每套替换多条不同内容，生成多套各不相同的结果。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "合同_AAAA.docx"
            make_docx(src, "客户：AAAA；负责人：BBBB；编号：CCCC")

            rule_path = make_rule_template(td / "规则.xlsx")
            wb = openpyxl.load_workbook(rule_path)
            ws = wb["替换规则"]
            ws["D4"] = "CCCC"  # 在原模板预留列继续填第 3 处原文
            for r, vals in ((5, ("甲公司", "李四", "A001")),
                            (6, ("乙公司", "王五", "A002")),
                            (7, ("丙公司", "赵六", "A003"))):
                for c, v in enumerate(vals, 2):
                    ws.cell(row=r, column=c, value=v)
            wb.save(rule_path)
            wb.close()
            schemes, _ = parse_rules(rule_path)
            res = generator.generate(generator.collect_templates([src]), schemes, td / "output")
            self.assertEqual(len(res.errors), 0, res.errors)
            self.assertEqual([d.name for d in res.scheme_dirs],
                             ["01_模板1", "02_模板2", "03_模板3"])

            expected = [
                ("合同_甲公司.docx", "客户：甲公司；负责人：李四；编号：A001"),
                ("合同_乙公司.docx", "客户：乙公司；负责人：王五；编号：A002"),
                ("合同_丙公司.docx", "客户：丙公司；负责人：赵六；编号：A003"),
            ]
            for d, (fname, content) in zip(res.scheme_dirs, expected):
                out_file = d / fname
                self.assertTrue(out_file.is_file(), str(out_file))
                self.assertIn(content, docx.Document(out_file).paragraphs[0].text)
                self.assertEqual(docx.Document(out_file).tables[0].cell(0, 0).text, content)
            # 原模板未被改动
            self.assertIn("客户：AAAA；负责人：BBBB；编号：CCCC",
                          docx.Document(src).paragraphs[0].text)

    def test_date_serial_general_fallback_and_text_template(self):
        """WPS 把「2026年12月」存成 46357 且丢掉日期格式时仍能命中，模板预设文本格式。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "资料_AAAA.docx"
            make_docx(src, "编制日期：2026年12月")

            rule = make_rule_template(td / "规则.xlsx")
            wb = openpyxl.load_workbook(rule)
            ws = wb["替换规则"]
            self.assertEqual(ws["B4"].number_format, "@")
            self.assertEqual(ws["H20"].number_format, "@")
            ws["B4"] = 46357
            ws["B4"].number_format = "General"
            ws["B5"] = "99999"
            wb.save(rule)

            schemes, _ = parse_rules(rule)
            self.assertEqual(schemes[0].rules[0].old, "46357")
            self.assertIn("2026年12月", schemes[0].rules[0].old_aliases)
            res = generator.generate(generator.collect_templates([src]), schemes, td / "output")
            self.assertEqual(res.errors, [])
            out = res.scheme_dirs[0] / "资料_AAAA.docx"
            self.assertTrue(out.is_file())
            self.assertIn("编制日期：99999", docx.Document(out).paragraphs[0].text)

    def test_excel_float_noise_and_display_number(self):
        """WPS 把 27.858371 存成 27.858371000000002 时仍能命中，长数字按文本保真。"""
        import zipfile

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tpl = td / "资料_AAAA.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws["A1"] = 27.858371000000002
            ws["A2"] = 46357
            ws["A2"].number_format = 'yyyy"年"m"月"'
            wb.save(tpl)
            # 直接把 A1 底层写成浮点尾差形式（openpyxl 会自行压缩）
            with zipfile.ZipFile(tpl) as z:
                parts = {n: z.read(n) for n in z.namelist()}
            sheet = parts["xl/worksheets/sheet1.xml"].decode("utf-8")
            import re
            sheet = re.sub(r'(<c r="A1"[^>]*><v>)[^<]*(</v>)',
                           r'\g<1>27.858371000000002\g<2>', sheet)
            parts["xl/worksheets/sheet1.xml"] = sheet.encode("utf-8")
            with zipfile.ZipFile(tpl, "w", zipfile.ZIP_DEFLATED) as z:
                for n, data in parts.items():
                    z.writestr(n, data)

            rule = make_rule_template(td / "规则.xlsx")
            wb = openpyxl.load_workbook(rule)
            ws = wb["替换规则"]
            ws["B4"] = "27.858371"
            ws["C4"] = "2026年12月"
            ws["B5"] = "好好干哈哈3443443"
            ws["C5"] = "330322908000000000"
            wb.save(rule)
            schemes, _ = parse_rules(rule)

            res = generator.generate(generator.collect_templates([tpl]), schemes, td / "output")
            self.assertEqual(res.errors, [])
            out = res.scheme_dirs[0] / "资料_AAAA.xlsx"
            with zipfile.ZipFile(out) as z:
                xml = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("好好干哈哈3443443", xml)
            self.assertIn('t="inlineStr"><is><t>330322908000000000</t></is>', xml)
            self.assertEqual(list(openpyxl.load_workbook(out).worksheets)[0]["A2"].value,
                             "330322908000000000")
            self.assertNotIn("27.858371000000002", xml)
            self.assertNotIn("<v>46357</v>", xml)
            # 原模板未被改动
            with zipfile.ZipFile(tpl) as z:
                self.assertIn("27.858371000000002",
                              z.read("xl/worksheets/sheet1.xml").decode("utf-8"))

    def test_space_replacement_not_stripped(self):
        """用户填一个空格是要把原文替换成空格（清空文字），不能被当成空单元格跳过。"""
        import zipfile

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            old_text = "电池各类线缆连接正确，电源线、接地线连接方式一致"
            src_docx = td / "资料_AAAA.docx"
            make_docx(src_docx, old_text)
            src_xlsx = td / "清单_AAAA.xlsx"
            wb0 = openpyxl.Workbook()
            wb0.active["A1"] = old_text
            wb0.save(src_xlsx)

            rule = make_rule_template(td / "规则.xlsx")
            wb = openpyxl.load_workbook(rule)
            ws = wb["替换规则"]
            ws["B4"] = old_text
            ws["B5"] = " "
            wb.save(rule)
            schemes, _ = parse_rules(rule)
            self.assertEqual(len(schemes), 1)
            self.assertEqual(schemes[0].rules[0].new, " ")

            res = generator.generate(generator.collect_templates([src_docx, src_xlsx]),
                                     schemes, td / "output")
            self.assertEqual(res.errors, [])
            out_docx = res.scheme_dirs[0] / "资料_AAAA.docx"
            out_xlsx = res.scheme_dirs[0] / "清单_AAAA.xlsx"
            self.assertEqual(docx.Document(out_docx).paragraphs[0].text, " ")
            with zipfile.ZipFile(out_docx) as z:
                self.assertIn('xml:space="preserve"',
                              z.read("word/document.xml").decode("utf-8"))
            with zipfile.ZipFile(out_xlsx) as z:
                xml = "".join(z.read(n).decode("utf-8")
                              for n in z.namelist() if n.endswith(".xml"))
            self.assertNotIn(old_text, xml)
            self.assertIn('<t xml:space="preserve"> </t>', xml)

    def test_cross_run_spans_recomputed_after_xml_space(self):
        """单节点替换插入 xml:space 后，后续段落的跨 run 原文仍须命中。"""
        s = "<w:p><w:t>甲</w:t></w:p><w:p><w:t>电</w:t><w:t>池</w:t></w:p>"
        ctx = doc_engine.Context([("甲", " 新"), ("电池", "电瓶")], case_sensitive=True)
        out = doc_engine._process_text_nodes(s, ctx, block_kind="p")
        self.assertIn("电瓶", ctx.restore(out, escape=False))
        self.assertNotIn("<w:t>电</w:t><w:t>池</w:t>", out)

    def test_cancel_and_item_progress(self):
        """取消生成应保留已完成结果，并按文件粒度回调进度。"""
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tpl = td / "模板"
            tpl.mkdir()
            for name in ("a_AAAA.docx", "b_AAAA.docx", "c_AAAA.docx"):
                make_docx(tpl / name, "客户：AAAA")
            schemes = [Scheme(1, "模板1", "01_模板1", [Rule("AAAA", "甲公司")])]
            ticks = []
            res = generator.generate(
                generator.collect_templates([tpl]), schemes, td / "output",
                cancel=lambda: len(ticks) >= 2,
                item_progress=lambda c, t, n: ticks.append((c, t, n)),
            )
            self.assertEqual(len(ticks), 2)
            self.assertEqual(ticks[0][1], 3)
            self.assertTrue(any("已按用户要求取消" in w for w in res.warnings))
            self.assertEqual(res.files_written, 2)

    def test_name_rules_guard_empty_old(self):
        """空原文规则不得导致死循环或插入字符。"""
        self.assertEqual(
            generator.apply_name_rules("合同AAAA",
                                       [Rule("", "X"), Rule("AAAA", "甲公司")]),
            "合同甲公司",
        )
        self.assertEqual(
            generator.apply_name_rules("合同AAAA", [Rule("", "X")], case_sensitive=False),
            "合同AAAA",
        )

    def test_worddoc_uses_doc_engine_in_bundle(self):
        """打包后不存在 core 模块，worddoc 降级链路必须指向 doc_engine。"""
        import worddoc
        src = Path(worddoc.__file__).read_text(encoding="utf-8")
        self.assertIn("import doc_engine as core", src)

    def test_custom_folder_naming(self):
        """自定义输出文件夹命名：占位符、起始序号、补零位数与日期。"""
        self.assertEqual(generator.format_folder_name("{序号}_{方案名}", 3, "甲公司"), "03_甲公司")
        self.assertEqual(generator.format_folder_name("{序号:3}_{方案名}", 3, "甲公司"), "003_甲公司")
        self.assertEqual(generator.format_folder_name("{日期:-}_{序号}_{方案名}", 1, "乙/公司",
                                                     date="20261227"), "2026-12-27_01_乙_公司")
        self.assertEqual(generator.format_folder_name("{方案名}", 1, "  "), "01")

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tpl = td / "tpl"
            tpl.mkdir()
            make_docx(tpl / "AAAA-资料.docx", "客户：AAAA；日期：2026年12月")
            schemes = [
                Scheme(1, "甲公司", "01_甲公司", [Rule("AAAA", "甲公司")]),
                Scheme(2, "乙公司", "02_乙公司", [Rule("AAAA", "乙公司")]),
            ]
            opts = generator.Options(
                naming=generator.FolderNaming("{日期:-}_{序号:3}_{方案名}", 5, "20261227")
            )
            res = generator.generate(
                generator.collect_templates([tpl]), schemes, td / "output", opts
            )
            self.assertEqual([d.name for d in res.scheme_dirs],
                             ["2026-12-27_005_甲公司", "2026-12-27_006_乙公司"])

    def test_inspector_scan_and_fill_header(self):
        """模板原文体检扫出候选并一键写入规则表第 4 行（文本格式）。"""
        import inspector
        from rules import fill_header_with_candidates

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            tpl = td / "tpl"
            tpl.mkdir()
            make_docx(tpl / "AAAA-资料.docx", "客户：AAAA；编制日期：2026年12月")
            wb = openpyxl.Workbook()
            ws = wb.active
            ws["A1"] = 27.858371000000002
            ws["B1"] = 46357
            ws["B1"].number_format = 'yyyy"年"m"月"'
            wb.save(tpl / "BBBB-表.xlsx")
            wb.close()

            cands = inspector.scan_templates(generator.collect_templates([tpl]))
            texts = {c.text: c for c in cands}
            for key in ("2026年12月", "27.858371", "AAAA", "BBBB"):
                self.assertIn(key, texts, f"未扫出候选：{key}")
            self.assertEqual(texts["27.858371"].count, 1)

            rule = make_rule_template(td / "规则.xlsx")
            chosen = ["客户：AAAA；编制日期：2026年12月", "2026年12月", "27.858371", "编制日期"]
            written = fill_header_with_candidates(rule, chosen)
            self.assertEqual(written, 4)
            ws = openpyxl.load_workbook(rule)["替换规则"]
            headers = [ws.cell(4, c).value for c in range(2, 12)]
            for t in chosen:
                self.assertIn(t, headers)
                col = headers.index(t) + 2
                self.assertEqual(ws.cell(4, col).number_format, "@")
                self.assertEqual(ws.cell(5, col).number_format, "@")
            # 再写入 6 条，超出预留列时自动在「适用范围」前插入新列
            extra = [f"新增原文{i}" for i in range(6)]
            self.assertEqual(fill_header_with_candidates(rule, extra), 6)
            ws = openpyxl.load_workbook(rule)["替换规则"]
            all_headers = [ws.cell(4, c).value for c in range(2, 20)]
            for t in extra:
                self.assertIn(t, all_headers)
                col = all_headers.index(t) + 2
                self.assertEqual(ws.cell(4, col).number_format, "@")
            self.assertEqual(ws.cell(4, 12).value, "适用范围（选填）")
            with self.assertRaises(RuleError):  # 交叉格空的行仍自动跳过
                parse_rules(rule)


if __name__ == "__main__":
    unittest.main()
