"""Word and Excel files as a page in the browser."""
import base64
import re
import unittest
import zipfile
from html import unescape
from unittest.mock import patch

import openpyxl
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.chart import BarChart, LineChart, PieChart, RadarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill

from finch.files import show
from tests import test_office
from finch.assistant import Refused

LETTER, COSTS = test_office.LETTER, test_office.COSTS
DOT = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')


def words(html):
    """What a reader sees, one piece per line."""
    html = re.sub(r'<(style|title)\b.*?</\1>', '', html, flags=re.S)
    return [t for t in (unescape(re.sub('<[^>]+>', '', line)).strip() for line in re.sub(r'(</?(?:p|td|th|tr|h\d|div|li|text|section|figcaption)\b[^>]*>)', r'\n\1', html).split('\n')) if t]


class Show(test_office.Office):
    def page(self, name):
        html = show.page(self.trip / name)
        self.assertIn("default-src 'none'", html)               # nothing in the file can run or load something
        self.assertNotRegex(html, r'(?i)<script|javascript:| on\w+=|src="http')
        return html

    def test_a_sheet_looks_like_the_file(self):
        def change(sheet):
            sheet['C2'].number_format = '#,##0.00'
            sheet['A1'].font = Font(bold=True, color='FFFF0000')
            sheet['B2'].fill = PatternFill('solid', fgColor='FFFFFF00')
            sheet['B3'].alignment = Alignment(horizontal='center')
            sheet['B4'] = CellRichText('<b>Tea</b> & ', TextBlock(InlineFont(b=True), '"sugar"'))
            sheet['H1'] = 1.5e300
            sheet['G1'] = '=IF(E5>1000,"much","little")'
            sheet['G2'] = '=HYPERLINK("https://example.com/", "a page")'
            sheet.merge_cells('A7:C8')
            sheet['A7'] = 'Paid by Maya'
            sheet.row_dimensions[3].hidden = True
        self.costs(change)
        html = self.page('costs.xlsx')
        seen = words(html)
        for text in ('Costs', '1,450.00', '<b>Tea</b> & "sugar"', '1450', 'much', 'Paid by Maya', '01/12/2026'):
            self.assertIn(text, seen)
        self.assertNotIn('Milk', seen)
        self.assertRegex(html, r'colspan="3"[^>]*rowspan="2"|rowspan="2"[^>]*colspan="3"')
        self.assertRegex(html, r'<td[^>]*style="[^"]*font-weight:bold[^"]*color:#FF0000|<td[^>]*style="[^"]*color:#FF0000[^"]*font-weight:bold')
        self.assertRegex(html, r'background:#FFFF00[^>]*>Rice')
        self.assertRegex(html, r'title="=SUM\(E2:E4\)"')

    def test_a_result_that_finch_does_not_know_is_not_hidden(self):
        self.costs(lambda sheet: sheet.__setitem__('G1', '=CUBEVALUE("a","b")'))
        self.assertRegex(self.page('costs.xlsx'), r'<td[^>]*title="[^"]*CUBEVALUE[^"]*"[^>]*>\?')

    def chart(self, *charts):
        book = openpyxl.Workbook()
        sheet = book.active
        for row in (['Month', 'Rent', 'Food'], ['Jan', 900, 300], ['Feb', 900, -50], ['Mar', '=B3+100', None]):
            sheet.append(row)
        for kind in charts:
            c = kind()
            c.title = f'{kind.__name__} & more'
            c.add_data(Reference(sheet, min_col=2, max_col=2 if kind is PieChart else 3, min_row=1, max_row=4), titles_from_data=True)
            c.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=4))
            sheet.add_chart(c, 'E2')
        book.save(self.trip / 'chart.xlsx')
        return self.page('chart.xlsx')

    def test_charts_are_drawn_from_the_numbers_in_the_sheet(self):
        html = self.chart(BarChart, LineChart, PieChart)
        figures = re.findall(r'<figure.*?</figure>', html, re.S)
        self.assertEqual(len(figures), 3)
        bars, line, pie = figures
        self.assertIn('BarChart &amp; more', bars)
        self.assertEqual(len(re.findall('<path class="s[12] mark', bars)), 5)                 # no column where no number is
        for text in ('Mar, Rent: 1000', 'Feb, Food: -50'):                                    # also the result of a formula
            self.assertIn(f'<title>{text}</title>', bars)
        self.assertEqual(('Rent' in words(bars), 'Food' in words(bars)), (True, True))        # which colour is which
        self.assertEqual(len(re.findall('<path class="s[12] line', line)), 2)
        self.assertEqual((len(re.findall('<path class="s\\d slice', pie)), 'Mar: 1000 (36%)' in pie), (3, True))

    def test_nothing_is_cut_off(self):
        book = openpyxl.Workbook()
        sheet = book.active
        for n in range(12):
            sheet.append([f'Month {n}', 100 + n])
        sheet['A20'] = 'A long line at the bottom that is wider than both columns'
        for kind in (PieChart, BarChart):
            c = kind()
            c.add_data(Reference(sheet, min_col=2, min_row=1, max_row=12))
            c.set_categories(Reference(sheet, min_col=1, min_row=1, max_row=12))
            sheet.add_chart(c, 'E2')
        book.save(self.trip / 'long.xlsx')
        html = self.page('long.xlsx')
        self.assertIn('<th>F</th>', html)                       # room for the long line
        pie, bars = re.findall(r'<figure.*?</figure>', html, re.S)
        for n in range(12):                                     # too many for a pie: all are shown, as bars
            self.assertIn(f'Month {n}: {100 + n} ({(100 + n) / 12.66:.0f}%)', pie)
        self.assertNotIn('…', bars)

    def test_a_file_that_cannot_be_shown_is_refused_in_plain_words(self):
        for name, raw in (('a.docx', b'x'), ('b.xlsx', b'PK')):
            (self.trip / name).write_bytes(raw)
            with self.assertRaisesRegex(Refused, 'cannot show'):
                show.page(self.trip / name)

    def test_a_chart_that_finch_cannot_draw_is_named(self):
        self.assertIn('radar', ' '.join(words(self.chart(RadarChart))))

    def test_only_a_part_of_a_very_long_sheet(self):
        self.costs(lambda sheet: [sheet.append([None, f'line {n}']) for n in range(3000)])
        seen = words(self.page('costs.xlsx'))
        self.assertIn('line 500', seen)
        self.assertNotIn('line 2900', seen)
        self.assertTrue(any('first' in s and '3,005' in s for s in seen), seen[-5:])

    def test_a_letter_looks_like_the_file(self):
        run = lambda text, look='': f'<w:r><w:rPr>{look}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'
        body = (f'<w:p><w:pPr><w:pStyle w:val="H1"/><w:jc w:val="center"/></w:pPr>{run("Offer")}</w:p>'
                f'<w:p>{run("Dear ")}{run("Asha &amp; Co", "<w:b/><w:color w:val=&quot;FF0000&quot;/>".replace("&quot;", chr(34)))}<w:del>{run("OLD").replace("w:t", "w:delText")}</w:del><w:ins>{run(" new")}</w:ins></w:p>'
                f'<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>{run("tent")}</w:p><w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>{run("map")}</w:p>'
                f'<w:p><w:hyperlink r:id="link">{run("our page")}</w:hyperlink><w:hyperlink r:id="bad">{run("a trap")}</w:hyperlink></w:p>'
                f'<w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p>{run("Prices")}</w:p></w:tc></w:tr><w:tr><w:tc><w:p>{run("Shoe")}</w:p></w:tc><w:tc><w:p>{run("2,500")}</w:p></w:tc></w:tr></w:tbl>'
                '<w:p><w:r><w:drawing><wp:inline xmlns:wp="wp"><wp:extent cx="952500" cy="952500"/><a:blip xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" r:embed="pic"/></wp:inline></w:drawing></w:r></w:p>')
        self.paper(body, header1=f'<w:p>{run("Goldstar")}</w:p>', footer1=f'<w:p>{run("Page ")}{self.FIELD}<w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:checkBox><w:default w:val="1"/></w:checkBox></w:ffData></w:fldChar></w:r></w:p>')
        kinds, w = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships', 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            parts = {n: z.read(n) for n in z.namelist()}
        more = f'<Relationship Id="link" Type="{kinds}/hyperlink" Target="https://example.com/a" TargetMode="External"/><Relationship Id="bad" Type="{kinds}/hyperlink" Target="javascript:alert(1)" TargetMode="External"/>' \
               f'<Relationship Id="pic" Type="{kinds}/image" Target="media/a.png"/><Relationship Id="num" Type="{kinds}/numbering" Target="numbering.xml"/><Relationship Id="sty" Type="{kinds}/styles" Target="styles.xml"/></Relationships>'
        parts['word/_rels/document.xml.rels'] = parts['word/_rels/document.xml.rels'].replace(b'</Relationships>', more.encode())
        parts['word/media/a.png'] = DOT
        parts['word/numbering.xml'] = f'<w:numbering {w}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/><w:lvlText w:val="%1)"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'.encode()
        parts['word/styles.xml'] = f'<w:styles {w}><w:style w:type="paragraph" w:styleId="H1"><w:name w:val="heading 1"/><w:rPr><w:b/><w:sz w:val="40"/></w:rPr></w:style></w:styles>'.encode()
        with zipfile.ZipFile(self.trip / 'letter.docx', 'w') as z:
            for name, data in parts.items():
                z.writestr(name, data)
        html, seen = self.page('letter.docx'), words(self.page('letter.docx'))
        for text in ('Offer', 'Dear Asha & Co new', '1)tent', '2)map', 'Prices', 'Shoe', '2,500', 'Goldstar', 'Page number☒'):
            self.assertIn(text, seen)
        self.assertNotIn('OLD', html)
        self.assertRegex(html, r'<h1[^>]*text-align:center')
        self.assertRegex(html, r'<span style="[^"]*font-weight:bold[^"]*color:#FF0000[^"]*">Asha')
        self.assertRegex(html, r'<a href="https://example.com/a"[^>]*>')
        self.assertIn('a trap', html)
        self.assertIn('<td colspan="2"', html)
        self.assertRegex(html, r'<img [^>]*src="data:image/png;base64,[^>]*width="100"|<img [^>]*width="100"[^>]*src="data:image/png;base64,')
        self.assertLess(seen.index('Goldstar'), seen.index('Offer'))

    def test_open_shows_the_page_when_the_pc_has_no_word_or_excel(self):
        self.costs()
        with patch('finch.files.files._app_for', lambda ending: ''), patch('finch.websites.builder.show') as opened:
            self.do(('open', COSTS))
            self.assertEqual(opened.call_count, 1, self.sent[-1])
            self.assertIn('page in the browser', self.sent[-1])
            address = opened.call_args.args[0]
            self.assertRegex(address, r'^file:///.*costs.*\.html$')
            for name, said in (('old.xls', 'no app'), ('broken.xlsx', 'cannot be read')):
                (self.trip / name).write_bytes(b'x')
                self.do(('open', f'Documents\\Trip\\{name}'))
                self.assertEqual(opened.call_count, 1)
                self.assertIn(said, self.sent[-1])


for name in [n for n in dir(test_office.Office) if n.startswith('test_')]:
    setattr(Show, name, None)           # these run in test_office

if __name__ == '__main__':
    unittest.main()
