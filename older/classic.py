import os
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import core as c
import skills as sk
import desktop, sys, threading, queue
sys.path.append(str(Path(__file__).resolve().parents[1]))
from finch.apps import voice

home = Path(os.environ.get("LOCALAPPDATA",Path.home()))/"FinchPC"
model = home/"policy.json"
backup = home/"previous.json"
root=tk.Tk()
root.title("Finch   /   Local PC agent")
root.configure(bg="#eff3f6")
root.geometry("790x730")
root.minsize(750,680)
style=ttk.Style()
style.theme_use("clam")
style.configure(".",font=("Segoe UI",11),background="#eff3f6",foreground="#182e42")
style.configure("TButton",padding=7,background="#dce6ed",borderwidth=0)
style.configure("Go.TButton",background="#006c60",foreground="white")
style.map("Go.TButton",background=[("active","#005046")])
box=ttk.Frame(root,padding=14)
box.pack(fill="both",expand=True)
def row():
    f=ttk.Frame(box)
    f.pack(fill="x",pady=5)
    return f
def button(parent,text,fn,primary=False):
    def safe():
        try: fn()
        except Exception as e: messagebox.showerror("Finch",str(e),parent=root)
    b=ttk.Button(parent,text=text,command=safe,style="Go.TButton" if primary else "TButton")
    b.pack(side="left",padx=(0,6))
    return b
def label(text):
    ttk.Label(box,text=text).pack(anchor="w",pady=3)
try:
    data=c.load(model)
except Exception as err:
    messagebox.showerror("Cannot load local policy",str(err))
    raise
task=tk.StringVar(value="open calculator")
practice=tk.BooleanVar(value=True)
status=tk.StringVar()
stats=tk.StringVar()
plan=[]
preview=None
pending=None
special=None

def refresh():
    stats.set(f"{data['count']} updates   /   {len(data['routines'])} custom routines   /   {len(data.get('skills',{}))} skills")
    steps.delete(0,"end")
    for n,a in enumerate(plan,1):
        steps.insert("end",f"  {n}     {a}")
    for b in feedback:
        b.configure(state="normal" if pending else "disabled")

def clear(*args):
    global preview,pending,special
    special=None
    preview=pending=None
    plan.clear()
    status.set("Choose Suggest to see the proposed steps.")
    refresh()

def suggest():
    global preview
    clear()
    global special
    kind,arg=sk.route(task.get(),data.get('skills',{}))
    if kind!='basic':
        special=(kind,arg)
        if kind=='math':
            plan.extend(['Clear Calculator',task.get(),'Verify result '+str(arg[1])])
        elif kind=='type':
            plan.append("Type in Notepad — "+arg)
        else:
            db=data['skills']
            i=sk.choose(db,arg)
            opt=db[arg][i]
            plan.extend(f"{m}   {desktop.describe(t)}" for t,m in zip(opt['steps'],sk.methods(opt)))
            plan.append("Check   "+desktop.describe(opt['goal']))
        status.set("Review, then choose Try plan. Scroll the list for longer skills.")
        refresh()
        return
    x,payload=c.parse(arg)
    preview=(x,payload)
    plan.extend(c.plans_for(data)[c.best(data,x,bool(payload))])
    status.set("Review the steps. Edit and teach a correction, or try the plan.")
    refresh()

def edit(add):
    if not preview: raise ValueError("Suggest a plan first.")
    if add:
        if len(plan)>=5 or choice.get() in plan: raise ValueError("Use up to five distinct actions.")
        plan.append(choice.get())
    elif plan: plan.pop()
    status.set("Teach saves this plan for the current phrase without running it.")
    refresh()

def commit(new):
    global data
    c.save(backup,data)
    c.save(model,new)
    data=new

def train(reward,demo=False):
    if demo:
        if not preview: raise ValueError("Suggest and edit a plan first.")
        x,payload=preview
        actions=plan[:]
    else:
        if not pending: return
        x,payload,actions=pending
    commit(c.teach(data,x,payload,actions,reward))
    suggest()
    status.set("Updated locally. The list shows the new suggestion.")

