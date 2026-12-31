"""Finite-horizon hierarchical policy. One goal can have several demonstrations."""
import copy
import re

def normalize(text):
    text=' '.join(text.split()).strip('.!? ')
    for prefix in ('save note','search web','search for','take a note','type'):
        if text.lower().startswith(prefix+' '):
            label={'search for':'search web','take a note':'save note'}.get(prefix,prefix)
            return label+': '+text[len(prefix):].lstrip(': ')
    return text

def key(alias):
    alias=' '.join(alias.casefold().split()).strip('.!? ')
    if not alias or ':' in alias or len(alias)>64:
        raise ValueError('Use a short name with no colon.')
    return alias

def route(text,db):
    text=text.strip()
    if ':' not in text and text.strip('.!? ').casefold() in db:
        return 'skill',key(text)
    text=normalize(text) if ':' not in text else text
    request=arithmetic(text)
    if request: return 'math',request
    if text.casefold().startswith(('calculate ','what is ')):
        raise ValueError('Try calculate 25 plus 7. Use two whole numbers up to 999 and plus, minus or times.')
    label,sep,value=text.partition(':')
    if label.casefold().strip()=='type':
        if not sep or not re.fullmatch(r'[ -~]{1,240}',value.strip()):
            raise ValueError('Use type: followed by 1–240 printable English characters.')
        return 'type',value.strip()
    return 'basic',text

def learn_demo(db,name,app,steps,goal):
    name=key(name)
    if not steps or len(steps)>20 or not goal:
        raise ValueError('Mark 1–20 buttons and a final result.')
    new=copy.deepcopy(db)
    options=new.setdefault(name,[])
    if len(options)>=5: raise ValueError('Five alternatives already stored. Choose another name.')
    if any(o['app']==app and o['steps']==steps and o['goal']==goal for o in options):
        raise ValueError('Already learned.')
    if options and (options[0]['app']!=app or options[0]['goal']!=goal):
        raise ValueError('Alternatives must use the same app and result.')
    options.append(dict(app=app,steps=steps,goal=goal,q=0.,runs=0,low={}))
    return new

def choose(db,name):
    return max(range(len(db[name])),key=lambda i:db[name][i]['q'])

def methods(option):
    return [max(('click','invoke'),key=lambda a:option['low'].get(str(i),{}).get(a,0.))
            for i in range(len(option['steps']))]

def reinforce(db,name,index,trace,success):
    # One-step option value and backward finite-horizon Q-learning sweep.
    new=copy.deepcopy(db)
    opt=new[name][index]
    reward=1. if success else -1.
    opt['runs']+=1
    opt['q']+=0.4*(reward-0.01*len(trace)-opt['q'])
    target=reward
    for i in reversed(range(len(trace))):
        row=opt['low'].setdefault(str(i),{'click':0.,'invoke':0.})
        a=trace[i]
        row[a]+=0.5*(target-row[a])
        target=-0.01+0.95*max(row.values())
    return new

class Halt(Exception): pass
class Miss(Exception): pass

def execute(db,name,index,screen):
    opt=db[name][index]
    trace=[]
    screen.begin(opt['app'])
    if screen.matches(opt['goal']):
        raise Halt('Goal already visible. No run or training. Reset the app first.')
    try:
        for target,method in zip(opt['steps'],methods(opt)):
            screen.check()
            trace.append(method)
            screen.act(target,method)
        ok=screen.verify(opt['goal'])
        detail='Result matched.' if ok else 'Expected result did not appear.'
    except Miss as e:
        ok,detail=False,str(e)
    return reinforce(db,name,index,trace,ok),ok,detail

def arithmetic(command):
    """Compile an unseen binary integer calculation without eval."""
    text=command.casefold().strip().rstrip('.?!')
    text=re.sub(r'^(calculate|what is)\s+','',text)
    for i,word in enumerate('zero one two three four five six seven eight nine ten'.split()):
        text=re.sub(r'\b'+word+r'\b',str(i),text)
    m=re.fullmatch(r'(\d{1,3})\s*(\+|plus|-|minus|times|multiplied by|x|×|\*)\s*(\d{1,3})',text)
    if not m: return None
    a,op,b=m.groups()
    a,b=int(a),int(b)
    if op in ('+','plus'): button,result='plusButton',a+b
    elif op in ('-','minus'): button,result='minusButton',a-b
    else: button,result='multiplyButton',a*b
    digits=lambda n:[f'num{d}Button' for d in str(n)]
    return ['clearButton',*digits(a),button,*digits(b),'equalButton'],result

def calculate(policy,request,screen):
    keys,goal=request
    screen.begin('Calculator')
    mapping=screen.keymap()
    if not all(k in mapping for k in keys):
        raise Halt('Calculator keys missing. Select Standard mode.')
    new=copy.deepcopy(policy)
    trace=[]
    try:
        for k in keys:
            screen.check()
            scores=new.setdefault(k,dict(click=0.,invoke=0.))
            method=max(scores,key=scores.get)
            trace.append((k,method))
            screen.act(mapping[k],method)
        ok=screen.number_matches(goal)
        msg=f'Verified {goal}.' if ok else f'Could not verify {goal}. Check the display.'
    except Miss as e:
        ok,msg=False,str(e)
    for i,(k,method) in enumerate(reversed(trace)):
        new[k][method]+=.35*((1 if ok else -1)*(.92**i)-new[k][method])
    return new,msg
