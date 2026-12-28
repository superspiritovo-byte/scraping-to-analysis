"""检查已由 Excel 原生重算的交付文件，不连接 MySQL、不改动工作簿。"""
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
FILE = BASE / 'outputs/resume-evidence/商品数据分析.xlsx'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


@unittest.skipUnless(FILE.exists(), '先生成 Excel 交付文件')
class ExcelReportTests(unittest.TestCase):
    def test_native_pivots_and_cached_formulas(self):
        with zipfile.ZipFile(FILE) as book:
            pivots = [n for n in book.namelist() if n.startswith('xl/pivotTables/pivotTable') and n.endswith('.xml')]
            self.assertEqual(len(pivots), 2)
            for part in pivots:
                tree = ET.fromstring(book.read(part))
                self.assertIsNotNone(tree.find('m:dataFields', NS))
            sheet = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
            cells = {c.attrib['r']: c for c in sheet.findall('.//m:c', NS)}
            self.assertEqual(float(cells['A6'].find('m:v', NS).text), 50)
            self.assertAlmostEqual(float(cells['B6'].find('m:v', NS).text), 5161.351)
            self.assertAlmostEqual(float(cells['C6'].find('m:v', NS).text), 4063.5)
            self.assertIsNotNone(cells['B6'].find('m:f', NS))
            self.assertEqual(sum(float(cells[f'B{r}'].find('m:v', NS).text) for r in range(10,14)), 50)
            for part in book.namelist():
                if part.startswith('xl/worksheets/sheet') and part.endswith('.xml'):
                    errors = ET.fromstring(book.read(part)).findall('.//m:c[@t="e"]', NS)
                    self.assertEqual(errors, [], part)

    def test_source_and_clean_data_remain_distinct(self):
        with zipfile.ZipFile(FILE) as book:
            raw = ET.fromstring(book.read('xl/worksheets/sheet4.xml'))
            clean = ET.fromstring(book.read('xl/worksheets/sheet3.xml'))
            self.assertEqual(len(raw.findall('.//m:c[@r="C6"]/m:f', NS)), 0)
            self.assertEqual(len(clean.findall('.//m:c[@r="D6"]/m:f', NS)), 1)


if __name__ == '__main__':
    unittest.main()
