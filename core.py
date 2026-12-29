"""Small local contextual bandit and Windows action vocabulary."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import webbrowser
from datetime import datetime
from urllib.parse import urlencode

APPS = {"Notepad":"notepad.exe", "Calculator":"calc.exe", "Paint":"mspaint.exe",
        "File Explorer":"explorer.exe"}
SEARCH, NOTE = "Web search", "Save note"
ACTIONS = [*APPS, "Downloads", SEARCH, NOTE]
SEEDS = ["open notepad text editor", "open calculator calculate math",
         "open paint draw sketch", "open file explorer files folders",
         "show downloads downloaded files", "search web google find online",
         "save note write memo remember"]
WIDTH = 4096

def features(prompt):
    words = re.findall(r'\w+', prompt.casefold())
    if not words:
        raise ValueError("Enter a task name before the colon.")
    tokens = words + [" ".join(pair) for pair in zip(words, words[1:])]
    tokens += ["="+ " ".join(words)] * 3
    vec = {}
    for t in tokens:
        i = int.from_bytes(hashlib.blake2s(t.encode(), digest_size=4).digest(),'big') % WIDTH
        vec[i] = vec.get(i, 0) + 1
    norm = math.sqrt(sum(v*v for v in vec.values()))
    return {i:v/norm for i,v in vec.items()}

def parse(text):
    prompt, _, payload = text.partition(":")
    if len(prompt)>160 or len(payload)>8000:
        raise ValueError("Use up to 160 task characters and 8000 content characters.")
    return features(prompt), payload.strip()

def plans_for(data):
    return [[a] for a in ACTIONS] + data["routines"]

def eligible(data, payload):
    return [i for i,p in enumerate(plans_for(data))
            if bool(payload) == any(a in (SEARCH,NOTE) for a in p)]

def probs(weights, x, choices):
    scores = {j:sum(weights[j][i]*v for i,v in x.items()) for j in choices}
    peak = max(scores.values())
    exps = {j:math.exp(s-peak) for j,s in scores.items()}
    total = sum(exps.values())
    return {j:s/total for j,s in exps.items()}

def update(weights, x, choices, action, reward, rate):
    # Gradient of reward * log pi(action | x), also used for demonstrations.
    for j,p in probs(weights,x,choices).items():
        scale = rate * reward * (int(j==action)-p)
        for i,v in x.items():
            weights[j][i] += scale*v

def fresh():
    weights = [[0.0]*WIDTH for _ in ACTIONS]
    data = dict(weights=weights, routines=[], replay=[], count=0)
    for j,seed in enumerate(SEEDS):
        for phrase in [seed]+seed.split()+["open "+ACTIONS[j], ACTIONS[j]]:
            update(weights,features(phrase),eligible(data,j>=5),j,1,2)
    return data

def best(data,x,has_content):
    p = probs(data["weights"],x,eligible(data,has_content))
    return max(p,key=p.get)

def teach(data,x,content,plan,reward=1):
    if not 1<=len(plan)<=5 or any(a not in ACTIONS for a in plan):
        raise ValueError("Choose one to five supported steps.")
    if bool(content) != any(a in (SEARCH,NOTE) for a in plan):
        raise ValueError("Use a colon and content for a search or note only.")
    if len(set(plan))!=len(plan):
        raise ValueError("Remove duplicate steps.")
    new = copy.deepcopy(data)
    if plan not in plans_for(new):
        if len(new['routines'])>=32:
            raise ValueError("Reached the 32 custom routine limit.")
        new['routines'].append(plan[:])
        new['weights'].append([0.0]*WIDTH)
    j = plans_for(new).index(plan)
    flag = bool(content)
    old = [r for r in data['replay'] if (r[0],r[1])!=(x,flag)]
    # Protect recent known-good predictions against forgetting.
    guards = [(v,b,k) for v,b,k in old if best(data,v,b)==k]
    for v,b,k in old[-24:]:
        update(new['weights'],v,eligible(new,b),k,1,0.15)
    choices = eligible(new,flag)
    for _ in range(12 if reward>0 else 1):
        update(new['weights'],x,choices,j,reward,2.5)
        if best(new,x,flag)==j:
            break
    if reward>0 and best(new,x,flag)!=j:
        raise ValueError("Could not learn this phrase. Try a more specific task name.")
    if any(best(new,v,b)!=k for v,b,k in guards):
        raise ValueError("Update would change a learned task. Use a distinct phrase.")
    if reward>0:
        old.append((x,flag,j))
    elif any(v==x and b==flag and k!=j for v,b,k in data['replay']):
        old=data['replay']
    new.update(replay=old[-128:],count=data['count']+1)
    return new

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(data,f,allow_nan=False)
    os.replace(f.name,path)

def load(path):
    if not path.exists():
        return fresh()
    data=json.loads(path.read_text())
    data['replay']=[({int(i):v for i,v in x.items()},b,k) for x,b,k in data['replay']]
    return data

def run_step(action,content,home):
    if action in APPS:
        subprocess.Popen([str(Path(os.environ["SystemRoot"])/("explorer.exe" if action=="File Explorer" else "System32/"+APPS[action]))])
    elif action=="Downloads":
        os.startfile(str(Path.home()/"Downloads"))
    elif action==SEARCH and content:
        if not webbrowser.open("https://www.google.com/search?"+urlencode({'q':content})):
            raise OSError("No browser accepted the search.")
    elif action==NOTE and content:
        folder = home/"Notes"
        folder.mkdir(parents=True,exist_ok=True)
        while (path := folder/(datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.txt')).exists():
            pass            # another note was saved at this very instant, so wait for the clock to move on
        with path.open('x',encoding='utf-8') as f:
            f.write(content)
        return str(path)
    else:
        raise ValueError("Unsupported action or missing content.")
    return action+" requested"
