"""Live, isolated GNU nano benchmark. No user files or current desktop session needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from datetime import date
import csv,json,resource,sys
from openpyxl import Workbook,load_workbook
import workbench as w

def fixture(root,order,num):
    columns=['Stamp','Bucket','Outflow','Account','Reference']
    rows=[columns,['2026-11-05','Food','15.25','Daily','42'],['2026-11-18','Transit','25.10','Daily','55'],
          ['2026-11-22','Food','-2.00','Daily','57'],['2026-12-01','Excluded','500','Daily','58']]
    # A new value distribution as well as a new column order on each trial.
    rows[1][2]=f'{15+num}.25'
    rows[2][2]=f'{25+num}.10'
    for record in rows[1:]:record[3]='Ledger '+str(num)
    data=[[r[i] for i in order] for r in rows]
    if num%2:
        path=root/f'in-{num}.xlsx'
        b=Workbook()
        for row in data:b.active.append(row)
        b.save(path)
    else:
        path=root/f'in-{num}.csv'
        with path.open('w',newline='') as f:csv.writer(f).writerows(data)
    return path

def benchmark():
    memory={};runs=[]
    with TemporaryDirectory() as d:
        root=Path(d)
        exemplar=fixture(root,list(range(5)),0)
        table=w.read_table(exemplar)
        # One supervised correction on a separate example, after successful verification.
        s=w.summarize(table,(0,1,2),'2026-11')
        w.publish(root,s)
        w.learn(memory,table[0],(0,1,2))
        memory=json.loads(json.dumps(memory))
        for i,order in enumerate([[4,2,0,1,3],[3,0,2,4,1],[1,2,3,0,4],[4,3,1,2,0],[2,4,1,0,3],[0,3,4,1,2]],1):
            path=fixture(root,order,i);original=path.read_bytes()
            start=perf_counter()
            headers,rows=w.read_table(path)
            truth=tuple(order.index(k) for k in range(3))
            cold=w.infer(headers,rows,{})
            warm=w.infer(headers,rows,memory)
            row=dict(format=path.suffix,cold=cold==truth,learned=warm==truth,verified=False)
            if warm==truth:
                s=w.summarize((headers,rows),warm,w.last_month(date(2026,12,27)))
                dest,keys=w.publish(root,s,editor=True,modern=i%2==0,width=[90,110,130][i%3])
                brief=(dest/'report.txt').read_text()
                book=load_workbook(dest/'expenses.xlsx')
                sheet=book.active
                row.update(shortcuts=keys,verified=(brief==f'Expense report | 2026-11\nRecords: 3\nNet total: {38+2*i}.35\n\nTransit  {25+i}.10\nFood  {13+i}.25\n'
                    and sheet['B3'].value==float(f'{38+2*i}.35') and sheet['B2'].value==3 and len(sheet._charts)==1
                    and list(sheet.values)[4:]==[('Transit',float(f'{25+i}.10')),('Food',13.25+i)] and path.read_bytes()==original))
                book.close()
            row['ms']=round(1000*(perf_counter()-start),1);runs.append(row)
    return dict(environment=sys.platform,application='GNU nano, restricted PTY',runs=runs,
        correct_untrained=sum(r['cold'] for r in runs),correct_trained=sum(r['learned'] for r in runs),
        verified=sum(r['verified'] for r in runs),median_ms=median(r['ms'] for r in runs),
        python_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024))
if __name__=='__main__':
    report=benchmark()
    print(json.dumps(report,indent=2))
    if report['verified']!=len(report['runs']):sys.exit(1)
