from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import FUNCTIONS, discover_inputs, parse_page_range, parse_rect, safe_filename
import pdf_tools


class CoreTests(unittest.TestCase):
    def test_function_count(self):
        self.assertEqual(len(FUNCTIONS), 16)
        self.assertEqual(len({item.key for item in FUNCTIONS}), 16)

    def test_safe_filename(self):
        self.assertEqual(safe_filename('a/b\\c:d?e'), 'a_b_c_d_e')
        self.assertEqual(safe_filename('   '), 'output')

    def test_parse_page_range(self):
        self.assertEqual(parse_page_range('', 5), [0, 1, 2, 3, 4])
        self.assertEqual(parse_page_range('1-3,5', 5), [0, 1, 2, 4])
        self.assertEqual(parse_page_range('4-', 6), [3, 4, 5])

    def test_parse_rect(self):
        self.assertEqual(parse_rect('10,20,5,8'), (5.0, 8.0, 10.0, 20.0))
        with self.assertRaises(ValueError):
            parse_rect('1,2,3')

    def test_discover_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'a.pdf').write_bytes(b'%PDF-1.4')
            (root / 'b.docx').write_bytes(b'x')
            (root / 'c.txt').write_text('ignore', encoding='utf-8')
            found = discover_inputs([str(root)])
            names = {p.name for p in found}
            self.assertEqual(names, {'a.pdf', 'b.docx'})


class ToolTests(unittest.TestCase):
    @unittest.skipIf(pdf_tools.fitz is None or pdf_tools.Image is None,
                     '需要 PyMuPDF 与 Pillow')
    def test_images_to_pdf(self):
        try:
            from PIL import Image
        except ImportError:  # pragma: no cover
            self.skipTest('需要 Pillow')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img1 = root / '1.png'
            img2 = root / '2.png'
            Image.new('RGB', (40, 30), 'white').save(img1)
            Image.new('RGB', (40, 30), 'black').save(img2)
            out = root / 'out.pdf'
            pdf_tools.images_to_pdf([img1, img2], out)
            self.assertTrue(out.exists())
            self.assertTrue(out.read_bytes().startswith(b'%PDF'))


if __name__ == '__main__':
    unittest.main()
