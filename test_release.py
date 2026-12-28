import unittest,re,json
from pathlib import Path
import portable
class Packaging(unittest.TestCase):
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
