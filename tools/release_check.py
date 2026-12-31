"""Run only requested checks. Save a machine-readable report even if some fail."""
import argparse,datetime,json,subprocess,sys,time
from pathlib import Path
from finch.assistant import VERSION
base=Path(__file__).resolve().parents[1]
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--browser',action='store_true',help='Run real Playwright/Chromium DOM smoke test')
    cli.add_argument('--android',action='store_true',help='Build a debug APK using local Gradle')
    cli.add_argument('--ios',action='store_true',help='Build a simulator app with XcodeGen and Xcode')
    args=cli.parse_args()
    jobs={'core':['-m','unittest'],'older':['older/verify.py'],'browser':['older/browser_check.py'],'android':['older/build_mobile.py','android'],'ios':['older/build_mobile.py','ios']}
    report={'version':VERSION,'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':{}}
    failed=False
    for name,cmd in jobs.items():
        if name not in ('core','older') and not getattr(args,name):
            report['checks'][name]={'status':'not requested'}
            continue
        start=time.monotonic()
        result=subprocess.run([sys.executable,*cmd],cwd=base)
        failed|=result.returncode!=0
        report['checks'][name]={'status':'passed' if not result.returncode else 'failed','exit':result.returncode,'seconds':round(time.monotonic()-start,2)}
    path=base/'release-results.json'
    path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(path,flush=True)
    return int(failed)
if __name__=='__main__':sys.exit(main())
