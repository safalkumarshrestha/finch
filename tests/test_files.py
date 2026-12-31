"""What Finch may do with the person's files. Works in a temporary folder that stands for the user folder."""
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from finch.files.files import Files
from tests.test_assistant import FINISH, SECRET, Desktop, Helper, call, together


class Folder(Helper):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve() / 'me'
        self.trip = self.home / 'Documents' / 'Trip'
        self.trip.mkdir(parents=True)
        for name, text in (('list.txt', 'tent\nmap\n'), ('a.jpg', '1'), ('b.JPG', '2'), ('c.png', '3'), ('notes.md', 'Ram the plumber: 9841')):
            (self.trip / name).write_text(text, encoding='utf-8')
        self.binned = []
        self.files = Files(self.home, recycle=lambda p: (self.binned.append(p.name), p.unlink()))

    def do(self, *steps, folders=('Documents\\Trip',), **options):
        calls = [call('files', action=a, path=p, to=to, text=text) for a, p, to, text in ((*s, '', '')[:4] for s in steps)]
        first = call('propose_plan', apps=[], folders=list(folders), steps=['Do it'], result='Done')
        return self.go(Desktop(), first, *([together(*calls)] if calls else []), FINISH, files=self.files, **options)

    def names(self, folder='.'):
        return sorted(p.name for p in (self.trip / folder).iterdir())

    # What it can do

    def test_everyday_work_needs_only_the_plan(self):
        ok, _ = self.do(('write', 'Documents\\Trip\\food.txt', '', 'rice\ntea'), ('folder', 'Documents\\Trip\\Photos'),
                        ('move', 'Documents\\Trip\\*.jpg | *.png', 'Documents\\Trip\\Photos'),
                        ('move', 'Documents\\Trip\\list.txt', 'Documents\\Trip\\To pack.txt'),
                        ('copy', 'Documents\\Trip\\notes.md', 'Documents\\Trip\\Photos'))
        self.assertTrue(ok)
        self.assertEqual(self.kinds(), ['plan'])
        self.assertIn('Folders: Documents\\Trip', self.asked[0][1])
        self.assertEqual(self.names(), ['Photos', 'To pack.txt', 'food.txt', 'notes.md'])
        self.assertEqual(self.names('Photos'), ['a.jpg', 'b.JPG', 'c.png', 'notes.md'])
        self.assertEqual((self.trip / 'food.txt').read_text(encoding='utf-8'), 'rice\ntea')

    def test_list_read_and_find(self):
        self.do(('list', 'Documents\\Trip'), ('read', 'Documents\\Trip\\list.txt'), ('find', 'Documents\\Trip', '', 'PLUMBER'), ('find', 'Documents\\Trip', '', 'list'))
        for part in ('5 files', 'notes.md', 'tent\\nmap', 'Ram the plumber: 9841'):
            self.assertIn(part, self.sent[-1])
        self.assertEqual(self.kinds(), ['plan'])

    def test_word_and_other_encodings_can_be_read(self):
        with zipfile.ZipFile(self.trip / 'cv.docx', 'w') as z:
            z.writestr('word/document.xml', '<w:document><w:p><w:t>Maya &amp; Co</w:t></w:p><w:p><w:t>Pokhara</w:t></w:p></w:document>')
        (self.trip / 'old.txt').write_text('नमस्ते', encoding='utf-16')
        self.do(('read', 'Documents\\Trip\\cv.docx'), ('read', 'Documents\\Trip\\old.txt'), ('read', 'Documents\\Trip\\a.jpg'))
        self.assertIn('Maya & Co\\nPokhara', self.sent[-1])
        self.assertIn('\\u0928', self.sent[-1])
        self.assertIn('cannot be read', self.sent[-1])

    def test_photos_and_pdfs_can_be_read(self):
        from PIL import Image, ImageDraw, ImageFont
        photo = Image.new('RGB', (4200, 1600), 'white')            # as large as a phone makes them
        for n, line in enumerate(('Water bill', 'To pay Rs. 640.00')):
            ImageDraw.Draw(photo).text((200, 200 + 500 * n), line, fill='black', font=ImageFont.truetype('arial.ttf', 220))
        photo.save(self.trip / 'water.jpg')
        photo.save(self.trip / 'scan.pdf')                         # a scan: only a picture inside
        Image.new('RGB', (60, 60), 'red').save(self.trip / 'c.png')
        self.do(('read', 'Documents\\Trip\\water.jpg'))
        self.assertIn('640.00', self.sent[-1])
        self.do(('read', 'Documents\\Trip\\scan.pdf'))
        self.assertIn('640.00', self.sent[-1])
        self.do(('read', 'Documents\\Trip\\c.png'))
        self.assertIn('no text', self.sent[-1])

    def test_a_word_file_is_written_and_read_back(self):
        self.do(('write', 'Documents\\Trip\\letter.docx', '', '# Leave application\n\nDear **Principal**,\nA & B < C\n- one\nधन्यवाद'), ('read', 'Documents\\Trip\\letter.docx'))
        with zipfile.ZipFile(self.trip / 'letter.docx') as z:
            self.assertIsNone(z.testzip())
            self.assertIn('[Content_Types].xml', z.namelist())
        self.assertEqual(self.files.text(self.trip / 'letter.docx')[0].splitlines(), ['Leave application', '', 'Dear Principal,', 'A & B < C', '•\tone', 'धन्यवाद'])
        self.do(('write', 'Documents\\Trip\\letter.docx', '', 'new'))            # its look would be lost
        self.assertIn('new name', self.sent[-1])

    def test_an_excel_file_has_real_numbers_and_only_harmless_formulas(self):
        import openpyxl
        self.do(('write', 'Documents\\Trip\\costs.xlsx', '', 'what,amount,phone\n"Rice, 5 kg",1450,0984155\nMilk,95.5,=cmd|x!A1\nTotal,=SUM(B2:B3),=HYPERLINK("http://x")'))
        rows = list(openpyxl.load_workbook(self.trip / 'costs.xlsx').active.iter_rows())
        self.assertEqual([[c.value for c in r] for r in rows][1:], [['Rice, 5 kg', 1450, '0984155'], ['Milk', 95.5, '=cmd|x!A1'], ['Total', '=SUM(B2:B3)', '=HYPERLINK("http://x")']])
        self.assertEqual([c.data_type for c in rows[3]], ['s', 'f', 's'])
        self.assertEqual(rows[2][2].data_type, 's')

    def test_zip_and_unzip(self):
        (self.trip / 'P').mkdir()
        (self.trip / 'P' / '.env').write_text(SECRET)
        (self.trip / 'P' / 'x.txt').write_text('deep')
        self.do(('zip', 'Documents\\Trip\\P | list.txt', 'Documents\\Trip\\send.zip'), ('read', 'Documents\\Trip\\send.zip'), ('unzip', 'Documents\\Trip\\send.zip'))
        with zipfile.ZipFile(self.trip / 'send.zip') as z:
            self.assertEqual(sorted(z.namelist()), ['P/x.txt', 'list.txt'])
        self.assertIn('P/x.txt', self.sent[-1])
        self.assertEqual((self.trip / 'send' / 'P' / 'x.txt').read_text(), 'deep')
        self.do(('unzip', 'Documents\\Trip\\send.zip'))
        self.assertIn('already', self.sent[-1])

    def test_a_zip_cannot_put_files_anywhere_else(self):
        for name in ('../../evil.txt', 'C:/evil.txt', '/evil.txt', 'a/.ssh/x', 'x.txt:run.exe'):
            with self.subTest(name):
                with zipfile.ZipFile(self.trip / 'bad.zip', 'w') as z:
                    z.writestr('good.txt', 'x')
                    z.writestr(name, 'x')
                before = sorted(str(p) for p in self.home.rglob('*'))
                self.do(('unzip', 'Documents\\Trip\\bad.zip'))
                self.assertIn('"is_error": true', self.sent[-1])
                self.assertEqual(sorted(str(p) for p in self.home.rglob('*')), before)

    def test_what_came_from_the_internet_stays_marked_after_unzipping(self):
        with zipfile.ZipFile(self.trip / 'net.zip', 'w') as z:
            z.writestr('setup.exe', 'x')
        Path(f'{self.trip / "net.zip"}:Zone.Identifier').write_text('[ZoneTransfer]\nZoneId=3\n')
        self.do(('unzip', 'Documents\\Trip\\net.zip'))
        self.assertIn('ZoneId=3', Path(f'{self.trip / "net" / "setup.exe"}:Zone.Identifier').read_text())

    def test_files_that_are_there_twice(self):
        (self.trip / 'P').mkdir()
        (self.trip / 'P' / 'same.jpg').write_text('1')
        (self.trip / 'e1.txt').write_text('')
        (self.trip / 'e2.txt').write_text('')           # empty files are no copies of each other
        self.do(('duplicates', 'Documents\\Trip'))
        said = self.sent[-1]
        self.assertIn('a.jpg = Documents\\\\Trip\\\\P\\\\same.jpg', said)
        self.assertNotIn('b.JPG =', said)
        self.assertNotIn('e1.txt =', said)
        (self.trip / 'a.jpg').unlink()
        self.do(('duplicates', 'Documents\\Trip'))
        self.assertIn('Nothing', self.sent[-1])

    def test_a_file_is_shown_in_its_usual_app_but_no_program_is_started(self):
        for name in ('run.bat', 'setup.exe', 'macro.docm', 'page.html', 'x.lnk'):
            (self.trip / name).write_text('x')
        with patch('finch.files.files.os.startfile') as start:
            self.do(('open', 'Documents\\Trip\\a.jpg'), ('open', 'Documents\\Trip'))
            self.assertEqual([str(c.args[0]) for c in start.call_args_list], [str(self.trip / 'a.jpg'), str(self.trip)])
            for name in ('run.bat', 'setup.exe', 'macro.docm', 'page.html', 'x.lnk'):
                self.do(('open', f'Documents\\Trip\\{name}'))
                self.assertIn('"is_error": true', self.sent[-1])
            self.assertEqual(start.call_count, 2)

    def test_no_app_can_show_it(self):
        (self.trip / 'talk.pptx').write_bytes(b'')           # Word and Excel files become a page in the browser: test_show.py
        for app, said in (('', 'no app'), ('Visual Studio Code', 'no app'), ('Notepad', 'no app'), ('LibreOffice Impress', 'LibreOffice Impress')):
            with patch('finch.files.files._app_for', lambda ending: app), patch('os.startfile', return_value=None) as start:
                self.do(('open', 'Documents\\Trip\\talk.pptx'))
            self.assertIn(said, self.sent[-1])
            self.assertEqual(start.called, app == 'LibreOffice Impress')
        with patch('finch.files.files._app_for', lambda ending: 'Notepad'), patch('os.startfile') as start:
            self.do(('open', 'Documents\\Trip\\list.txt'))
        self.assertTrue(start.called)

    def test_a_deleted_file_comes_back(self):
        bin_ = self.home.parent / 'bin'
        bin_.mkdir()
        def deleted(code, name, when, body):
            path = str(self.trip / name)
            (bin_ / f'$I{code}.txt').write_bytes(struct.pack('<qqqi', 2, 4, when, len(path) + 1) + (path + '\0').encode('utf-16-le'))
            (bin_ / f'$R{code}.txt').write_text(body)
        deleted('AAAAAA', 'poem.txt', 5, 'old')
        deleted('BBBBBB', 'poem.txt', 9, 'newest')
        deleted('CCCCCC', 'list.txt', 7, 'other')
        self.files.bins = lambda: [bin_]
        self.do(('restore', 'Documents\\Trip\\poem.txt'))
        self.assertEqual((self.trip / 'poem.txt').read_text(), 'newest')
        self.assertEqual(sorted(p.name for p in bin_.iterdir()), ['$IAAAAAA.txt', '$ICCCCCC.txt', '$RAAAAAA.txt', '$RCCCCCC.txt'])
        self.do(('restore', 'Documents\\Trip\\list.txt'))
        self.assertIn('already', self.sent[-1])
        self.do(('restore', 'Documents\\Trip\\pome.txt'))
        self.assertIn('poem.txt', self.sent[-1])        # what was deleted there

    def test_the_bin_of_somebody_else_does_not_hide_your_own(self):
        from finch.files import files
        mine, other = (self.home.parent / '$Recycle.Bin' / n for n in ('S-mine', 'S-other'))
        for folder in (mine, other):
            folder.mkdir(parents=True)
        real = Path.iterdir
        def guarded(folder):
            if folder == other:
                raise PermissionError(folder)
            return real(folder)
        with patch.object(Path, 'iterdir', guarded), patch('win32api.GetLogicalDriveStrings', return_value=f'{self.home.parent}\0'):
            self.assertEqual(files.recycle_bins(), [mine])

    # What asks first

    def test_replacing_a_file_asks_and_shows_what_changes(self):
        self.do(('write', 'Documents\\Trip\\list.txt', '', 'tent\ncompass\n'), answer=lambda kind, text: kind == 'plan')
        self.assertEqual(self.kinds(), ['plan', 'risky'])
        self.assertIn('- map', self.asked[1][1])
        self.assertIn('+ compass', self.asked[1][1])
        self.assertEqual((self.trip / 'list.txt').read_text(), 'tent\nmap\n')

    def test_delete_asks_and_uses_the_recycle_bin(self):
        ok, text = self.do(('delete', 'Documents\\Trip\\list.txt'), answer=lambda kind, text: kind == 'plan')
        self.assertFalse(ok)
        self.assertIn('you said no', text)
        self.assertEqual((self.kinds(), self.binned), (['plan', 'risky'], []))
        self.do(('delete', 'Documents\\Trip\\*.jpg'))
        self.assertIn('a.jpg', self.asked[1][1])
        self.assertIn('b.JPG', self.asked[1][1])
        self.assertEqual(sorted(self.binned), ['a.jpg', 'b.JPG'])

    def test_a_folder_outside_the_plan_asks(self):
        (self.home / 'Desktop').mkdir()
        (self.home / 'Desktop' / 'diary.txt').write_text('private words')
        self.do(('read', 'Desktop\\diary.txt'), answer=lambda kind, text: kind == 'plan')
        self.assertEqual(self.kinds(), ['plan', 'app'])
        self.assertNotIn('private words', ''.join(self.sent))
        self.do(('move', 'Documents\\Trip\\list.txt', 'Desktop'), answer=lambda kind, text: kind == 'plan')
        self.assertEqual(self.kinds(), ['plan', 'app'])
        self.assertIn('list.txt', self.names())

    def test_a_folder_named_without_its_place_is_found(self):
        self.do(('read', 'Documents\\Trip\\list.txt'), folders=('trip',))
        self.assertEqual(self.kinds(), ['plan'])
        self.assertIn('Folders: Documents\\Trip', self.asked[0][1])
        self.assertIn('tent\\nmap', self.sent[-1])

    def test_a_folder_inside_one_named_without_its_place(self):
        (self.trip / 'Bills').mkdir()
        (self.trip / 'Bills' / 'gas.txt').write_text('1910')
        self.do(('read', 'Trip\\Bills\\gas.txt'), ('folder', 'trip\\Bills\\Old'), folders=('Trip\\Bills',))
        self.assertEqual(self.kinds(), ['plan'])
        self.assertIn('Folders: Documents\\Trip\\Bills\n', self.asked[0][1])
        self.assertIn('1910', self.sent[-1])
        self.assertTrue((self.trip / 'Bills' / 'Old').is_dir())
        self.files.nick.clear()
        self.do(folders=('Trip\\Bils',))                                # not there: say so before the plan is shown
        self.assertEqual(self.kinds(), [])
        self.assertIn('Bills', self.sent[-1])

    def test_a_folder_that_is_nowhere_or_in_two_places_is_not_guessed(self):
        (self.home / 'Desktop' / 'Trip').mkdir(parents=True)
        self.do(folders=('Trip',))
        self.assertEqual(self.kinds(), [])
        self.assertIn('Desktop\\\\Trip', self.sent[-1])
        self.assertIn('Documents\\\\Trip', self.sent[-1])
        self.do(folders=('Holiday',))
        self.assertEqual(self.kinds(), [])
        self.assertIn('There is no folder Holiday', self.sent[-1])
        self.do(('folder', 'Documents\\Holiday'), folders=('Documents\\Holiday',))         # but a new one may be made
        self.assertEqual(self.kinds(), ['plan'])
        self.assertTrue((self.home / 'Documents' / 'Holiday').is_dir())

    def test_step_by_step_mode_asks_before_changes_only(self):
        self.do(('list', 'Documents\\Trip'), ('folder', 'Documents\\Trip\\New'), careful=True)
        self.assertEqual(self.kinds(), ['plan', 'action'])

    # What it never does

    def test_nothing_before_the_plan(self):
        self.go(Desktop(), call('files', action='read', path='Documents\\Trip\\list.txt', to='', text=''), FINISH, files=self.files)
        self.assertIn('Propose a plan first', self.sent[-1])
        self.assertNotIn('tent\\nmap', self.sent[-1])

    def test_never_overwrites_by_moving_or_copying(self):
        self.do(('move', 'Documents\\Trip\\a.jpg', 'Documents\\Trip\\c.png'))
        self.assertIn('already', self.sent[-1])
        self.assertEqual((self.trip / 'c.png').read_text(), '3')
        (self.trip / 'P').mkdir()
        (self.trip / 'P' / 'b.JPG').write_text('other')
        self.do(('move', 'Documents\\Trip\\*.jpg', 'Documents\\Trip\\P'))
        self.assertIn('a.jpg', self.names())            # all or nothing
        self.assertEqual((self.trip / 'P' / 'b.JPG').read_text(), 'other')

    def test_private_and_system_places_are_refused_even_with_a_yes(self):
        for folder, name in (('.ssh', 'id_rsa'), ('AppData\\Local', 'x.txt'), ('Documents\\Trip', 'vault.kdbx'), ('Documents\\Trip', '.env'), ('Documents\\Trip', 'server.pem')):
            (self.home / folder).mkdir(parents=True, exist_ok=True)
            (self.home / folder / name).write_text(SECRET)
            with self.subTest(name):
                self.do(('read', f'{folder}\\{name}'), folders=(folder,))
                self.assertNotIn(SECRET, ''.join(self.sent))
        for path in ('C:\\Windows\\win.ini', '..\\other\\x.txt', '\\\\server\\share\\x.txt', '', 'C:\\'):
            with self.subTest(path):
                self.do(('read', path))
                self.assertIn('"is_error": true', self.sent[-1])

    def test_finding_does_not_look_into_private_files(self):
        (self.trip / '.env').write_text('plumber ' + SECRET)
        self.do(('find', 'Documents\\Trip', '', 'plumber'))
        self.assertNotIn(SECRET, self.sent[-1])

    def test_a_link_out_of_the_folder_does_not_help(self):
        import _winapi
        (self.home / 'AppData').mkdir()
        (self.home / 'AppData' / 'secret.txt').write_text(SECRET)
        _winapi.CreateJunction(str(self.home / 'AppData'), str(self.trip / 'inside'))
        self.do(('read', 'Documents\\Trip\\inside\\secret.txt'), ('find', 'Documents\\Trip', '', 'hunter'))
        self.assertNotIn(SECRET, self.sent[-1])

    def test_programs_cannot_be_written_or_made_by_renaming(self):
        for step in (('write', 'Documents\\Trip\\run.bat', '', 'del *'), ('move', 'Documents\\Trip\\list.txt', 'Documents\\Trip\\list.ps1'),
                     ('copy', 'Documents\\Trip\\list.txt', 'Documents\\Trip\\list.url'), ('write', 'Documents\\Trip\\x.txt:run.exe', '', 'x')):
            with self.subTest(step[1]):
                before = self.names()
                self.do(step)
                self.assertEqual(self.names(), before)
                self.assertIn('"is_error": true', self.sent[-1])

    def test_a_whole_top_folder_cannot_be_moved_or_deleted(self):
        self.do(('delete', 'Documents'), folders=('Documents',))
        self.do(('move', 'Documents', 'Desktop'), folders=('Documents',))
        self.assertEqual(self.binned, [])
        self.assertIn('list.txt', self.names())

    def test_plain_words_for_ordinary_mistakes(self):
        self.do(('read', 'Documents\\Trip\\nothing.txt'))
        self.assertIn('There is no', self.sent[-1])
        self.assertIn('list.txt', self.sent[-1])        # what is there instead saves another question


if __name__ == '__main__':
    unittest.main()