def undo():
    global data
    if not backup.exists(): raise ValueError("No previous update to undo.")
    previous=c.load(backup)
    c.save(model,previous)
    data=previous
    backup.unlink()
    clear()
    status.set("Restored the previous policy.")

def run():
    global pending
    if special: return run_special()
    if not preview or not plan: raise ValueError("Suggest a plan first.")
    x,payload=preview
    actions=plan[:]
    if bool(payload)!=any(a in (c.SEARCH,c.NOTE) for a in actions):
        raise ValueError("Only searches and notes use content after a colon.")
    dry=practice.get()
    if not dry:
        if os.name!="nt": raise ValueError("Live actions require Windows.")
        summary="\n".join(actions)
        if c.SEARCH in actions: summary+="\n\nGoogle will receive the search text."
        if payload: summary+="\n\nContent for each note or search\n"+payload
        if not messagebox.askokcancel("Run these actions?",summary,default="cancel"): return
    pending=None
    refresh()
    results=[]
    if not dry:
        for a in actions:
            try: results.append(c.run_step(a,payload,home))
            except Exception as e:
                status.set(f"Stopped at {a}. Earlier steps may have run.")
                raise
    pending=(x,payload,actions)
    status.set(("Practice only. No actions ran." if dry else " • ".join(results))+"  Rate this plan below.")
    refresh()

def windows():
    if os.name!='nt': raise ValueError('Desktop and voice require Windows.')

def save_skills(db):
    commit(dict(data,skills=db,count=data['count']+1))

def with_screen(fn):
    windows()
    try:
        screen=desktop.Desktop()
    except ImportError as e:
        raise ValueError('Install desktop support with Setup.cmd. '+str(e))
    root.iconify()
    root.update_idletasks()
    root.attributes('-disabled',True)
    screen.pump=root.update
    try: return fn(screen)
    finally:
        root.attributes('-disabled',False)
        root.deiconify()
        root.lift()

def run_special():
    kind,arg=special
    if practice.get():
        status.set('Practice preview only. No input or learning.')
        return
    app='Notepad' if kind=='type' else 'Calculator'
    summary='\n'.join(plan)
    if not messagebox.askokcancel('Run in '+app+'?',summary+
        '\n\nAfter OK, switch to '+app+' within 4 seconds. Hold Esc to stop. Leave mouse and keyboard alone during replay.',default='cancel'):
        return
    if kind=='math':
        updated,msg=with_screen(lambda s:sk.calculate(data.get('math',{}),arg,s))
        commit(dict(data,math=updated,count=data['count']+1))
        refresh()
        status.set(msg+' Button preferences updated.')
    elif kind=='type':
        status.set(with_screen(lambda s:s.type_text(arg)))
    else:
        db=data['skills']
        new,ok,msg=with_screen(lambda s:sk.execute(db,arg,sk.choose(db,arg),s))
        save_skills(new)
        suggest()
        status.set(msg+' Policy updated. '+('' if ok else 'Check the app before trying again.'))

def record():
    if practice.get(): raise ValueError('Turn off Practice mode to demonstrate live clicks.')
    name=sk.key(task.get())
    if not messagebox.askokcancel('Teach “'+name+'”',
        'Open Windows Calculator in Standard mode first. After OK, switch to it within 4 seconds.\n\nHover over C and tap F8. Finch clicks it. Repeat F8 over each desired button. Do not click manually. Finish with F9 after the result appears. Hold Esc to cancel. 90 second limit.',default='cancel'): return
    actions,goal=with_screen(lambda s:s.record())
    summary=' → '.join(map(desktop.describe,actions))
    if not messagebox.askyesno('Save demonstration?',summary+'\nResult: '+desktop.describe(goal)+'\nThis stores button names and result locally.'): return
    save_skills(sk.learn_demo(data.get('skills',{}),name,'Calculator',actions,goal))
    suggest()

