"""Local spreadsheet skills. Read a reviewed source, publish a fresh verified report."""
from pathlib import Path
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import csv, re, json, tempfile, shutil
from itertools import permutations

ROLES=('date','category','amount')
ALIASES=(('date','posted','transaction date','day'),('category','group','type','expense category'),('amount','expense','cost','debit','total'))
def norm(s):
    return ' '.join(re.findall(r'[^\W_]+',str(s).casefold()))

def read_table(path):
    path=Path(path)
    if path.stat().st_size>10_000_000:raise ValueError('Maximum input size is 10 MB.')
    if path.suffix.lower()=='.csv':
        with path.open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.reader(f))
    elif path.suffix.lower()=='.xlsx':
        from openpyxl import load_workbook
        with ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>50_000_000:raise ValueError('Expanded workbook too large.')
        book=load_workbook(path,read_only=True,keep_links=False)
        try:
            sheet=book.worksheets[0]
            if not sheet.max_row or sheet.max_row>50001 or not sheet.max_column or sheet.max_column>32:
                raise ValueError('Use a sheet with dimensions up to 50,001 by 32.')
            rows=list(sheet.values)
        finally:book.close()
    else:raise ValueError('Choose CSV or XLSX.')
    if not 2<=len(rows)<=50001 or not 3<=len(rows[0])<=32:raise ValueError('Expected headers and up to 50,000 records.')
    headers=[norm(x) if x is not None else '' for x in rows[0]]
    if not all(headers) or len(set(headers))!=len(headers) or any(len(h)>80 for h in headers):
        raise ValueError('Use distinct nonempty column names.')
    body=[r for r in rows[1:] if any(x is not None and str(x).strip() for x in r)]
    if not body or any(len(r)!=len(headers) for r in body):raise ValueError('Missing or uneven records.')
    return headers,body

def as_date(x):
    if isinstance(x,datetime):return x.date()
    if isinstance(x,date):return x
    return date.fromisoformat(str(x).strip())

def money(x):
    s=str(x).strip()
    if not re.fullmatch(r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,2})?',s):raise ValueError('Use numeric amounts with up to two decimals.')
    return Decimal(s)

def matches(fn,x):
    try:fn(x);return True
    except (ValueError,InvalidOperation):return False

def infer(headers,rows,memory):
    # One-to-one column assignment. Uncertain or tied roles require correction.
    votes=memory.get('headers',{})
    scores=[]
    for i,h in enumerate(headers):
        values=[r[i] for r in rows[:100]]
        date_like=all(matches(as_date,x) for x in values)
        numeric=all(matches(money,x) for x in values)
        features=(date_like,not date_like and not numeric,numeric)
        scores.append([int(features[j])+3*(h in ALIASES[j])+5*votes.get(h,[0,0,0])[j] for j in range(3)])
    candidates=sorted(((sum(scores[i][j] for j,i in enumerate(p)),p) for p in permutations(range(len(headers)),3)),reverse=True)
    best,cols=candidates[0]
    return tuple(i if scores[i][j]>0 and not any(v==best and p[j]!=i for v,p in candidates) else None for j,i in enumerate(cols))

def learn(memory,headers,cols):
    votes=memory.setdefault('headers',{})
    for j,i in enumerate(cols):
        old=votes.get(headers[i],[0,0,0])
        votes.pop(headers[i],None)
        votes[headers[i]]=[round(.45*v+.55*(k==j),4) for k,v in enumerate(old)]
    while len(votes)>96:votes.pop(next(iter(votes)))

def last_month(today=None):
    return ((today or date.today()).replace(day=1)-timedelta(days=1)).strftime('%Y-%m')

def summarize(table,cols,month):
    headers,rows=table
    if len(cols)!=3 or any(type(i)!=int or not 0<=i<len(headers) for i in cols) or len(set(cols))!=3:
        raise ValueError('Confirm three different columns.')
    date.fromisoformat(month+'-01')
    groups=defaultdict(Decimal);count=0
    for n,row in enumerate(rows,2):
        try:
            day=as_date(row[cols[0]])
            if day.strftime('%Y-%m')!=month:continue
            raw=row[cols[1]]
            category=str(raw).strip() if raw is not None else ''
            if not category or len(category)>90 or not category.isprintable() or category.startswith('='):
                raise ValueError('Invalid category.')
            groups[category]+=money(row[cols[2]]);count+=1
        except (ValueError,InvalidOperation) as e:raise ValueError(f'Check data row {n}. {e}') from e
    if not groups or len(groups)>200:raise ValueError('Choose a month with 1 to 200 categories.')
    return dict(month=month,count=count,items=sorted(groups.items(),key=lambda r:(-r[1],r[0])),total=sum(groups.values()))

