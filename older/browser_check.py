"""Optional real DOM smoke test, using only the bundled practice page on loopback."""
from pathlib import Path
import threading
import os
import portable

def main():
    from playwright.sync_api import sync_playwright
    js=(Path(__file__).parent/'Browser'/'fields.js').read_text()
    with portable.serve(port=0) as server, sync_playwright() as pw:
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            origin='http://'+server.host
            with pw.chromium.launch(executable_path=os.getenv('FINCH_CHROMIUM')) as browser:
                page=browser.new_page()
                page.set_default_timeout(5000)
                errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.goto(origin+'/')
                page.locator('#examples button').first.wait_for()
                page.fill('#command','priority task: Check form')
                page.click('#preview')
                page.click('#start')
                page.get_by_text('Verified 2 local changes.',exact=True).wait_for()
                page.goto(origin+'/practice.html')
                def call(**r):
                    data=page.evaluate('(request)=>{'+js+'\nreturn finchPage(request);}',r)
                    assert data and 'error' not in data,data
                    return data
                info=call(mode='scan')
                assert len(info['items'])==3,info
                goals=[dict(id=i['id'],kind=i['kind'],label=i['label'],goal={'checkbox':True,'select':'Author','search':'Mars'}[i['kind']]) for i in info['items']]
                scope=info['scope']
                before=call(mode='preview',scope=scope,goals=goals)['before']
                for g,v in zip(goals,before):g['before']=v
                page.click('#move')
                for n in range(3):
                    call(mode='apply',scope=scope,goals=goals,index=n)
                    call(mode='verify',scope=scope,goals=goals,index=n+1)
                assert page.inner_text('#summary')=='Mars · Author · Compact'
                assert not errors,errors
                print("Chromium DOM checks passed. Extension permissions require manual browser testing.")
        finally:
            server.shutdown()
if __name__=='__main__':main()
