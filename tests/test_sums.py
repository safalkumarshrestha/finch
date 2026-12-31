"""Working out formulas as Excel does. The answers here are Excel's own, from its help pages or from files that it saved."""
import unittest
from datetime import date, datetime

import openpyxl
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.table import Table

from finch.files import sums

ROWS = [['Name', 'Class', 'Marks', 'Paid', 'Day', 'Note'],
        ['Asha', 'A', 78, 1200, datetime(2026, 12, 1), 'ok'],
        ['Bikash', 'B', 45, 800, datetime(2026, 12, 15), None],
        ['Chandra', 'A', 91.5, None, datetime(2027, 1, 3), 'late*'],
        ['Dipa', 'C', 32, 1500, datetime(2026, 11, 30), ''],
        ['Esha', 'B', 60, 950, datetime(2026, 12, 31), 'ok, paid']]
NO = 'left out'


def answer(formula, change=lambda book: None, at='H3', format='General'):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'Class'
    for row in ROWS:
        sheet.append(row)
    book.create_sheet('Other sheet')['B2'] = 7
    change(book)
    sheet[at] = formula
    sheet[at].number_format = format
    return sums.worked_out(book, today=datetime(2026, 12, 31, 18, 30)).get(('Class', sheet[at].row, sheet[at].column), NO)


