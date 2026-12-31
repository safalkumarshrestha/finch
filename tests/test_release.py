import unittest,re,json,tempfile,zipfile
from pathlib import Path
from finch import assistant
from tools import build_app,compare_tokens
class Packaging(unittest.TestCase):
    def test_one_version_everywhere(self):
        for name,where in {'README.md':r'^# Finch (\S+)','older/README.txt':r'^FINCH (\S+)','older/Browser/manifest.json':r'"version": "(.+?)"','older/Browser/README.txt':r'^FINCH (\S+)','older/Native/README.txt':r'^FINCH (\S+)',
                           'older/Native/Android/app/build.gradle':r"versionName '(.+?)'",'older/Native/iOS/project.yml':r'MARKETING_VERSION: "(.+?)"'}.items():
            with self.subTest(name):
                found=re.search(where,(build_app.HERE/name).read_text(encoding='utf-8-sig'))
                self.assertEqual(found and found[1],assistant.VERSION)
    def test_the_main_folder_stays_tidy(self):
        self.assertEqual([p.name for kind in ('*.py','*.js','*.json') for p in build_app.HERE.glob(kind)],[])
    def test_the_readme_names_only_what_is_there(self):
        text=(build_app.HERE/'README.md').read_text(encoding='utf-8')
        names={p.name for d in ('finch','tools') for p in (build_app.HERE/d).rglob('*')}      # the diagrams give only the name
        for name in set(re.findall(r'[\w/.-]+\.(?:py|cmd|json|txt|md)\b|\b[A-Z][a-z]+/(?=`)',text))-{'providers.json'}:
            with self.subTest(name): self.assertTrue((build_app.HERE/name).exists() or name in names)
        headings={re.sub(r'[^\w -]','',h).lower().replace(' ','-') for h in re.findall(r'^#+ (.+)$',text,re.M)}
        self.assertLessEqual(set(re.findall(r'\]\(#([^)]+)\)',text)),headings)

    def test_the_page_says_what_the_readme_says(self):
        """docs/index.html repeats numbers and names files, so a new measurement or a moved file must reach it too."""
        page=(build_app.HERE/'docs/index.html').read_text(encoding='utf-8')
        rows=re.findall(r'\| ([\d,]+) \| ([\d,]+) \| \**\$0(\.\d+)\** \| \**\$0(\.\d+)\** \|',(build_app.HERE/'README.md').read_text(encoding='utf-8'))
        self.assertEqual(len(rows),10)
        for row in rows:
            with self.subTest(row): self.assertIn(', '.join(n.replace(',','') for n in row)+']',page)
        self.assertIn(f'Finch {assistant.VERSION}.',page)
        for path in set(re.findall(r"'(finch/[\w/.]+)'\]|blob/main/([^\"]+)",page)):
            with self.subTest(path): self.assertTrue((build_app.HERE/(path[0] or path[1])).exists())
        self.assertFalse(re.search(r'(?:src=|url\(|@import|<link[^>]+href=)["\' ]*(?:https?:)?//',page),'the page loads something from outside')

    def test_undone_work_never_counts_as_right(self):
        compare_tokens.check()
    def test_no_fixed_keys_or_passwords(self):
        """Keys come from the settings or the environment. Even the tests make up a new one each time."""
        known=r'sk-[A-Za-z0-9]|AIza[\w-]{20}|hf_[A-Za-z0-9]{16}|gh[pousr]_[A-Za-z0-9]{16}|github_pat_|AKIA[0-9A-Z]{16}|gsk_[A-Za-z0-9]{16}|xox[abp]-|BEGIN [A-Z ]*PRIVATE KEY'
        given=r"""(?i)(?:api_?key|password|passwd|secret|token)['"]?\]?\s*[:=]\s*['"][^'"\s]+['"]"""
        for path in sorted(p for kind in ('*.py','*.js','*.json','*.yml','*.cmd','*.gradle','*.swift','*.java','*.html') for p in build_app.HERE.rglob(kind)):
            if path.name=='test_release.py' or {'.venv','build','dist','__pycache__'}&set(path.relative_to(build_app.HERE).parts):
                continue
            for number,line in enumerate(path.read_text(encoding='utf-8',errors='replace').splitlines(),1):
                found=re.search(rf'(?<![A-Za-z])(?:{known})',line) or re.search(given,line)
                with self.subTest(path.name,line=number): self.assertIsNone(found,f'{path.name}:{number} {found and found[0]}')
    def test_desktop_build_inputs_and_portable_zip(self):
        self.assertIn('faster_whisper',build_app.COLLECT_DATA)
        for item in build_app.DATA:
            self.assertTrue((build_app.HERE/item).exists(),item)
        with tempfile.TemporaryDirectory() as folder:
            out=build_app.package_portable(Path(folder))
            self.assertTrue(out.is_file())
            with zipfile.ZipFile(out) as zf:
                names=set(zf.namelist())
                self.assertIn('Finch-Portable/index.html',names)
                self.assertIn('Finch-Portable/app.js',names)
