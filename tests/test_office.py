"""Changing Word, Excel and text files that already exist, without losing their look."""
import re
import time
import unittest
import zipfile
from datetime import datetime

import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.table import Table

from finch import assistant
from finch.files import office
from tests import test_files

COSTS, LETTER = 'Documents\\Trip\\costs.xlsx', 'Documents\\Trip\\letter.docx'
W = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
END = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>'


class Office(test_files.Folder):
    def edit(self, path, *lines, **options):
        return self.do(('edit', path, '', '\n'.join(lines)), **options)

    def letter(self, *paragraphs):
        with zipfile.ZipFile(self.trip / 'letter.docx', 'w') as z:
            z.writestr('word/document.xml', W + ''.join(paragraphs) + END)
            z.writestr('word/styles.xml', '<styles>exactly this</styles>')

    def xml(self):
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            self.assertEqual(z.read('word/styles.xml'), b'<styles>exactly this</styles>')
            return z.read('word/document.xml').decode('utf-8')

    def costs(self, change=lambda sheet: None):
        """Date, what, price, how many, sum; three rows and a total."""
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = 'Costs'
        for row in (['Date', 'What', 'Price', 'Number', 'Sum'], [datetime(2026, 12, 1), 'Rice', 1450, 1, '=C2*D2'], [datetime(2026, 12, 5), 'Milk', 95.5, 2, '=C3*D3'],
                    [datetime(2026, 12, 9), 'Tea', 300, 1, '=C4*D4'], ['Total', None, None, None, '=SUM(E2:E4)']):
            sheet.append(row)
        for row in (2, 3, 4):
            sheet.cell(row, 1).number_format, sheet.cell(row, 3).number_format = 'dd/mm/yyyy', '#,##0.00'
        for cell in sheet[5]:
            cell.font = Font(bold=True)
        sheet.row_dimensions[5].height = 30
        book.create_sheet('Summary')['A1'] = '=Costs!E5'
        change(sheet)
        book.save(self.trip / 'costs.xlsx')

    def rows(self, sheet='Costs', **options):
        return openpyxl.load_workbook(self.trip / 'costs.xlsx', **options)[sheet]

    # Word

    def test_words_change_everywhere_and_the_rest_stays_exactly_the_same(self):
        a = '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>Report 20</w:t></w:r><w:r><w:t xml:space="preserve">26 for </w:t></w:r><w:r><w:t>A &amp; B</w:t></w:r></w:p>'
        b = '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Year 2026, not 12026</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        self.letter(a, b)
        self.edit(LETTER, '2026 => 2027', 'A & B => C < D')
        self.assertEqual(self.kinds(), ['plan', 'risky'])
        for part in ('- Report 2026 for A & B', '+ Report 2027 for C < D'):
            self.assertIn(part, self.asked[1][1])
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0], 'Report 2027 for C < D\nYear 2027, not 12027')
        same = lambda xml: re.sub(r'<w:t(?: [^>]*)?>[^<]*</w:t>', '', xml)
        self.assertEqual(same(self.xml()), same(W + a + b + END))
        self.assertEqual(self.binned, ['letter.docx'])          # the old one can be brought back
        self.assertNotIn('~', ''.join(self.names()))

    def test_new_lines_look_like_the_line_before_and_need_no_question(self):
        item = '<w:p><w:pPr><w:pStyle w:val="ListBullet"/></w:pPr><w:r><w:rPr><w:i/></w:rPr><w:t>{}</w:t></w:r></w:p>'
        self.letter(item.format('tent'), item.format('map'), '<w:p><w:r><w:t>See you</w:t></w:r></w:p>')
        self.edit(LETTER, 'tent =>+ rope & hook', '=>+ Maya')
        self.assertEqual(self.kinds(), ['plan'])
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0].splitlines(), ['tent', 'rope & hook', 'map', 'See you', 'Maya'])
        self.assertIn('<w:pStyle w:val="ListBullet"/></w:pPr><w:r><w:rPr><w:i/></w:rPr><w:t xml:space="preserve">rope &amp; hook</w:t>', self.xml())
        self.assertTrue(self.xml().endswith('</w:p>' + END))

    def table(self, *rows):
        cell = '<w:tc><w:tcPr><w:tcW w:w="2000"/></w:tcPr><w:p w:rsidR="1"><w:r><w:rPr><w:i/></w:rPr><w:t>{}</w:t></w:r></w:p></w:tc>'
        return '<w:tbl>' + ''.join(f'<w:tr w:rsidR="2">{"<w:trPr><w:tblHeader/></w:trPr>" if not n else ""}{"".join(cell.format(c) for c in r)}</w:tr>' for n, r in enumerate(rows)) + '</w:tbl><w:p/>'

    def test_one_row_of_a_table(self):
        self.letter('<w:p><w:r><w:t>Prices</w:t></w:r></w:p>', self.table(('Room', 'Price'), ('Single', '2,500'), ('Double', '2,500')))
        read = lambda: self.files.text(self.trip / 'letter.docx')[0].splitlines()
        self.assertEqual(read(), ['Prices', 'Room | Price', 'Single | 2,500', 'Double | 2,500'])
        self.edit(LETTER, 'Double | 2,500 => Double | 2,800')
        self.assertEqual(read()[1:], ['Room | Price', 'Single | 2,500', 'Double | 2,800'])
        self.edit(LETTER, 'Single =>+ Family | 4,000', 'Room =>+ Tent | 900')
        self.assertEqual(self.kinds(), ['plan'])
        self.assertEqual(read()[1:], ['Room | Price', 'Tent | 900', 'Single | 2,500', 'Family | 4,000', 'Double | 2,800'])
        self.assertEqual((self.xml().count('<w:tcW w:w="2000"/>'), self.xml().count('<w:tblHeader/>'), self.xml().count('<w:i/>')), (10, 1, 10))
        self.edit(LETTER, 'Single | 2,500 =>')
        self.assertEqual(read()[1:], ['Room | Price', 'Tent | 900', 'Family | 4,000', 'Double | 2,800'])
        self.assertEqual(len(re.findall('<w:tr[ >]', self.xml())), 4)
        for line, answer in (('Double =>+ Suite', 'has 2 cells'), ('Double | 2,800 => Double', 'Keep the')):
            self.edit(LETTER, line)
            self.assertIn(answer, self.sent[-1])

    def test_a_deleted_line_leaves_no_empty_dot(self):
        item = '<w:p w:rsidR="7"><w:pPr><w:pStyle w:val="ListBullet"/></w:pPr><w:r><w:t>{}</w:t></w:r></w:p>'
        self.letter('<w:p/>', item.format('tent'), item.format('so') .replace('</w:p>', '<w:r><w:t>cks</w:t></w:r></w:p>'), item.format('wool socks'))
        self.edit(LETTER, 'socks =>')                                   # is also a part of another line
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0].splitlines(), ['tent', 'wool socks'])
        self.assertEqual(self.xml().count('ListBullet'), 2)
        self.do(('write', 'Documents\\Trip\\pack.docx', '', '- tent\n- map\n- rope'), ('edit', 'Documents\\Trip\\pack.docx', '', 'map =>'), ('edit', 'Documents\\Trip\\list.txt', '', 'tent =>'))
        self.assertEqual(self.files.text(self.trip / 'pack.docx')[0].splitlines(), ['•\ttent', '•\trope'])
        self.assertEqual((self.trip / 'list.txt').read_text(), 'map\n')

    def test_empty_cells_and_lines_in_one_paragraph(self):
        cell = lambda text: f'<w:tc><w:tcPr/>{f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" if text else """<w:p w:rsidR="7"/>"""}</w:tc>'
        self.letter('<w:tbl>' + ''.join(f'<w:tr>{"".join(map(cell, row))}</w:tr>' for row in (('Room', 'Price', 'Free'), ('Single', '', '3'), ('Double', '2,500', ''))) + '</w:tbl><w:p><w:r><w:t>tent</w:t><w:br/><w:t>map</w:t></w:r></w:p>')
        read = lambda: self.files.text(self.trip / 'letter.docx')[0].splitlines()
        self.assertEqual(read(), ['Room | Price | Free', 'Single |  | 3', 'Double | 2,500 | ', 'tent', 'map'])
        self.edit(LETTER, 'Double =>+ Family | 4,000 | 1', 'tent =>')
        self.assertEqual([line for line in read() if line], ['Room | Price | Free', 'Single |  | 3', 'Double | 2,500 | ', 'Family | 4,000 | 1', 'map'])

    def test_a_line_that_begins_with_tabs_goes_as_a_whole(self):
        self.letter('<w:p><w:r><w:t>Dear Asha</w:t></w:r></w:p>', '<w:p><w:r><w:tab/><w:tab/><w:t>Kathmandu</w:t></w:r></w:p>', '<w:p><w:r><w:t>Bye</w:t></w:r></w:p>')
        self.edit(LETTER, '\t\tKathmandu =>')
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0], 'Dear Asha\nBye')

    def test_words_on_both_sides_of_a_tab(self):
        self.letter('<w:p><w:r><w:t>Name:</w:t><w:tab/><w:t>Maya</w:t></w:r></w:p>')
        self.edit(LETTER, 'Name:\tMaya => Name:\tSita')
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0], 'Name:\tSita')
        self.letter('<w:p><w:r><w:t>a | b and a | b, a </w:t></w:r><w:r><w:t>| b</w:t></w:r></w:p>')          # no table, just typed like this
        self.edit(LETTER, 'a | b => long & new | c')
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0], 'long & new | c and long & new | c, long & new | c')

    def test_a_list_that_finch_wrote_gets_its_dot(self):
        self.do(('write', LETTER, '', '# Pack\n- tent\n- map'), ('edit', LETTER, '', 'map =>+ rope'))
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0].splitlines(), ['Pack', '•\ttent', '•\tmap', '•\trope'])

    def test_words_that_are_not_there_change_nothing(self):
        self.letter('<w:p><w:r><w:t>one two one</w:t></w:r></w:p>', '<w:p><w:r><w:t>one</w:t></w:r></w:p>')
        before = (self.trip / 'letter.docx').read_bytes()
        for line, answer in (('three => 3', 'There is no'), ('one =>+ new', '3 times'), ('just words', '=>'), ('two => two', 'already')):
            self.edit(LETTER, line)
            self.assertIn(answer, self.sent[-1])
        self.assertEqual(((self.trip / 'letter.docx').read_bytes(), self.binned), (before, []))

    def test_a_new_column_gets_the_look_of_its_heading(self):
        def blue(sheet):
            for cell in sheet[1]:
                cell.font, cell.fill = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor='1F4E78')
            sheet['H9'] = 'far'
        self.costs(blue)
        self.edit(COSTS, 'F1 = Cheap?', 'F2 = =IF(E2<1000,"yes","no")', 'H1 = Note', 'F9 = plain')
        sheet = self.rows()
        self.assertEqual([(sheet[a].font.bold, sheet[a].fill.fgColor.rgb) for a in ('F1', 'F2', 'H1', 'F9')], [(True, '001F4E78'), (False, '00000000'), (False, '00000000'), (False, '00000000')])

    def test_cells_tied_to_imported_data_move_too(self):
        self.costs()
        with zipfile.ZipFile(self.trip / 'costs.xlsx', 'a') as z:
            rels = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableSingleCells" Target="../tables/tableSingleCells1.xml"/></Relationships>'
            z.writestr('xl/worksheets/_rels/sheet1.xml.rels', rels)
            z.writestr('xl/tables/tableSingleCells1.xml', '<singleXmlCells xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><singleXmlCell id="1" r="B4" connectionId="0"/><singleXmlCell id="2" r="B2" connectionId="0"/></singleXmlCells>')
        self.edit(COSTS, 'row 3 = 2026-12-03, Salt, 20, 1')
        with zipfile.ZipFile(self.trip / 'costs.xlsx') as z:
            self.assertEqual(re.findall(r' r="(\w+)"', z.read('xl/tables/tableSingleCells1.xml').decode()), ['B5', 'B2'])
        with self.assertRaisesRegex(assistant.Refused, 'Row 5 .*imported'):
            office.excel_change((self.trip / 'costs.xlsx').read_bytes(), 'delete row 5')

    def test_a_table_of_one_cell(self):
        def small(sheet):
            sheet['H4'] = 'Only'
            sheet.add_table(Table(displayName='Small', ref='H4:H5'))
        self.costs(small)
        parts = self.parts()
        with zipfile.ZipFile(self.trip / 'costs.xlsx', 'w') as z:
            for name, raw in parts.items():
                z.writestr(name, raw.replace(b'H4:H5', b'H4') if '/tables/' in name else raw)
        self.edit(COSTS, 'row 3 = 2026-12-03, Salt, 20, 1')
        self.assertIn(b' ref="H5"', self.parts()['xl/tables/table1.xml'])

    # Headers, footers and footnotes

    FIELD = '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE   \\* MERGEFORMAT </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'

    def paper(self, body='<w:p><w:r><w:t>Dear Asha</w:t></w:r></w:p>', first=False, **parts):
        """A letter as Word writes it, with these headers and footers."""
        kinds = 'http://schemas.openxmlformats.org/'
        refs = rels = types = ''
        for n, (name, inside) in enumerate(parts.items(), 1):
            what = re.match('header|footer|footnotes', name)[0]
            if what in ('header', 'footer'):
                refs += f'<w:{what}Reference w:type="{"first" if name.endswith("first") else "default"}" r:id="rId{n}"/>'
            rels += f'<Relationship Id="rId{n}" Type="{kinds}officeDocument/2006/relationships/{what}" Target="{name}.xml"/>'
            types += f'<Override PartName="/word/{name}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{what}+xml"/>'
        with zipfile.ZipFile(self.trip / 'letter.docx', 'w') as z:
            z.writestr('[Content_Types].xml', f'<Types xmlns="{kinds}package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/>{types}</Types>')
            z.writestr('word/document.xml', W.replace('><w:body>', f' xmlns:r="{kinds}officeDocument/2006/relationships"><w:body>') + body +
                       f'<w:sectPr>{refs}<w:pgSz w:w="11906" w:h="16838"/>{"<w:titlePg/>" if first else ""}</w:sectPr></w:body></w:document>')
            z.writestr('word/styles.xml', '<styles>exactly this</styles>')
            if parts:
                z.writestr('word/_rels/document.xml.rels', f'<Relationships xmlns="{kinds}package/2006/relationships">{rels}</Relationships>')
            for name, inside in parts.items():
                tag = {'header': 'hdr', 'footer': 'ftr', 'footnotes': 'footnotes'}[re.match('header|footer|footnotes', name)[0]]
                z.writestr(f'word/{name}.xml', f'<w:{tag} xmlns:w="{kinds}wordprocessingml/2006/main">{inside}</w:{tag}>')

    def read(self):
        return self.files.text(self.trip / 'letter.docx')[0]

    def test_headers_and_footers_are_read(self):
        self.paper(header1='<w:p><w:r><w:t>Goldstar</w:t></w:r></w:p>', footer1=f'<w:p><w:r><w:t xml:space="preserve">Page </w:t></w:r>{self.FIELD}<w:r><w:t xml:space="preserve"> of </w:t></w:r><w:fldSimple w:instr=" NUMPAGES "><w:r><w:t>3</w:t></w:r></w:fldSimple></w:p>',
                   footnotes='<w:footnote w:id="1"><w:p><w:r><w:t>See the bill</w:t></w:r></w:p></w:footnote>')
        self.assertEqual(self.read(), 'Dear Asha\n[header]\nGoldstar\n[footer]\nPage {page} of {pages}\n[footnotes]\nSee the bill')
        self.paper(first=True, header1='<w:p><w:r><w:t>Goldstar</w:t></w:r></w:p>', headerfirst='<w:p><w:r><w:t>Welcome</w:t></w:r></w:p>')
        self.assertEqual(self.read(), 'Dear Asha\n[header 1]\nGoldstar\n[header 2, only on the first page]\nWelcome')

    def test_words_change_in_the_header_too(self):
        self.paper(body='<w:p><w:r><w:t>Goldstar 2025</w:t></w:r></w:p>', header1='<w:p><w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>Goldstar </w:t></w:r><w:r><w:t>2025</w:t></w:r></w:p>', footer1=f'<w:p><w:r><w:t>Page </w:t></w:r>{self.FIELD}</w:p>')
        self.edit(LETTER, '2025 => 2026')
        self.assertEqual(self.read(), 'Goldstar 2026\n[header]\nGoldstar 2026\n[footer]\nPage {page}')
        self.edit(LETTER, '[header] Goldstar => Goldstar Shoes', '[footer] Page {page} => Side {page}', '[header] 2026 =>+ Kathmandu')
        self.assertEqual(self.read(), 'Goldstar 2026\n[header]\nGoldstar Shoes 2026\nKathmandu\n[footer]\nSide {page}')
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            header, footer = z.read('word/header1.xml').decode(), z.read('word/footer1.xml').decode()
        self.assertEqual((header.count('<w:jc w:val="right"/>'), header.count('<w:b/>'), self.FIELD in footer), (2, 2, True))
        self.edit(LETTER, 'Side {page} => Page 1')          # the number cannot be lost by accident
        self.assertIn('{page}', self.sent[-1])
        self.edit(LETTER, 'Kathmandu =>+ Nepal')
        self.assertIn('[header] Kathmandu =>+', self.sent[-1])
        self.edit(LETTER, '[header] Kathmandu =>', '[footer] Side {page} =>')
        self.assertEqual(self.read(), 'Goldstar 2026\n[header]\nGoldstar Shoes 2026')

    def test_a_new_header_and_page_numbers(self):
        self.paper()
        self.edit(LETTER, '[header] =>+ Goldstar & Sons', '[footer] =>+ Page {page} of {pages}')
        self.assertEqual(self.kinds(), ['plan'])
        self.assertEqual(self.read(), 'Dear Asha\n[header]\nGoldstar & Sons\n[footer]\nPage {page} of {pages}')
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            parts = {n: z.read(n).decode() for n in z.namelist()}
        made = sorted(n for n in parts if re.search('header|footer', n))
        self.assertEqual(len(made), 2)
        for name in made:
            self.assertIn(f'PartName="/{name}"', parts['[Content_Types].xml'])
            target, number = re.search(rf'Target="({name[5:]})"', parts['word/_rels/document.xml.rels']), re.search(rf'Id="(\w+)"[^>]*Target="{name[5:]}"', parts['word/_rels/document.xml.rels'])
            self.assertTrue(target)
            self.assertRegex(parts['word/document.xml'], rf'<w:sectPr><w:(?:header|footer)Reference [^>]*r:id="{number[1]}"|/><w:(?:header|footer)Reference [^>]*r:id="{number[1]}"')
        self.assertIn('w:instr=" PAGE "', parts[[n for n in made if 'footer' in n][0]])
        self.edit(LETTER, '[footer] Page {page} of {pages} => {page} / {pages}', '[footer] =>+ Kathmandu')
        self.assertTrue(self.read().endswith('{page} / {pages}\nKathmandu'))

    def test_an_empty_header_is_filled_and_the_first_page_gets_one_too(self):
        self.paper(first=True, header1='<w:p><w:pPr><w:jc w:val="center"/></w:pPr></w:p>')
        self.edit(LETTER, '[header] =>+ Goldstar')
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            self.assertEqual((z.read('word/header1.xml').decode().count('<w:p>'), z.read('word/header1.xml').decode().count('center')), (1, 1))
            self.assertEqual(len(re.findall('<w:headerReference ', z.read('word/document.xml').decode())), 2)
        self.assertEqual(self.read(), 'Dear Asha\n[header 1]\nGoldstar\n[header 2, only on the first page]\nGoldstar')

    def test_a_new_letter_with_a_header(self):
        self.do(('write', 'Documents\\Trip\\new.docx', '', '[header] Goldstar\n# Offer\nDear Asha\n[footer] Page {page}'))
        self.assertEqual(self.files.text(self.trip / 'new.docx')[0], 'Offer\nDear Asha\n[header]\nGoldstar\n[footer]\nPage {page}')
        self.edit('Documents\\Trip\\new.docx', '[footnotes] =>+ See the bill')
        self.assertIn('footnote', self.sent[-1])

    def test_text_files_too(self):
        self.edit('Documents\\Trip\\list.txt', 'map => old map', 'tent =>+ rope', '=>+ tea')
        self.assertEqual((self.trip / 'list.txt').read_text(), 'tent\nrope\nold map\ntea\n')
        self.assertEqual(self.kinds(), ['plan', 'risky'])

    # Excel

    def test_a_new_row_above_the_total(self):
        self.costs()
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        self.assertEqual(self.kinds(), ['plan'])                # nothing was replaced
        sheet = self.rows()
        self.assertEqual([c.value for c in sheet[5]], [datetime(2026, 12, 31), 'Taxi', 500, 3, '=C5*D5'])
        self.assertEqual([c.value for c in sheet[6]], ['Total', None, None, None, '=SUM(E2:E5)'])
        self.assertEqual((sheet['A5'].number_format, sheet['C5'].number_format, sheet['B5'].font.bold, sheet['A6'].font.bold), ('dd/mm/yyyy', '#,##0.00', False, True))
        self.assertEqual((sheet.row_dimensions[5].height, sheet.row_dimensions[6].height), (None, 30))
        self.assertEqual(self.rows('Summary')['A1'].value, '=Costs!E6')
        self.assertIn('3441', self.sent[-1])                    # the new total, worked out here
        self.assertEqual(self.rows(data_only=True)['E6'].value, 3441)       # and for programs that only show files
        self.assertEqual(self.binned, ['costs.xlsx'])

    def test_a_changed_cell_asks_and_shows_both(self):
        self.costs()
        before = (self.trip / 'costs.xlsx').read_bytes()
        self.edit(COSTS, 'C2 = 1500', answer=lambda kind, text: kind == 'plan')
        self.assertEqual(self.kinds(), ['plan', 'risky'])
        self.assertIn('C2: 1450 -> 1500', self.asked[1][1])
        self.assertEqual(((self.trip / 'costs.xlsx').read_bytes(), self.binned), (before, []))
        self.edit(COSTS, 'C2 = 1500', 'Summary!B1 = done')
        self.assertEqual((self.rows()['C2'].value, self.rows('Summary')['B1'].value), (1500, 'done'))

    def test_a_row_is_deleted_and_the_sums_follow(self):
        self.costs()
        self.edit(COSTS, 'delete row 4')
        self.assertIn('Tea', self.asked[1][1])
        sheet = self.rows()
        self.assertEqual([sheet['E3'].value, sheet['E4'].value, sheet.max_row], ['=C3*D3', '=SUM(E2:E3)', 4])
        self.edit(COSTS, 'delete row 4')                        # the other sheet needs it
        self.assertIn('Summary!A1', self.sent[-1])
        self.assertEqual(self.rows().max_row, 4)

    def test_a_list_with_one_item_grows_too(self):
        self.do(('write', 'Documents\\Trip\\new.xlsx', '', 'what,amount,more,both\nRice,1450,50,=SUM(B2:C2)\nTotal,=SUM(B2:B2),,=SUM(D2:D2)'), ('edit', 'Documents\\Trip\\new.xlsx', '', 'row 3 = Tea, 300, 1, =SUM(B3:C3)'))
        sheet = openpyxl.load_workbook(self.trip / 'new.xlsx').active
        self.assertEqual([sheet[c].value for c in ('B4', 'D4', 'D2')], ['=SUM(B2:B3)', '=SUM(D2:D3)', '=SUM(B2:C2)'])
        self.assertIn('4: Total | 1750', self.sent[-1])

    def test_a_running_balance_does_not_grow(self):
        self.costs(lambda sheet: [sheet.cell(r, 6, f'=SUM(E$2:E{r})') for r in (2, 3, 4)] + [sheet.cell(1, 7, '=SUM(E2:E4)')])
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        sheet = self.rows()
        self.assertEqual((sheet['F4'].value, sheet['F5'].value, sheet['G1'].value), ('=SUM(E$2:E4)', None, '=SUM(E2:E5)'))

    def test_everything_below_and_around_moves_with_the_row(self):
        def more(sheet):
            sheet.merge_cells('A5:B5')
            sheet['B4'].hyperlink = 'https://example.com/'
            sheet['A7'] = 'more'
            sheet['A7'].hyperlink = 'https://example.org/'
            sheet.conditional_formatting.add('C2:C4', CellIsRule(operator='greaterThan', formula=['$E$5'], fill=PatternFill('solid', bgColor='FF0000')))
            choice = DataValidation(type='list', formula1='$A$2:$A$7')
            choice.add('D2:D4')
            sheet.add_data_validation(choice)
            sheet.print_area = 'A1:E7'
            sheet.auto_filter.ref = 'A1:E4'
        self.costs(more)
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        sheet = self.rows()
        self.assertEqual([str(r) for r in sheet.merged_cells.ranges], ['A6:B6'])
        self.assertEqual({c.coordinate: c.hyperlink.ref for r in sheet.iter_rows() for c in r if c.hyperlink}, {'B4': 'B4', 'A8': 'A8'})
        rules = list(sheet.conditional_formatting)
        self.assertEqual((str(rules[0].sqref), rules[0].rules[0].formula), ('C2:C5', ['$E$6']))
        choice = sheet.data_validations.dataValidation[0]
        self.assertEqual((str(choice.sqref), choice.formula1), ('D2:D5', '$A$2:$A$8'))
        self.assertEqual((sheet.print_area, sheet.auto_filter.ref), ("'Costs'!$A$1:$E$8", 'A1:E5'))

    def test_a_table_grows(self):
        self.costs(lambda sheet: (sheet.delete_rows(5), sheet.add_table(Table(displayName='Costs1', ref='A1:E4'))))
        book = openpyxl.load_workbook(self.trip / 'costs.xlsx')
        del book['Summary']
        book.save(self.trip / 'costs.xlsx')
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        table = self.rows().tables['Costs1']
        self.assertEqual((table.ref, table.autoFilter.ref), ('A1:E5', 'A1:E5'))

    def test_only_harmless_formulas_or_ones_like_the_row_above(self):
        self.costs(lambda sheet: [sheet.cell(r, 6, f'=IF(E{r}>400,"high","low")') for r in (2, 3, 4)])
        self.edit(COSTS, 'row 5 = 2026-12-31, "Taxi, night", 500, 3', 'G2 = =HYPERLINK("http://x")', 'G3 = =E2+E3', 'G4 = SUM(E2:E5)')
        sheet = self.rows()
        self.assertEqual((sheet['B5'].value, sheet['F5'].value, sheet['G2'].data_type, sheet['G3'].data_type, sheet['G4'].value), ('Taxi, night', '=IF(E5>400,"high","low")', 's', 'f', '=SUM(E2:E5)'))

    @staticmethod
    def chart(sheet):
        picture = BarChart()
        picture.add_data(Reference(sheet, min_col=5, min_row=1, max_row=4), titles_from_data=True)
        sheet.add_chart(picture, 'H2')

    def parts(self):
        with zipfile.ZipFile(self.trip / 'costs.xlsx') as z:
            return {n: z.read(n) for n in z.namelist()}

    def test_a_cell_changes_and_the_chart_stays(self):
        self.costs(self.chart)
        before = self.parts()
        self.edit(COSTS, 'C2 = 1500', 'A3 = 2026-12-06', 'B3 = Milk & <eggs>', 'G9 = 7', 'F2 = =C2*2', 'B4 =')
        after, sheet, known = self.parts(), self.rows(), self.rows(data_only=True)
        self.assertEqual({n for n in before if before[n] != after[n]}, {'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'})          # the second holds =Costs!E5
        self.assertEqual([sheet[c].value for c in ('C2', 'A3', 'B3', 'G9', 'F2', 'B4')], [1500, datetime(2026, 12, 6), 'Milk & <eggs>', 7, '=C2*2', None])
        self.assertEqual((sheet['A3'].number_format, sheet['C2'].number_format), ('dd/mm/yyyy', '#,##0.00'))
        self.assertEqual((known['E2'].value, known['E5'].value, known['F2'].value, self.rows('Summary', data_only=True)['A1'].value), (1500, 1991, 3000, 1991))         # the sums follow
        self.assertEqual(sheet.max_row, 9)

    def inside(self, **changes):
        """Change parts of the file by hand, as if Excel had written it: part of its name -> function of its text."""
        parts = {n: body.decode() for n, body in self.parts().items()}
        with zipfile.ZipFile(self.trip / 'costs.xlsx', 'w') as z:
            for name, text in parts.items():
                for part, change in changes.items():
                    if name.endswith(part + '.xml'):
                        text = change(text)
                z.writestr(name, text)

    def test_rows_move_and_the_chart_follows(self):
        def more(sheet):
            self.chart(sheet)
            below = BarChart()
            below.add_data(Reference(sheet, min_col=3, min_row=2, max_row=4))
            below.set_categories(Reference(sheet, min_col=2, min_row=2, max_row=4))
            sheet.add_chart(below, 'A12')
        self.costs(more)
        cache = lambda text: re.sub(r'(<c:f>|<f>)([^<]*C\$2:\$C\$4)(</c:f>|</f>)', r'\1\2\3<numCache><formatCode>General</formatCode><ptCount val="3"/><pt idx="0"><v>1450</v></pt><pt idx="1"><v>95.5</v></pt><pt idx="2"><v>300</v></pt></numCache>', text)
        self.inside(chart2=cache)
        before = self.parts()
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        self.assertEqual(self.kinds(), ['plan'])
        after, sheet = self.parts(), self.rows()
        refs = lambda parts, n: re.findall(r'<f>([^<]*)</f>', parts[f'xl/charts/chart{n}.xml'].decode())
        self.assertEqual(refs(after, 1), ["'Costs'!E1", "'Costs'!$E$2:$E$5"])
        self.assertEqual(refs(after, 2), ["'Costs'!$B$2:$B$5", "'Costs'!$C$2:$C$5"])
        self.assertIn('<ptCount val="4"/><pt idx="0"><v>1450</v></pt><pt idx="1"><v>95.5</v></pt><pt idx="2"><v>300</v></pt><pt idx="3"><v>500</v></pt>', after['xl/charts/chart2.xml'].decode())
        rows = lambda parts: re.findall(r'<(?:xdr:)?row>(\d+)<', parts['xl/drawings/drawing1.xml'].decode())
        self.assertEqual((rows(before), rows(after)), (['1', '11'], ['1', '12']))
        self.assertEqual({n for n in before if before[n] != after[n]}, {'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml', 'xl/charts/chart1.xml', 'xl/charts/chart2.xml', 'xl/drawings/drawing1.xml'})
        self.assertEqual([c.value for c in sheet[5]][:5], [datetime(2026, 12, 31), 'Taxi', 500, 3, '=C5*D5'])
        self.assertEqual((sheet['E6'].value, sheet['A5'].number_format, sheet['A6'].font.bold, sheet.row_dimensions[6].height), ('=SUM(E2:E5)', 'dd/mm/yyyy', True, 30))
        self.assertEqual(self.rows(data_only=True)['E6'].value, 3441)
        self.edit(COSTS, 'delete row 3', 'C2 = 1500')
        self.assertEqual(refs(self.parts(), 2), ["'Costs'!$B$2:$B$4", "'Costs'!$C$2:$C$4"])
        self.assertIn('<ptCount val="3"/><pt idx="0"><v>1500</v></pt><pt idx="1"><v>300</v></pt><pt idx="2"><v>500</v></pt>', self.parts()['xl/charts/chart2.xml'].decode())
        self.assertEqual(self.rows(data_only=True)['E5'].value, 3300)
        self.edit(COSTS, 'E2 = 5')              # a formula there
        self.assertEqual((self.rows()['E2'].value, self.rows(data_only=True)['E5'].value), (5, 1805))
        self.edit(COSTS, 'delete row 1')        # the name of the first chart's bars
        self.assertIn('chart', self.sent[-1])
        self.assertEqual(self.rows()['A1'].value, 'Date')

    def test_formulas_that_excel_shares_between_cells(self):
        self.costs(self.chart)
        self.inside(sheet1=lambda text: text.replace('<f>C2*D2</f>', '<f t="shared" ref="E2:E4" si="0">C2*D2</f>').replace('<f>C3*D3</f>', '<f t="shared" si="0"/>').replace('<f>C4*D4</f>', '<f t="shared" si="0"/>'))
        self.assertEqual(self.rows()['E4'].value, '=C4*D4')
        self.edit(COSTS, 'row 3 = 2026-12-03, Egg, 10, 5')
        self.assertEqual([self.rows()[f'E{r}'].value for r in range(2, 7)], ['=C2*D2', '=C3*D3', '=C4*D4', '=C5*D5', '=SUM(E2:E5)'])
        self.assertEqual([self.rows(data_only=True)[f'E{r}'].value for r in range(2, 7)], [1450, 50, 191, 300, 1991])

    def test_notes_links_and_coloured_cells_go_with_their_row(self):
        def more(sheet):
            self.chart(sheet)
            sheet['B4'].comment = Comment('from the hill', 'Asha')
            sheet['B3'].comment = Comment('fresh', 'Asha')
            sheet['B3'].hyperlink = 'https://example.com/'
            sheet.merge_cells('F3:G3')
            sheet.conditional_formatting.add('C3', CellIsRule(operator='greaterThan', formula=['5'], fill=PatternFill('solid', bgColor='FF0000')))
            choice = DataValidation(type='list', formula1='"1,2"')
            choice.add('D3')
            sheet.add_data_validation(choice)
        self.costs(more)
        self.inside(sheet1=lambda text: text.replace('</worksheet>', '<extLst><ext uri="{05C60535-1F16-4fd2-B633-F4F36F0B64E0}" xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"><x14:sparklineGroups xmlns:xm="http://schemas.microsoft.com/office/excel/2006/main">'
                    '<x14:sparklineGroup><x14:sparklines><x14:sparkline><xm:f>Costs!C2:C4</xm:f><xm:sqref>I2</xm:sqref></x14:sparkline><x14:sparkline><xm:f>Costs!C3:D3</xm:f><xm:sqref>I3</xm:sqref></x14:sparkline></x14:sparklines></x14:sparklineGroup></x14:sparklineGroups></ext></extLst></worksheet>'))
        self.edit(COSTS, 'row 2 = 2026-11-30, Egg, 10, 5')
        sheet, text = self.rows(), self.parts()['xl/worksheets/sheet1.xml'].decode()
        self.assertEqual((sheet['B5'].comment.text, sheet['B4'].comment.text, sheet['B4'].hyperlink.target, str(sheet.merged_cells)), ('from the hill', 'fresh', 'https://example.com/', 'F4:G4'))
        self.assertEqual((re.findall(r'<xm:f>(.*?)</xm:f><xm:sqref>(.*?)<', text)), [('Costs!C3:C5', 'I3'), ('Costs!C4:D4', 'I4')])
        drawn = next(body.decode() for n, body in self.parts().items() if n.endswith('.vml'))
        self.assertEqual(sorted(re.findall(r'<\w+:Row>(\d+)<', drawn)), ['3', '4'])
        self.edit(COSTS, 'delete row 4')
        sheet, text = self.rows(), self.parts()['xl/worksheets/sheet1.xml'].decode()
        self.assertEqual((sheet['B4'].comment.text, sheet['B3'].comment, sheet['B4'].hyperlink, str(sheet.merged_cells), len(sheet.data_validations.dataValidation), len(list(sheet.conditional_formatting))), ('from the hill', None, None, '', 0, 0))
        self.assertEqual((re.findall(r'<xm:f>(.*?)</xm:f><xm:sqref>(.*?)<', text)), [('Costs!C3:C4', 'I3')])
        for empty in ('mergeCells', 'hyperlinks', 'dataValidations'):
            self.assertNotIn(empty, text)

    def test_what_cannot_move_is_said_plainly(self):
        self.costs(lambda sheet: (self.chart(sheet), sheet.__setitem__('G2', ArrayFormula('G2:G4', '=C2:C4*2')), sheet.__setitem__('H2', "=SUM(Costs:Summary!A1)")))
        self.edit(COSTS, 'row 3 = 2026-12-03, Egg, 10, 5')
        self.assertIn('G2', self.sent[-1])
        self.assertEqual(self.binned, [])

    def test_files_written_in_an_unusual_way(self):
        self.costs()
        self.inside(sheet1=lambda text: re.sub(r'<(/?)(?=\w)', r'<\1x:', text).replace('xmlns="', 'xmlns:x="'))
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3')
        self.assertEqual((self.rows()['E6'].value, self.rows(data_only=True)['E6'].value), ('=SUM(E2:E5)', 3441))
        self.costs()
        self.inside(sheet1=lambda text: re.sub(r'<(row|c) r="\w+"', r'<\1', text))
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3', 'C2 = 1500')
        self.assertEqual((self.rows()['E6'].value, self.rows(data_only=True)['E6'].value), ('=SUM(E2:E5)', 3491))

    def test_harder_formulas_are_worked_out(self):
        self.costs(lambda sheet: [sheet.cell(r, 6, f'=IF(E{r}>=400,"high","low")') for r in (2, 3, 4)] + [sheet.cell(6, 1, '=TODAY()-A2')])
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi, 500, 3', 'H1 = =COUNTIF(F2:F5,"high")', 'H2 = VLOOKUP("Tea",B2:E5,4,FALSE)', 'H3 = =IFS(H1>1,"many",TRUE,"few")', 'H4 = =A2+30', 'H5 = =AGGREGATE(9,6,C2:C5)')
        sheet, known = self.rows(), self.rows(data_only=True)
        self.assertEqual([known[c].value for c in ('F2', 'F3', 'F5', 'H1', 'H2', 'H3')], ['high', 'low', 'high', 2, 300, 'many'])
        self.assertEqual((sheet['H3'].value, known['H4'].value, sheet['H5'].data_type), ('=_xlfn.IFS(H1>1,"many",TRUE,"few")', datetime(2026, 12, 31), 's'))       # a date looks like a date
        self.assertIn('=IFS(H1>1', self.sent[-1])
        self.assertIn((datetime.now() - datetime(2026, 12, 1)).days, [known['A7'].value])

    def test_what_waits_for_excel_is_said(self):
        self.costs(lambda sheet: (sheet.__setitem__('G1', '=C2*RAND()'), sheet.__setitem__('G2', '=C3*RAND()')))
        self.inside(sheet1=lambda text: re.sub(r'(<f>C3\*RAND\(\)</f>)<v ?/?>(</v>)?', r'\1<v>7</v>', text))
        self.edit(COSTS, 'C2 = 1500')
        said = self.sent[-1][self.sent[-1].rindex('Saved.'):]
        self.assertIn('G1 wait', said)
        self.assertNotIn('G2', said)
        self.assertEqual(self.rows(data_only=True)['G2'].value, 7)

    def test_a_result_of_today_is_never_old(self):
        self.costs(lambda sheet: sheet.__setitem__('G1', '=TODAY()-A2'))
        self.inside(sheet1=lambda text: re.sub(r'(<f>TODAY\(\)-A2</f>)<v ?/?>(</v>)?', r'\1<v>-99</v>', text))
        self.do(('read', COSTS, '', ''))
        self.assertNotIn('-99', self.sent[-1])
        self.assertIn(f'{(datetime.now() - datetime(2026, 12, 1)).days} (=TODAY()-A2)', self.sent[-1])

    def test_results_from_excel_stay_unless_something_they_use_changes(self):
        def more(sheet):
            sheet['G1'], sheet['G2'], sheet['G3'], sheet['G4'] = '=SUMIF(B2:B4,"Tea",C2:C4)', '=G1+1', '=SUMIF(D2:D4,1,D2:D4)', '=IF(D2=1,"one","more")'
        self.costs(more)
        with zipfile.ZipFile(self.trip / 'costs.xlsx') as z:            # as if Excel had saved it
            parts = {n: z.read(n).decode() for n in z.namelist()}
        for cell, kind, value in (('G1', '', '300'), ('G2', '', '301'), ('G3', '', '2'), ('G4', ' t="str"', 'one'), ('E5', '', '1941')):
            parts['xl/worksheets/sheet1.xml'] = re.sub(rf'<c r="{cell}"([^>]*)>(<f>.*?</f>)<v ?/?>(</v>)?', rf'<c r="{cell}"\1{kind}>\2<v>{value}</v>', parts['xl/worksheets/sheet1.xml'])
        parts['xl/worksheets/sheet2.xml'] = re.sub('(<f>.*?</f>)<v ?/?>(</v>)?', r'\1<v>1941</v>', parts['xl/worksheets/sheet2.xml'])

        def fresh():
            with zipfile.ZipFile(self.trip / 'costs.xlsx', 'w') as z:
                for n, t in parts.items():
                    z.writestr(n, t)
        seen = lambda sheet='Costs': [self.rows(sheet, data_only=True)[c].value for c in ('G1', 'G2', 'G3', 'G4')] if sheet == 'Costs' else self.rows(sheet, data_only=True)['A1'].value
        for change, results, summary in (('H1 = hello', [300, 301, 2, 'one'], 1941), ('D2 = 2', [300, 301, 1, 'more'], 3391), ('C4 = 400', [400, 401, 2, 'one'], 2041),
                                         ('row 7 = hello', [300, 301, 2, 'one'], 1941), ('row 3 = 2026-12-03, Tea, 5, 1', None, 1946)):
            fresh()
            self.edit(COSTS, change)
            if change.startswith('row 3'):          # G3 and G4 moved down
                self.assertEqual([self.rows(data_only=True)[c].value for c in ('G1', 'G2', 'G4', 'G5')], [305, 306, 3, 'one'], change)
            else:
                self.assertEqual(seen(), results, change)
            self.assertEqual(seen('Summary'), summary, change)
        self.assertEqual(self.rows()['G1'].value, '=SUMIF(B2:B5,"Tea",C2:C5)')

    def test_only_the_cell_changes_in_any_file(self):
        self.costs()
        before = self.parts()
        self.edit(COSTS, 'B2 = Brown rice')
        self.assertEqual([n for n, body in self.parts().items() if before.get(n) != body], ['xl/worksheets/sheet1.xml'])

    def test_odd_but_healthy_files(self):
        self.costs(lambda sheet: sheet.cell(1, 7, "=SUBTOTAL(109,[Column'[])"))
        with zipfile.ZipFile(self.trip / 'costs.xlsx', 'a') as z:
            z.writestr('xl/', '')
        self.edit(COSTS, 'C2 = 1500')
        self.assertEqual(self.rows()['C2'].value, 1500)
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi')
        self.assertIn('G1', self.sent[-1])
        self.assertNotIn('Traceback', self.sent[-1])

    def test_plain_words_for_mistakes_in_a_sheet(self):
        self.costs(lambda sheet: sheet.merge_cells('A5:B5'))
        for line, answer in (('five = 5', 'B5 = 1450'), ('Food!B2 = 5', 'Costs, Summary'), ('B5 = x', 'A5'), ('C2 = 1450', 'already')):
            self.edit(COSTS, line)
            self.assertIn(answer, self.sent[-1])
        self.assertEqual(self.binned, [])

    def test_a_file_that_is_open_somewhere_stays_as_it_was(self):
        self.costs()
        before = (self.trip / 'costs.xlsx').read_bytes()

        def busy(path):
            raise PermissionError('open in another program')
        self.files.recycle = busy
        self.edit(COSTS, 'G2 = hello')
        self.assertIn('another program', self.sent[-1])
        self.assertEqual((self.trip / 'costs.xlsx').read_bytes(), before)
        self.assertNotIn('~', ''.join(self.names()))

    def test_sums_are_read_even_when_no_program_worked_them_out(self):
        self.costs(lambda sheet: [sheet.cell(1, 7, '=ROUND(AVERAGE(C2:C9)/2, 1)'), sheet.cell(2, 7, '=C2/B9'), sheet.cell(3, 7, '=G3+1'), sheet.cell(4, 7, '=COUNT(A1:E1)'),
                                  sheet.cell(5, 7, '=9**9**9**9'), sheet.cell(6, 7, '=MAX(C2:C4)-MIN(C2,C9)')])
        text = self.files.text(self.trip / 'costs.xlsx')[0]
        self.assertIn('5: Total |  |  |  | 1941 (=SUM(E2:E4)) |  | =9**9**9**9', text)
        self.assertIn('1: 1941 (=Costs!E5)', text)
        for part in ('307.6 (=ROUND(', '| #DIV/0! (=C2/B9)', '| =G3+1', '0 (=COUNT(A1:E1))', '0 (=MAX(C2:C4)-MIN(C2,C9))'):
            self.assertIn(part, text)

    def test_a_cell_far_away_does_not_stop_everything(self):
        self.costs(lambda sheet: sheet.cell(1048576, 16384, 'far'))
        start = time.monotonic()
        self.assertIn('4: 2026-12-09 | Tea', self.files.text(self.trip / 'costs.xlsx')[0])
        self.edit(COSTS, 'C2 = 1500')
        self.assertEqual(self.rows()['C2'].value, 1500)
        self.edit(COSTS, 'row 5 = 2026-12-31, Taxi')
        self.assertIn('far', self.sent[-1])
        self.assertLess(time.monotonic() - start, 10)

    def test_a_row_through_a_larger_cell(self):
        self.costs(lambda sheet: sheet.merge_cells('B2:B4'))
        self.edit(COSTS, 'row 3 = 2026-12-31, Taxi, 500, 3')
        self.assertIn('larger cell', self.sent[-1])
        self.edit(COSTS, 'row 3 = 2026-12-31, , 500, 3')
        sheet = self.rows()
        self.assertEqual(([str(r) for r in sheet.merged_cells.ranges], sheet['C3'].value, sheet['E3'].value), (['B2:B5'], 500, '=C3*D3'))

    def test_words_of_the_layout_are_not_text(self):
        self.letter('<w:p><w:r><w:drawing><wp:align>center</wp:align></w:drawing></w:r><w:r><w:t>Hello</w:t><w:tab/><w:t>you</w:t></w:r><w:del><w:r><w:delText>gone</w:delText></w:r></w:del></w:p>')
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0], 'Hello\tyou')

    def test_a_long_balance_is_worked_out(self):
        book = openpyxl.Workbook()
        book.active.append([5])
        for r in range(2, 3001):
            book.active.append([f'=A{r - 1}+1'])
        book.save(self.trip / 'long.xlsx')
        self.assertIn('3000: 3004 (=A2999+1)', self.files.text(self.trip / 'long.xlsx')[0])


for name in [n for n in dir(test_files.Folder) if n.startswith('test')]:
    setattr(Office, name, None)             # those run in test_files.py

if __name__ == '__main__':
    unittest.main()