def inspect():
    if messagebox.askokcancel('Inspect','Switch to Standard Calculator within 4 seconds. Finch reads its display and supported buttons.'):
        messagebox.showinfo('Calculator controls',with_screen(lambda s:s.inspect()))

def library():
    db=data.get('skills',{})
    if not db: raise ValueError('Enter a name, disable Practice and choose Teach Calculator.')
    win=tk.Toplevel(root)
    win.title('Learned skills • double-click to preview')
    items=tk.Listbox(win,width=55,height=10)
    items.pack(fill='both',expand=True)
    for name,opts in db.items():
        items.insert('end',f"{name}    /    {len(opts)} alternatives    /    {sum(o['runs'] for o in opts)} runs")
    def pick(e):
        if items.curselection():
            task.set(list(db)[items.curselection()[0]])
            win.destroy()
            suggest()
    items.bind('<Double-1>',pick)

def speak():
    windows()
    q=queue.Queue()
    mic.configure(state='disabled')
    task.set('')
    status.set('Listening for one phrase…')
    def worker():
        try: q.put(voice.listen())
        except Exception as e: q.put(e)
    def poll():
        if q.empty():
            root.after(120,poll)
            return
        result=q.get()
        mic.configure(state='normal')
        if isinstance(result,Exception): status.set(str(result))
        elif not task.get():
            task.set(result)
            suggest_button.invoke()
    threading.Thread(target=worker,daemon=True).start()
    poll()

top=row()
ttk.Label(top,text="Finch",font=("Segoe UI",24,"bold")).pack(side="left")
ttk.Label(top,textvariable=stats).pack(side="right")
label("01    Describe a task")
f=row()
entry=ttk.Entry(f,textvariable=task,font=("Segoe UI",13))
entry.pack(side="left",fill="x",expand=True,padx=(0,8),ipady=5)
suggest_button=button(f,"Suggest",suggest,True)
mic=button(f,"Speak",speak)
f=row()
for example in ("open paint","search web: Kathmandu","save note: Call Sam"):
    button(f,example,lambda s=example:task.set(s))
f=row()
button(f,"Inspect Calculator",inspect)
button(f,"Teach Calculator",record)
button(f,"My skills",library)
label("02    Review or teach a routine")
sf=row()
scroll=ttk.Scrollbar(sf)
scroll.pack(side="right",fill="y")
steps=tk.Listbox(sf,yscrollcommand=scroll.set,height=5,font=("Segoe UI",12),bg="white",fg="#12334b",bd=0,highlightthickness=0)
steps.pack(fill="x",expand=True)
scroll.configure(command=steps.yview)
f=row()
choice=ttk.Combobox(f,state="readonly",values=c.ACTIONS,width=16)
choice.current(0)
choice.pack(side="left",padx=(0,6))
button(f,"Add",lambda:edit(True))
button(f,"Remove last",lambda:edit(False))
button(f,"Teach plan",lambda:train(1,True))
f=row()
button(f,"Try plan",run,True)
ttk.Checkbutton(f,text="Practice mode (no PC actions)",variable=practice,command=lambda: suggest_button.invoke()).pack(side="left",padx=8)
ttk.Label(box,textvariable=status,wraplength=610,foreground="#006c60").pack(anchor="w",pady=8)
label("03    Rate app routines • Calculator skills check their own result")
f=row()
feedback=[button(f,"Correct",lambda:train(1)),button(f,"Wrong",lambda:train(-1))]
button(f,"Undo learning",undo)
def notes():
    (home/"Notes").mkdir(parents=True,exist_ok=True)
    os.startfile(str(home/"Notes"))
button(f,"Notes folder",notes)
task.trace_add("write",clear)
entry.bind("<Return>",lambda e: suggest_button.invoke())
suggest()
entry.focus_set()
root.mainloop()
