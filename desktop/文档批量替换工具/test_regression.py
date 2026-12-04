# -*- coding: utf-8 -*-
"""回归测试：原版会踩的坑，修复版必须全部通过。"""
import datetime
import importlib.util
import pathlib
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, '_orig')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


core = load('core_fixed', os.path.join(HERE, 'core.py'))
orig = load('core_orig', os.path.join(ORIG, 'core.py'))
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def doc_bytes(body, head=HEAD):
    return (head + '<w:document xmlns:w="%s"><w:body>%s</w:body></w:document>'
            % (W, body)).encode('utf-8')


def make_docx(path, extra=None):
    doc = ('<w:p><w:r><w:t>合同 &amp; 附件</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>AA</w:t></w:r><w:r><w:t>AA</w:t></w:r>'
           '<w:r><w:t xml:space="preserve"> 与 </w:t></w:r><w:r><w:t>1111</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>BOX</w:t></w:r><w:txbxContent><w:p>'
           '<w:r><w:t>框内AAAA保留</w:t></w:r></w:p></w:txbxContent></w:p>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')
        z.writestr('word/document.xml', doc_bytes(doc))
        for k, v in (extra or {}).items():
            z.writestr(k, v)


def make_xlsx(path):
    styles = ('<?xml version="1.0"?><styleSheet><numFmts count="1">'
              '<numFmt numFmtId="164" formatCode="yyyy&quot;年&quot;mm&quot;月&quot;dd&quot;日&quot;"/>'
              '</numFmts><cellXfs count="2">'
              '<xf numFmtId="0"/><xf numFmtId="164"/></cellXfs></styleSheet>')
    sheet = ('<?xml version="1.0"?><worksheet><sheetData><row r="1">'
             '<c r="A1"><v>1111</v></c><c r="B1"><v>11110</v></c>'
             '<c r="C1" s="1"><v>46249</v></c>'
             '<c r="D1" t="inlineStr"><is><t>AAAA</t></is></c>'
             '<c r="E1"><f>SUM(A1:B1)</f><v>12221</v></c>'
             '</row></sheetData></worksheet>')
    wb = ('<?xml version="1.0"?><workbook '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          '<sheet name="AAAA报表" sheetId="1" r:id="rId1"/></sheets></workbook>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')
        z.writestr('xl/styles.xml', styles)
        z.writestr('xl/workbook.xml', wb)
        z.writestr('xl/worksheets/sheet1.xml', sheet)