class Sums(unittest.TestCase):
    def check(self, *pairs, **options):
        for formula, want in pairs:
            with self.subTest(formula):
                got = answer(formula, **options)
                if isinstance(want, float) and isinstance(got, (int, float)):
                    self.assertAlmostEqual(got, want, 6)
                else:
                    self.assertEqual((got, type(got) is bool), (want, type(want) is bool))

    def test_signs(self):
        self.check(('=1+2*3', 7), ('=(1+2)*3', 9), ('=-2^2', 4), ('=2^3^2', 64), ('=10%', .1), ('=200*5%', 10), ('=7/2', 3.5), ('=1/0', '#DIV/0!'), ('="a"&"b"&1', 'ab1'),
                   ('=1=1', True), ('="a"="A"', True), ('=2<>2', False), ('="b">"a"', True), ('=5<"a"', True), ('=.1+.2=.3', True), ('=.5-.4-.1', 0), ('=- 3 + 5', 2),
                   ('="5"+1', 6), ('="x"+1', '#VALUE!'), ('=TRUE+1', 2), ('=1&""', '1'), ('=1/3&""', '0.333333333333333'), ('=100000*3&""', '300000'), ('="say ""hi"""', 'say "hi"'),
                   ('=C2+D4', 78), ('=D4=0', True), ('=D4=""', True), ('=1>=1', True), ("='Other sheet'!B2*2", 14), ('=$C$2', 78), ('=Nowhere!A1', NO), ('=+C2', 78))

    def test_choosing(self):
        self.check(('=IF(C2>=40,"pass","fail")', 'pass'), ('=IF(C5>=40,"pass","fail")', 'fail'), ('=IF(C2>90,1)', False), ('=IF(C2>50,,1)', 0),
                   ('=IF(C2>=80,"A",IF(C2>=60,"B","C"))', 'B'), ('=IF(AND(C2>40,D2>0),"yes","no")', 'yes'), ('=IF(OR(C5>40,D4>0),"yes","no")', 'no'), ('=NOT(C2>40)', False),
                   ('=IFERROR(C2/D4,"-")', '-'), ('=IFERROR(C2,"-")', 78), ('=IF(TRUE,5,1/0)', 5), ('=IF(1/0,1,2)', '#DIV/0!'), ('=_xlfn.IFS(C2>90,"A",C2>70,"B",TRUE,"C")', 'B'),
                   ('=_xlfn.SWITCH(B2,"A","first","B","second","other")', 'first'), ('=CHOOSE(2,"x","y","z")', 'y'), ('=ISBLANK(D4)', True), ('=ISBLANK(F5)', False), ('=ISNUMBER(C2)', True), ('=ISTEXT(A2)', True),
                   ('=ISERROR(1/0)', True), ('=ISNA(VLOOKUP("Zoya",A2:D6,2,FALSE))', True), ('=_xlfn.IFNA(MATCH("Zoya",A2:A6,0),"none")', 'none'), ('=IF("x","a","b")', '#VALUE!'), ('=_xlfn.XOR(TRUE,TRUE)', False))

    def test_lists_of_numbers(self):
        self.check(('=SUM(C2:C6)', 306.5), ('=SUM(C2:C6,10,"5")', 321.5), ('=SUM(A1:D6)', 4756.5), ('=SUM(D:D)', 4450), ('=AVERAGE(D2:D6)', 1112.5), ('=AVERAGE(A2:A6)', '#DIV/0!'), ('=COUNT(A1:F6)', 14),
                   ('=COUNTA(D1:D6)', 5), ('=COUNTBLANK(D2:D6)', 1), ('=MAX(C2:C6)', 91.5), ('=MIN(C2:C6)', 32), ('=MAX(A2:A6)', 0), ('=MEDIAN(C2:C6)', 60), ('=LARGE(C2:C6,2)', 78), ('=SMALL(C2:C6,2)', 45),
                   ('=RANK(C2,C2:C6)', 2), ('=RANK(C2,C2:C6,1)', 4), ('=PRODUCT(2,3,4)', 24), ('=STDEV(1345,1301,1368,1322,1310,1370,1318,1350,1303,1299)', 27.463916), ('=VAR(2,4,4,4,5,5,7,9)', 4.571429),
                   ('=STDEVP(2,4,4,4,5,5,7,9)', 2), ('=SUMPRODUCT(C2:C3,D2:D3)', 129600), ('=SUMPRODUCT((B2:B6="A")*C2:C6)', 169.5), ('=SUMPRODUCT(--(C2:C6>=60))', 3), ('=MODE(5.6,4,4,3,2,4)', 4),
                   ('=SUBTOTAL(9,C2:C6)', 306.5), ('=SUBTOTAL(3,A2:A6)', 5), ('=SUM(C2:C6 C3:D3)', 45), ('=SUM(1/0,2)', '#DIV/0!'), ('=SUM()', NO), ('=SUM(LARGE(C2:C6,{1,2}))', 169.5), ('=LARGE(C2:C6,9)', '#NUM!'))

    def test_only_those_that(self):
        self.check(('=SUMIF(B2:B6,"A",C2:C6)', 169.5), ('=SUMIF(C2:C6,">=60")', 229.5), ('=SUMIF(C2:C6,">="&C6,D2:D6)', 2150), ('=SUMIF(B:B,"a",C:C)', 169.5), ('=COUNTIF(A2:A6,"*sha")', 2), ('=COUNTIF(A2:A6,"?ipa")', 1),
                   ('=COUNTIF(F2:F6,"late~*")', 1), ('=COUNTIF(F2:F6,"")', 2), ('=COUNTIF(F2:F6,"INV-001")', 0), ('=COUNTIF(F2:F6,"1/2")', NO), ('=COUNTIF(F2:F6,"<>")', 4), ('=COUNTIF(B2:B6,"<>A")', 3), ('=COUNTIF(C2:C6,45)', 1), ('=SUM(COUNTIF(B2:B6,{"A","C"}))', 3), ('=SUMPRODUCT(1/COUNTIF(B2:B6,B2:B6))', 3), ('=COUNTIF(B2:B6,B2:B6)', 2), ('=COUNTIF(C2:C6,"45")', 1), ('=COUNTIFS(B2:B6,"B",C2:C6,">50")', 1),
                   ('=SUMIFS(D2:D6,B2:B6,"B",C2:C6,">=45")', 1750), ('=AVERAGEIF(B2:B6,"B",C2:C6)', 52.5), ('=AVERAGEIFS(C2:C6,B2:B6,"Z")', '#DIV/0!'), ('=SUMIF(E2:E6,">="&DATE(2026,12,15),D2:D6)', 1750),
                   ('=_xlfn.MAXIFS(C2:C6,B2:B6,"B")', 60), ('=_xlfn.MINIFS(C2:C6,B2:B6,"A")', 78), ('=COUNTIF(E2:E6,"<2026-12-01")', 1), ('=SUMIF(B2:B6,"A",C2)', 169.5), ('=COUNTIFS(B2:B6,"B",C2:C5,">50")', '#VALUE!'))

    def test_looking_up(self):
        self.check(('=VLOOKUP("Chandra",A2:D6,3,FALSE)', 91.5), ('=VLOOKUP("chandra",A2:D6,3,0)', 91.5), ('=VLOOKUP("Ch*",A2:D6,3,0)', 91.5), ('=VLOOKUP("Zoya",A2:D6,3,FALSE)', '#N/A'), ('=VLOOKUP("Chandra",A2:D6,4,FALSE)', 0),
                   ('=VLOOKUP("C",A2:D6,3)', 45), ('=VLOOKUP("Asha",A2:B6,3,0)', '#REF!'), ('=INDEX(A2:A6,MATCH(91.5,C2:C6,0))', 'Chandra'), ('=INDEX(A1:D6,3,2)', 'B'), ('=MATCH("Dipa",A1:A6,0)', 5), ('=MATCH(1,C2:C6,1)', NO),
                   ('=HLOOKUP("Marks",A1:D6,3,FALSE)', 45), ('=_xlfn.XLOOKUP("Esha",A2:A6,D2:D6)', 950), ('=_xlfn.XLOOKUP("Zoya",A2:A6,D2:D6,"nobody")', 'nobody'), ('=ROW()', 3), ('=ROW(B5)', 5), ('=COLUMN(C1)', 3), ('=ROWS(A1:A6)', 6),
                   ('=COLUMNS(A1:D1)', 4), ('=SUM(OFFSET(C1,1,0,2,1))', 123), ('=INDIRECT("C"&2)', 78), ('=LOOKUP(2,{1,2,3},{"a","b","c"})', 'b'), ('=SUM(INDEX(A2:D6,0,3))', 306.5), ('=MAX({1,5;3,2})', 5), ('=C2:C6', 45))

    def test_rounding_and_more(self):
        self.check(('=ROUND(2.5,0)', 3), ('=ROUND(-2.5,0)', -3), ('=ROUND(1.005,2)', 1.01), ('=ROUND(1234,-2)', 1200), ('=ROUNDUP(3.2,0)', 4), ('=ROUNDUP(-3.14159,1)', -3.2), ('=ROUNDDOWN(3.99,0)', 3), ('=INT(-8.9)', -9), ('=TRUNC(-8.9)', -8),
                   ('=ABS(-4)', 4), ('=MOD(-3,2)', 1), ('=MOD(3,-2)', -1), ('=MOD(3,0)', '#DIV/0!'), ('=SQRT(16)', 4), ('=SQRT(-1)', '#NUM!'), ('=POWER(5,2)', 25), ('=PI()', 3.14159265), ('=LN(1)', 0), ('=LOG(8,2)', 3), ('=LOG10(100)', 2), ('=EXP(0)', 1), ('=SIGN(-3)', -1),
                   ('=CEILING(2.5,1)', 3), ('=CEILING(1.5,.1)', 1.5), ('=FLOOR(3.7,2)', 2), ('=_xlfn.CEILING.MATH(24.3,5)', 25), ('=MROUND(10,3)', 9), ('=RADIANS(180)', 3.14159265), ('=QUOTIENT(5,2)', 2), ('=FACT(5)', 120), ('=EVEN(1.5)', 2), ('=ODD(2)', 3))

    def test_text(self):
        self.check(('=LEFT("Kathmandu",3)', 'Kat'), ('=RIGHT("Pokhara",2)', 'ra'), ('=MID("Pokhara",2,3)', 'okh'), ('=LEN("Asha ")', 5), ('=UPPER(A2)', 'ASHA'), ('=LOWER(A2)', 'asha'), ('=PROPER("this is a TITLE")', 'This Is A Title'), ('=TRIM("  a   b ")', 'a b'),
                   ('=CONCATENATE(A2," ",B2)', 'Asha A'), ('=A2&" "&C4', 'Asha 91.5'), ('=CONCATENATE(A2:A6,"!")', 'Bikash!'), ('=_xlfn.TEXTJOIN(", ",TRUE,F2:F6)', 'ok, late*, ok, paid'), ('=SUBSTITUTE("a-b-c","-","+",2)', 'a-b+c'), ('=REPLACE("abcdef",3,2,"*")', 'ab*ef'), ('=FIND("a","Asha")', 4), ('=SEARCH("a","Asha")', 1), ('=FIND("z","Asha")', '#VALUE!'),
                   ('=EXACT("a","A")', False), ('=REPT("*",3)', '***'), ('=VALUE("1,250.50")', 1250.5), ('=VALUE("x")', '#VALUE!'), ('=CHAR(65)', 'A'), ('=CODE("A")', 65), ('=T(5)', ''), ('=N("x")', 0), ('=LEFT(C2,1)', '7'), ('=IF(LEFT(A2)="A","yes","no")', 'yes'))

    def test_dates(self):
        day = lambda y, m, d: (date(y, m, d) - date(1899, 12, 30)).days
        self.check(('=TODAY()', day(2026, 12, 31)), ('=E2+7', day(2026, 12, 8)), ('=E3-E2', 14), ('=TODAY()-E2', 30), ('=DATE(2026,14,1)', day(2027, 2, 1)), ('=DATE(2026,3,0)', day(2026, 2, 28)), ('=YEAR(E4)', 2027), ('=MONTH(E2)', 12), ('=DAY(E3)', 15), ('=WEEKDAY(E2)', 3), ('=WEEKDAY(E2,2)', 2),
                   ('=EDATE(E6,2)', day(2027, 2, 28)), ('=EOMONTH(E2,0)', day(2026, 12, 31)), ('=DATEDIF(E2,E4,"d")', 33), ('=DATEDIF(E2,E4,"m")', 1), ('=NETWORKDAYS(E2,E6)', 23), ('=WORKDAY(E2,5)', day(2026, 12, 8)), ('=E6>E2', True), ('=MAX(E2:E6)', day(2027, 1, 3)), ('=HOUR(NOW())', 18),
                   ('=TEXT(E2,"dd/mm/yyyy")', '01/12/2026'), ('=TEXT(E2,"d mmm yyyy")', '1 Dec 2026'), ('=TEXT(E2,"dddd")', 'Tuesday'), ('=TEXT(1234.5,"#,##0.00")', '1,234.50'), ('=TEXT(.256,"0%")', '26%'), ('=TEXT(7,"000")', '007'), ('=TEXT(TIME(14,5,0),"h:mm AM/PM")', '2:05 PM'), ('=TEXT(1234.5,"Rs #,##0")', NO),
                   ('=TEXT(1234.6,"""Rs ""#,##0")', 'Rs 1,235'), ('=DATE(2026,12,31)-TODAY()&" days"', '0 days'), ('=_xlfn.DAYS(E3,E2)', 14))

    def test_loans(self):
        self.check(('=PMT(8%/12,10,10000)', -1037.032089), ('=FV(6%/12,10,-200,-500,1)', 2581.403374), ('=PV(8%/12,240,500)', -59777.145851), ('=NPER(1%,-100,-1000,10000,1)', 59.673866), ('=NPV(10%,-10000,3000,4200,6800)', 1188.443412), ('=PMT(0,10,1000)', -100),
                   ('=IPMT(10%/12,1,36,8000)', -66.666667), ('=PPMT(10%/12,1,24,2000)', -75.623186))

    def test_names_and_tables(self):
        def more(book):
            book.defined_names['Rate'] = DefinedName('Rate', attr_text="'Other sheet'!$B$2")
            book.defined_names['Tax'] = DefinedName('Tax', attr_text='0.13')
            book['Class'].add_table(Table(displayName='Marks', ref='A1:F6'))
        self.check(('=Rate*2', 14), ('=ROUND(100*(1+Tax),0)', 113), ('=SUM(Marks[Marks])', 306.5), ('=Marks[[#This Row],[Marks]]*2', 90), ('=COUNTIF(Marks[Class],"B")', 2), ('=ROWS(Marks[])', 5), ('=Nothing*2', NO), ('=SUM(Marks[Nothing])', NO), change=more)

    def test_the_total_row_of_a_table(self):
        book = openpyxl.Workbook()
        for row in (['Month', 'Income'], ['Jan', 10], ['Feb', 20], ['Total', '=SUBTOTAL(109,[Income])'], ['', '=SUM([Income])']):
            book.active.append(row)
        book.active.add_table(Table(displayName='T1', ref='A1:B4', totalsRowCount=1))
        found = sums.worked_out(book)
        self.assertEqual((found['Sheet', 4, 2], found.get(('Sheet', 5, 2))), (30, None))         # below the table nobody knows which one it means

    def test_what_it_is_not_sure_of_is_left_out(self):
        self.check(('=RAND()', NO), ('=WEBSERVICE("http://x")', NO), ('=HYPERLINK("http://x")', NO), ("=[1]Sheet1!A1", NO), ('=H3+1', NO), ('=SUM(C2:C6', NO), ('=CUBEVALUE("x","y")', NO), ('=OFFSET(C1,-5,0)', '#REF!'), ('=COUNTIF(A2:A6,"a","b")', NO))
        hidden = lambda book: setattr(book['Class'].row_dimensions[3], 'hidden', True)
        self.check(('=SUBTOTAL(9,C2:C6)', NO), ('=SUM(C2:C6)', 306.5), change=hidden)

    def test_long_chains(self):
        def down(book):
            for r in range(10, 3010):
                book['Class'].cell(r, 8, f'=H{r + 1}+1')
        self.assertEqual(answer('=1', down, at='H3010'), 1)
        book = openpyxl.Workbook()
        for r in range(1, 3001):
            book.active.cell(r, 1, f'=A{r + 1}+1')
        book.active['A3001'] = 1
        self.assertEqual(sums.worked_out(book)['Sheet', 1, 1], 3001)
        book.active['A3001'] = '=A1'                # a circle
        self.assertEqual(sums.worked_out(book), {})

    def test_harmless(self):
        for text in ('=IF(A1>5,"x","y")', '=SUM(B2:B9)', "='My sheet'!A1*2", '=VLOOKUP(A1,Other!A:B,2,0)', '=XLOOKUP(A1,B:B,C:C)', '=A1&" kg"', '=B2*10%'):
            self.assertTrue(sums.harmless(text), text)
        for text in ('=HYPERLINK("http://x")', "=cmd|' /C calc'!A0", '=WEBSERVICE("http://x")', '=[1]Sheet1!A1', "='C:\\x\\[y.xlsx]Sheet1'!A1", '=1+', '=SUM(', '=A1 B', '=', '=CALL("x")', '=IF(A1,"a"', 'SUM(A1)', '=#REF!'):
            self.assertFalse(sums.harmless(text), text)
        self.assertEqual(sums.stored('=XLOOKUP(A1,B:B,C:C)&"IFS("&SUM(A1)'), '=_xlfn.XLOOKUP(A1,B:B,C:C)&"IFS("&SUM(A1)')

    def test_looks_of_numbers(self):
        for value, code, want in ((1234.5, 'General', '1234.5'), (1234.5, '#,##0.00', '1,234.50'), (-5, '0.0', '-5.0'), (.5, '0.00%', '50.00%'), (0, '#,##0;-#,##0;"-"', '-'), (-3, '0;(0)', '(3)'), (1200, '"Rs" #,##0', 'Rs 1,200'), (1200, '[$₹-4009]#,##0.00', '₹1,200.00'),
                                  (46387, 'yyyy-mm-dd', '2026-12-31'), (46387.75, 'dd/mm/yy h:mm', '31/12/26 18:00'), ('hello', '@', 'hello'), ('hello', '0.00', 'hello'), (5, '#,##0_);(#,##0)', '5'), (True, 'General', 'TRUE'), (1e6, '#,##0', '1,000,000'), (0.5, '#.##', '.5'), (12, '[Red]0', '12')):
            self.assertEqual(sums.shown(value, code), want, (value, code))


if __name__ == '__main__':
    unittest.main()