def brief(s):
    text=[f"Expense report | {s['month']}",f"Records: {s['count']}",f"Net total: {s['total']:.2f}",'']
    return '\n'.join(text+[f'{name}  {value:.2f}' for name,value in s['items']])+'\n'

def workbook(path,s):
    from openpyxl import Workbook,load_workbook
    from openpyxl.chart import BarChart,Reference
    from openpyxl.styles import Font,PatternFill
    b=Workbook();w=b.active;w.title='Expenses'
    w.append(['Expense report',s['month']]);w.append(['Transactions',s['count']]);w.append(['Net total',s['total']])
    w.append(['Category','Amount'])
    for k,v in s['items']:
        w.append([k,v])
        w.cell(w.max_row,1).data_type='s' 
    w.column_dimensions['A'].width=34;w.column_dimensions['B'].width=18;w.freeze_panes='A5'
    for row in [1,4]:
        for c in w[row]:
            c.fill=PatternFill('solid',fgColor='145349');c.font=Font(color='FFFFFF',bold=True)
    for r in [3,*range(5,w.max_row+1)]:w.cell(r,2).number_format='#,##0.00;[Red](#,##0.00)'
    chart=BarChart();chart.type='bar';chart.title='Net amount by category';chart.legend=None
    end=min(w.max_row,16)
    chart.add_data(Reference(w,min_col=2,min_row=4,max_row=end),titles_from_data=True)
    chart.set_categories(Reference(w,min_col=1,min_row=5,max_row=end))
    w.add_chart(chart,'D2');b.save(path)
    check=load_workbook(path);sheet=check.active
    actual=[(r[0],Decimal(str(r[1]))) for r in list(sheet.values)[4:]]
    if actual!=s['items'] or Decimal(str(sheet['B3'].value))!=s['total'] or not sheet._charts:
        raise RuntimeError('Workbook verification failed.')
    check.close()

