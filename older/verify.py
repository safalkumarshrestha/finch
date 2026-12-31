"""Run from an extracted Finch distribution. Does not launch desktop apps."""
import sys,shutil,subprocess
from pathlib import Path
base=Path(__file__).resolve().parent
def run(*args):
    subprocess.run(args,cwd=base,check=True)
if __name__=='__main__':
    run(sys.executable,'-m','unittest','discover')
    node=shutil.which('node')
    if not node:sys.exit('Install Node.js 20+ to run the JavaScript tests.')
    for subdir in ('Portable','Browser'):
        for js in sorted((base/subdir).glob('*.js')):run(node,'--check',str(js))
    for js in sorted((base/'tests').glob('test_*.js')):run(node,str(js))
    print('Available checks passed. See unittest output for optional skips. No live hardware or mobile builds tested.')
