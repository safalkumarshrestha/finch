import unittest,re,json,tempfile,zipfile
from pathlib import Path
import assistant
import build_app
import portable
class Packaging(unittest.TestCase):
    def test_one_version_everywhere(self):
        for name,where in {'README.md':r'^# Finch (\S+)','README.txt':r'^FINCH (\S+)','Browser/manifest.json':r'"version": "(.+?)"','Browser/README.txt':r'^FINCH (\S+)','Native/README.txt':r'^FINCH (\S+)',
                           'Native/Android/app/build.gradle':r"versionName '(.+?)'",'Native/iOS/project.yml':r'MARKETING_VERSION: "(.+?)"'}.items():
            with self.subTest(name):
                found=re.search(where,(build_app.HERE/name).read_text(encoding='utf-8-sig'))
                self.assertEqual(found and found[1],assistant.VERSION)
    def test_the_readme_names_only_what_is_there(self):
        text=(build_app.HERE/'README.md').read_text(encoding='utf-8')
        for name in set(re.findall(r'[\w/.-]+\.(?:py|cmd|json|txt|md)\b|\b[A-Z][a-z]+/(?=`)',text))-{'providers.json'}:
            with self.subTest(name): self.assertTrue((build_app.HERE/name).exists())
        headings={re.sub(r'[^\w -]','',h).lower().replace(' ','-') for h in re.findall(r'^#+ (.+)$',text,re.M)}
        self.assertLessEqual(set(re.findall(r'\]\(#([^)]+)\)',text)),headings)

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
    def test_resources(self):
        web=portable.ROOT
        page=(web/'index.html').read_text(encoding='utf-8')
        ids=re.findall(r'\bid="([^"]+)"',page)
        self.assertEqual(len(ids),len(set(ids)))
        scripts=re.findall(r'<script src="([^"]+)"',page)
        for js in scripts:
            self.assertIn(js,portable.FILES)
            for id in re.findall(r'\$\("([^"]+)"\)',(web/js).read_text(encoding='utf-8')):
                self.assertIn(id,ids)
        cached=json.loads(re.search(r'const files=(\[.+\]);',(web/'sw.js').read_text(encoding='utf-8'))[1])
        self.assertEqual(set(cached),set(portable.FILES)-{'sw.js'})
        for name in cached:
            self.assertTrue((web/name).is_file())
            self.assertRegex(name,r'^[a-z]+[.](html|js|svg|webmanifest)$')
    def test_mobile_resource_paths(self):
        web=portable.ROOT
        android=web.parent/'Native/Android/app'
        path=re.search(r"assets.srcDirs = \['(.+?)'\]",(android/'build.gradle').read_text(encoding='utf-8'))[1]
        self.assertEqual((android/path).resolve(),web)
        ios=web.parent/'Native/iOS'
        path=re.search(r'path: (.+)',(ios/'project.yml').read_text(encoding='utf-8'))[1]
        self.assertEqual((ios/path).resolve(),web)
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