class TestFixed(unittest.TestCase):
    def test_01_ampersand_node_not_abandoned(self):
        """P0：文本节点含 &amp; 时整份放弃替换 + 计数虚报"""
        x = doc_bytes('<w:p><w:r><w:t>合同 &amp; 附件</w:t></w:r></w:p>')
        c = core.Context([('合同', '协议')])
        out, n = core.process_xml(x, c)
        self.assertIn('协议 &amp; 附件'.encode(), out)
        self.assertEqual(n, 1)
        self.assertEqual(c.total, 1)
        # 原版：不改、计数虚报
        co = orig.Context([('合同', '协议')])
        oo, no = orig.process_xml(x, co)
        self.assertEqual(oo, x)
        self.assertEqual(co.total, 1, '原版应当虚报计数，用于回归对照')

    def test_02_placeholder_not_eaten_by_digit_rules(self):
        """P0：占位符含数字被后续规则命中"""
        c = core.Context([('A', 'X'), ('0', 'Z')])
        t, n = c.apply('A0')
        self.assertEqual(c.restore(t, escape=False), 'XZ')
        self.assertEqual(n, 2)
        co = orig.Context([('A', 'X'), ('0', 'Z')])
        to, no = co.apply('A0')
        self.assertNotEqual(co.restore(to, escape=False), 'XZ')  # 原版确实是坏的
        self.assertEqual(no, 3)

    def test_03_cross_run_chain(self):
        x = doc_bytes('<w:p><w:r><w:t>A</w:t></w:r><w:r><w:t>0</w:t></w:r></w:p>')
        out, n = core.process_xml(x, core.Context([('A', 'X'), ('0', 'Z')]))
        self.assertIn(b'>X<', out)
        self.assertIn(b'>Z<', out)
        self.assertEqual(n, 2)

    def test_04_excel_date_format(self):
        dt = datetime.datetime(2026, 8, 15, 14, 37, 9)
        self.assertEqual(core._format_excel_date(dt, 'h:mm'), '14:37')
        self.assertEqual(core._format_excel_date(dt, 'h:mm AM/PM'), '2:37 PM')
        self.assertEqual(core._format_excel_date(dt, 'yyyy"年"mm"月"dd"日"'),
                         '2026年08月15日')
        self.assertEqual(orig._format_excel_date(dt, 'h:mm'), '14:08')  # 原版错

    def test_05_date_systems(self):
        self.assertEqual(core._serial_to_datetime('1'), datetime.datetime(1900, 1, 1))
        self.assertIsNone(core._serial_to_datetime('60'))
        self.assertEqual(core._serial_to_datetime('0', True), datetime.datetime(1904, 1, 1))
        self.assertEqual(orig._serial_to_datetime('1'), datetime.datetime(1899, 12, 31))

    def test_06_nested_paragraph(self):
        s = ('<w:p><w:r><w:t>AAA</w:t></w:r><w:txbxContent>'
             '<w:p><w:r><w:t>BBB</w:t></w:r></w:p></w:txbxContent>'
             '<w:r><w:t>CCC</w:t></w:r></w:p>')
        spans = core._p_block_spans(s)
        self.assertEqual(len(spans), 1)
        self.assertIn('CCC', s[spans[0][0]:spans[0][1]])
        m = list(orig.P_BLOCK_RE.finditer(s))
        self.assertNotIn('CCC', m[0].group(0))  # 原版被截断

    def test_07_part_coverage(self):
        self.assertTrue(core._should_process_part('xl/workbook.xml'))
        self.assertTrue(core._should_process_part('docProps/custom.xml'))
        self.assertTrue(core._should_process_part('customXml/item1.xml'))
        self.assertFalse(core._should_process_part('xl/styles.xml'))
        self.assertFalse(core._should_process_part('word/_rels/document.xml.rels'))
        self.assertFalse(core._should_process_part('word/media/image1.png'))
        self.assertFalse(orig.OOXML_PART_RE.search('/xl/workbook.xml'))

    def test_08_binary_not_corrupted(self):
        blob = bytes(range(256)) * 4
        p, n, _ = core.patch_binary(blob, core.Context([('AB', 'XX')]))
        self.assertEqual(n, 0)
        self.assertEqual(p, blob)
        _, no, _ = orig.patch_binary(blob, orig.Context([('AB', 'XX')]))
        self.assertGreater(no, 0)  # 原版确实误伤

    def test_09_filename_sanitized(self):
        t, _ = core.apply_to_name('AAAA', core.Context([('AAAA', 'A*B?C')]))
        self.assertNotIn('*', t)
        self.assertNotIn('?', t)
        to, _ = orig.apply_to_name('AAAA', orig.Context([('AAAA', 'A*B?C')]))
        self.assertIn('*', to)

    def test_10_decl_encoding(self):
        d = '<?xml version="1.0" encoding="GBK" standalone="yes"?>'
        x = doc_bytes('<w:p><w:r><w:t>AAA</w:t></w:r></w:p>', d)
        out, _ = core.process_xml(x, core.Context([('AAA', 'BBB')]))
        self.assertIn(b'encoding="utf-8"', out)
        self.assertIn(b'BBB', out)

    def test_11_end_to_end_docx(self):
        tmp = tempfile.mkdtemp(prefix='reg_')
        p = os.path.join(tmp, 'a.docx')
        make_docx(p)
        rules = [('AAAA', '甲'), ('1111', '9999'), ('合同', '协议')]
        n, dst, note = core.process_file(p, rules)
        with zipfile.ZipFile(dst) as z:
            t = z.read('word/document.xml').decode('utf-8')
        ET.fromstring(t)                                  # XML 必须合法
        self.assertIn('协议 &amp; 附件', t)
        self.assertIn('甲', t)
        self.assertIn('9999', t)
        self.assertIn('框内', t)                          # 文本框内容未被吞
        self.assertNotIn('\ue000', t)                     # 无占位符残留
        self.assertEqual(n, 4, '合同/AAAA(跨run)/1111/框内AAAA = 4 处')
        # 原版：整份不替换，且计数虚报
        p2 = os.path.join(tmp, 'b.docx'); make_docx(p2)
        no, dsto, _ = orig.process_file(p2, rules)
        with zipfile.ZipFile(dsto) as z:
            to = z.read('word/document.xml').decode('utf-8')
        self.assertNotIn('协议', to)
        self.assertGreater(no, 0)

    def test_12_end_to_end_xlsx(self):
        tmp = tempfile.mkdtemp(prefix='reg_')
        p = os.path.join(tmp, 'b.xlsx')
        make_xlsx(p)
        rules = [('1111', '9999'), ('AAAA', '甲'), ('AAAA报表', '甲报表')]
        n, dst, note = core.process_file(p, rules)
        with zipfile.ZipFile(dst) as z:
            sheet = z.read('xl/worksheets/sheet1.xml').decode('utf-8')
            wb = z.read('xl/workbook.xml').decode('utf-8')
            styles = z.read('xl/styles.xml').decode('utf-8')
        for x in (sheet, wb, styles):
            ET.fromstring(x)
        self.assertIn('9999', sheet)
        self.assertIn('11110', sheet, '11110 不得被 1111 误伤')
        self.assertIn('<f>SUM(A1:B1)</f>', sheet, '公式单元格不得改动')
        self.assertIn('甲', wb, '工作表名应被替换')
        self.assertNotIn('AAAA报表', wb)
        self.assertIn('formatCode="yyyy', styles, 'styles.xml 不得被改')
        self.assertEqual(n, 3, '1111 / inlineStr AAAA / 工作表名 = 3 处')

    def test_12b_number_exact_match(self):
        """1111 不得把 11110 改成 99990"""
        c = core.Context([('1111', '9999')])
        t, n = c.apply_exact('11110')
        self.assertEqual(n, 0)
        self.assertEqual(t, '11110')
        t2, n2 = c.apply_exact('1111')
        self.assertEqual(n2, 1)
        self.assertEqual(c.restore(t2, escape=False), '9999')
        co = orig.Context([('1111', '9999')])
        self.assertEqual(co.apply('11110')[0].replace('\ue0000\ue001', '9999'), '99990')

    def test_12c_case_sensitive_switch(self):
        """新增：区分大小写开关"""
        tmp = tempfile.mkdtemp(prefix='reg_')
        try:
            p = os.path.join(tmp, 'c.docx')
            make_docx(p)
            # 默认（不区分）：小写规则也能命中大写
            n1, dst1, _ = core.process_file(p, [('aaaa', 'X')], case_sensitive=False)
            with zipfile.ZipFile(dst1) as z:
                t1 = z.read('word/document.xml').decode('utf-8')
            self.assertGreater(n1, 0)
            self.assertIn('X', t1)
            # 严格区分：小写规则不该命中大写 AAAA
            p2 = os.path.join(tmp, 'd.docx'); make_docx(p2)
            n2, dst2, _ = core.process_file(p2, [('aaaa', 'X')], case_sensitive=True)
            self.assertEqual(n2, 0)
        finally:
            import shutil; shutil.rmtree(tmp, ignore_errors=True)

    def test_12d_undo_inplace_byte_exact(self):
        """新增：原地替换 -> 撤销，字节级完全一致"""
        import shutil
        tmp = tempfile.mkdtemp(prefix='reg_undo_')
        real_base, real_manifest = core.UNDO_BASE, core.UNDO_MANIFEST
        core.UNDO_BASE, core.UNDO_MANIFEST = tmp, os.path.join(tmp, 'undo.json')
        try:
            p = os.path.join(tmp, 'u.docx'); make_docx(p)
            before = pathlib.Path(p).read_bytes()
            sess = core.UndoSession('inplace', 1)
            bk = sess.backup(p)
            _n, dst, _ = core.process_file(p, [('AAAA', 'BBBB'), ('合同', '协议')])
            self.assertNotEqual(pathlib.Path(p).read_bytes(), before)
            sess.add(p, bk, [dst] if os.path.abspath(dst) != os.path.abspath(p) else [],
                     'inplace')
            sess.commit()
            self.assertTrue(core.has_undo())
            ok, fail, msgs = core.undo_last()
            self.assertEqual((ok, fail), (1, 0), str(msgs))
            self.assertEqual(pathlib.Path(p).read_bytes(), before, '必须字节级还原')
            self.assertFalse(core.has_undo())
        finally:
            core.UNDO_BASE, core.UNDO_MANIFEST = real_base, real_manifest
            shutil.rmtree(tmp, ignore_errors=True)

    def test_12e_undo_saveas_only_removes_products(self):
        """新增：另存撤销只删本次产物，原文件与非本次文件都不动"""
        import shutil
        tmp = tempfile.mkdtemp(prefix='reg_undo_')
        real_base, real_manifest = core.UNDO_BASE, core.UNDO_MANIFEST
        core.UNDO_BASE, core.UNDO_MANIFEST = tmp, os.path.join(tmp, 'undo.json')
        try:
            src = os.path.join(tmp, 'src.docx'); make_docx(src)
            before = pathlib.Path(src).read_bytes()
            outs = os.path.join(tmp, 'out'); os.makedirs(outs)
            untouched = os.path.join(outs, '我自己放的文件.txt')
            pathlib.Path(untouched).write_text('别删我', encoding='utf-8')
            sess = core.UndoSession('saveas', 1)
            _n, dst, _ = core.process_file(src, [('AAAA', 'BBBB')],
                                           save_as=True, output_dir=outs)
            self.assertNotEqual(os.path.abspath(dst), os.path.abspath(src))
            self.assertEqual(pathlib.Path(src).read_bytes(), before, '另存时源件本就不动')
            sess.add(src, '', [dst], 'saveas'); sess.commit()
            ok, fail, msgs = core.undo_last()
            self.assertEqual((ok, fail), (1, 0), str(msgs))
            self.assertFalse(os.path.exists(dst), '本次产物应被移除')
            self.assertTrue(os.path.exists(untouched), '非本次文件绝不能删')
            self.assertEqual(pathlib.Path(src).read_bytes(), before)
        finally:
            core.UNDO_BASE, core.UNDO_MANIFEST = real_base, real_manifest
            shutil.rmtree(tmp, ignore_errors=True)

    def test_12f_undo_multi_step(self):
        """新增：连续两次运行可逐步回退，且第 10 步上限生效"""
        import shutil
        tmp = tempfile.mkdtemp(prefix='reg_undo_')
        real_base, real_manifest = core.UNDO_BASE, core.UNDO_MANIFEST
        core.UNDO_BASE, core.UNDO_MANIFEST = tmp, os.path.join(tmp, 'undo.json')
        try:
            p = os.path.join(tmp, 'm.docx'); make_docx(p)
            original = pathlib.Path(p).read_bytes()
            for tag in ('甲', '乙'):
                sess = core.UndoSession('inplace', 1)
                bk = sess.backup(p)
                _n, dst, _ = core.process_file(p, [('合同', tag)])
                sess.add(p, bk, [], 'inplace'); sess.commit()
            self.assertEqual(core.undo_depth(), 2)
            self.assertIn('1 个文件', core.undo_summary())
            core.undo_last()
            self.assertEqual(core.undo_depth(), 1, '只弹最近一步')
            self.assertNotEqual(pathlib.Path(p).read_bytes(), original, '此时应仍是第一次的结果')
            core.undo_last()
            self.assertEqual(pathlib.Path(p).read_bytes(), original, '第二次撤销回到最初')
            self.assertEqual(core.undo_depth(), 0)
        finally:
            core.UNDO_BASE, core.UNDO_MANIFEST = real_base, real_manifest
            shutil.rmtree(tmp, ignore_errors=True)

    def test_12g_undo_failure_keeps_record(self):
        """新增：还原失败时记录保留，可重试（对应 WPS 占用场景）"""
        import shutil
        tmp = tempfile.mkdtemp(prefix='reg_undo_')
        real_base, real_manifest = core.UNDO_BASE, core.UNDO_MANIFEST
        core.UNDO_BASE, core.UNDO_MANIFEST = tmp, os.path.join(tmp, 'undo.json')
        try:
            p = os.path.join(tmp, 'f.docx'); make_docx(p)
            before = pathlib.Path(p).read_bytes()
            sess = core.UndoSession('inplace', 1)
            bk = sess.backup(p)
            _n, dst, _ = core.process_file(p, [('合同', '协议')])
            sess.add(p, bk, [], 'inplace'); sess.commit()
            os.remove(bk)                       # 模拟备份丢失 / 占用导致写不回
            ok, fail, msgs = core.undo_last()
            self.assertEqual((ok, fail), (0, 1))
            self.assertTrue(core.has_undo(), '失败时记录必须保留')
            self.assertTrue(any('保留' in m for m in msgs))
            # 恢复备份后重试即可成功
            orig_saved = os.path.join(tmp, 'orig.bin')
            pathlib.Path(orig_saved).write_bytes(before)
            shutil.copy2(orig_saved, bk)        # 模拟「占用解除、备份可用」
            ok2, fail2, _ = core.undo_last()
            self.assertEqual(fail2, 0)
            self.assertEqual(pathlib.Path(p).read_bytes(), before, '重试后应真正还原')
        finally:
            core.UNDO_BASE, core.UNDO_MANIFEST = real_base, real_manifest
            shutil.rmtree(tmp, ignore_errors=True)

    def test_12h_undo_max_steps(self):
        """新增：撤销栈上限 10，不无限占磁盘"""
        import shutil
        tmp = tempfile.mkdtemp(prefix='reg_undo_')
        real_base, real_manifest = core.UNDO_BASE, core.UNDO_MANIFEST
        core.UNDO_BASE, core.UNDO_MANIFEST = tmp, os.path.join(tmp, 'undo.json')
        try:
            p = os.path.join(tmp, 'k.docx'); make_docx(p)
            for i in range(13):
                sess = core.UndoSession('inplace', 1)
                bk = sess.backup(p)
                _n, dst, _ = core.process_file(p, [('合同', 'X%d' % i)])
                sess.add(p, bk, [], 'inplace'); sess.commit()
            self.assertEqual(core.undo_depth(), 10)
            self.assertLessEqual(len([d for d in os.listdir(tmp)
                                      if d.startswith('run_')]), 10)
        finally:
            core.UNDO_BASE, core.UNDO_MANIFEST = real_base, real_manifest
            shutil.rmtree(tmp, ignore_errors=True)

    def test_13_no_change_no_false_count(self):
        x = doc_bytes('<w:p><w:r><w:t>AAAA</w:t></w:r></w:p>')
        c = core.Context([('AAAA', 'AAAA')])
        out, n = core.process_xml(x, c)
        self.assertEqual(n, 0)
        self.assertEqual(c.total, 0)

    def test_14_selftest(self):
        lines, ok = core.selftest()
        self.assertTrue(ok, '\n'.join(l for l in lines if l.startswith('FAIL')))
        self.assertGreaterEqual(len(lines), 20)


if __name__ == '__main__':
    unittest.main(verbosity=2)