def nano_write(folder,text,modern=False,width=100):
    """Inspect the visible English shortcut legend in a new restricted PTY."""
    import pexpect
    if not text.isascii() or any(not (c.isprintable() or c=='\n') for c in text) or len(text)>3000:
        raise ValueError('Editor mode requires short printable ASCII text.')
    path=Path(folder)/'report.txt'
    if path.exists() or path.is_symlink():raise FileExistsError(path)
    proc=pexpect.spawn(shutil.which('nano') or 'nano',['-I','-R']+(['--modernbindings'] if modern else [])+['report.txt'],
        cwd=str(folder),env={'HOME':str(folder),'TERM':'xterm','LANG':'C'},dimensions=(26,width),encoding='utf8',timeout=4)
    try:
        proc.expect('Redo')
        legend=re.sub(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\(B|.)',' ',proc.before)
        save=re.findall(r'\^([OW])\s+Write Out',legend)
        leave=re.findall(r'\^([XQ])\s+Exit',legend)
        if len(save)!=1 or len(leave)!=1:raise RuntimeError('No unambiguous editor controls.')
        proc.send(text.rstrip('\n').replace('\n','\r'))
        proc.expect_exact(text.splitlines()[0])
        proc.sendcontrol(save[0].lower());proc.expect('Write to File: report.txt')
        proc.send('\r');proc.expect('Wrote [0-9]+ lines?')
        proc.sendcontrol(leave[0].lower());proc.expect(pexpect.EOF)
        if path.read_text()!=text:raise RuntimeError('Editor content mismatch.')
        return save[0]+leave[0]
    finally:proc.close(force=True)

def plan(goals,editor=False):
    # Backward-chain prerequisites. Only installed, typed skills can be selected.
    rules={'summary':('mapping',),'workbook':('summary',),'chart':('workbook',),
           'brief':('summary',),'verify':tuple(goals)}
    steps=[]
    def visit(g):
        if g in steps:return
        if g not in rules and g!='mapping':raise ValueError('Unsupported goal')
        for pre in rules.get(g,()):visit(pre)
        steps.append(g)
    if not goals or not set(goals)<=set(('chart','brief','workbook')):raise ValueError('Unsupported output')
    visit('verify')
    if editor and 'brief' not in steps:raise ValueError('Select a brief for the editor.')
    return steps

def publish(parent,s,goals=('chart','brief'),editor=False,modern=False,width=100):
    steps=plan(goals,editor)
    with TemporaryDirectory(dir=parent) as temp:
        folder=Path(temp);keys=None
        if 'workbook' in steps:workbook(folder/'expenses.xlsx',s)
        if 'brief' in steps:
            text=brief(s);p=folder/'report.txt'
            if editor:keys=nano_write(folder,text,modern,width)
            else:p.write_text(text,encoding='utf8')
            if p.read_text(encoding='utf8')!=text:raise RuntimeError('Report verification failed.')
        dest=Path(tempfile.mkdtemp(prefix='Finch-'+s['month']+'-',dir=parent))
        try:
            for path in folder.iterdir():path.rename(dest/path.name)
        except Exception:
            shutil.rmtree(dest);raise
        return dest,keys

def main():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    from Native.controls import save
    root=tk.Tk();root.title('Finch | Expense workbench')
    box=ttk.Frame(root,padding=18);box.pack(fill='both',expand=True)
    path=Path.home()/'.finch'/'schema.json'
    memory=json.loads(path.read_text()) if path.is_file() else {}
    table=None
    status=tk.StringVar(value='Select an expense ledger. The first sheet must have a header row.')
    picks=[]
    def load():
        nonlocal table
        src=filedialog.askopenfilename(filetypes=[('Ledger','*.csv *.xlsx')])
        if not src:return
        try:
            table=read_table(src);h,r=table
            for cb,i in zip(picks,infer(h,r,memory)):
                cb['values']=h;cb.set('' if i is None else h[i])
            status.set(f'{Path(src).name} | {len(r)} rows. Review all fields. Blank means uncertain.')
        except Exception as e:table=None;status.set(str(e))
    ttk.Button(box,text='Choose CSV or Excel file',command=load).pack(anchor='w')
    for field in ROLES:
        ttk.Label(box,text=field.title()).pack(anchor='w')
        cb=ttk.Combobox(box,state='readonly',width=50);cb.pack(fill='x');picks.append(cb)
    ttk.Label(box,text='Month (YYYY-MM) • Signed amounts, one currency').pack(anchor='w')
    month=tk.StringVar(value=last_month());ttk.Entry(box,textvariable=month).pack(fill='x')
    flags=[]
    for title,default in [('Excel summary with chart',True),('Text brief',True),('Write brief in restricted GNU nano (Linux/macOS)',False),('Remember confirmed headers on this computer',False)]:
        v=tk.BooleanVar(value=default);flags.append(v);ttk.Checkbutton(box,text=title,variable=v).pack(anchor='w')
    def run():
        if table is None:return
        try:
            cols=tuple(cb.current() for cb in picks)
            s=summarize(table,cols,month.get())
            goals=[a for a,v in zip(['chart','brief'],flags) if v.get()]
            editor=flags[2].get()
            steps=plan(goals,editor)
            parent=filedialog.askdirectory()
            if not parent:return
            preview=' → '.join(steps)+f"\n{s['count']} entries, net {s['total']:.2f}\nNew folder in {parent}"
            if not messagebox.askokcancel('Review outputs',preview):return
            dest,_=publish(parent,s,goals,editor)
            status.set('Verified files in '+str(dest))
            if flags[3].get():
                try:learn(memory,table[0],cols);save(path,memory)
                except OSError:status.set('Verified in '+str(dest)+' • Header memory could not be saved.')
        except Exception as e:
            status.set('Stopped. '+('Editor unavailable or unverified. Try the direct text option.' if type(e).__module__.startswith('pexpect') else str(e)))
    def forget():
        if messagebox.askyesno('Clear learning','Clear all saved column mappings?'):
            path.unlink(missing_ok=True);memory.clear();status.set('Header memory cleared.')
    ttk.Button(box,text='Review report',command=run).pack(fill='x',pady=6)
    ttk.Button(box,text='Forget mappings',command=forget).pack(anchor='w')
    ttk.Label(box,textvariable=status,wraplength=460).pack(fill='x',pady=8)
    root.mainloop()
if __name__=='__main__':main()
