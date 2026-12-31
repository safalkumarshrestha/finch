import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import core as c

class Tests(unittest.TestCase):
    def setUp(self):
        self.d=c.fresh()

    def test_basics(self):
        for a in c.ACTIONS:
            x=c.features(a)
            self.assertEqual(c.plans_for(self.d)[c.best(self.d,x,a in (c.SEARCH,c.NOTE))],[a])

    def test_learn_reload_retain(self):
        tasks=["desk time","sketch time","weekly budget","brainstorm","project files","review session"]
        plans=[["Calculator","Notepad"],["Paint"],["Calculator"],["Notepad"],["File Explorer"],["Downloads","Notepad"]]
        def score(d):
            return sum(c.plans_for(d)[c.best(d,c.features(t),False)]==a for t,a in zip(tasks,plans))
        initial=score(self.d)
        for t,a in zip(tasks,plans):
            self.d=c.teach(self.d,c.features(t),"",a)
        with TemporaryDirectory() as folder:
            p=Path(folder)/"policy.json"
            c.save(p,self.d)
            final=score(c.load(p))
        print(f"Personalized phrase recall {initial}/6 -> {final}/6")
        self.assertEqual(final,6)
        self.assertLess(initial,final)

    def test_reward(self):
        x=c.features("unknown phrase")
        j=c.best(self.d,x,False)
        def prob(d): return c.probs(d["weights"],x,c.eligible(d,False))[j]
        for sign in (-1,1):
            new=c.teach(self.d,x,"",[c.ACTIONS[j]],sign)
            self.assertGreater(sign*(prob(new)-prob(self.d)),0)

    def test_content(self):
        x,y=c.parse("journal: private content")
        d=c.teach(self.d,x,y,[c.NOTE])
        self.assertNotIn(y,str(d))
        self.assertEqual(c.best(d,c.parse("journal: tomorrow")[0],True),6)
        with TemporaryDirectory() as folder:
            paths=[c.run_step(c.NOTE,y,Path(folder)) for _ in range(2)]
            self.assertNotEqual(*paths)
            self.assertEqual(Path(paths[0]).read_text(),y)

    def test_reject(self):
        for plan in [[],["cmd.exe"],["Paint","Paint"],[c.NOTE]]:
            with self.assertRaises(ValueError): c.teach(self.d,c.features("test"),"",plan)

    @patch("core.webbrowser.open")
    def test_search(self,op):
        c.run_step(c.SEARCH,"a & b",None)
        op.assert_called_once_with("https://www.google.com/search?q=a+%26+b")

if __name__=="__main__":
    unittest.main()
