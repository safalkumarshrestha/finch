"""Visual detection is pixel-only. Proposals also use Qt names and geometry."""
import os,sys,json,tempfile,subprocess
from pathlib import Path

def evaluate():
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from PyQt5.QtWidgets import QApplication,QWidget,QPushButton,QComboBox,QLineEdit,QSlider,QAbstractButton,QLabel
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QPainter,QColor
    class Toggle(QAbstractButton):
        def paintEvent(self,event):
            p=QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#3781cb' if self.isChecked() else '#909090'))
            p.drawRoundedRect(0,0,52,26,13,13)
            p.setBrush(Qt.white)
            p.drawEllipse(29 if self.isChecked() else 3,3,20,20)
    app=QApplication([])
    window=QWidget()
    window.resize(500,300)
    widgets=[QPushButton('Apply',window),QLineEdit('Project',window),QComboBox(window),
             QSlider(Qt.Horizontal,window),Toggle(window)]
    widgets[2].addItems(['English','French'])
    widgets[4].setCheckable(True)
    roles=['button','text_field','dropdown','slider','toggle']
    for i,(w,width) in enumerate(zip(widgets,[120,230,165,240,52])):
        w.setGeometry(188,20+54*i,width,30 if i!=4 else 26)
        QLabel(['Actions','Project title','Language','Volume','Notifications'][i],window).setGeometry(15,20+54*i,155,30)
        w.setFocusPolicy(Qt.NoFocus)
    for widget,name in zip(widgets,['Apply','Project title','Language','Volume','Notifications']):
        widget.setAccessibleName(name)
    window.show()
    results=[]
    proposals=[]
    with tempfile.TemporaryDirectory() as tmp:
        for scale in (1,2):
            widgets[3].setValue(27 if scale==1 else 78)
            widgets[4].setChecked(scale==1)
            app.processEvents()
            shot=window.grab()
            path=str(Path(tmp)/'panel.png')
            shot.scaled(500*scale,300*scale).save(path)
            actual=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('vision.py')),path,'--controls'],timeout=30))
            if not actual.get('read_only'):raise RuntimeError('Expected a read-only scan')
            from PIL import Image
            from fusion import digest,observe,propose
            from Native.control_match import Corrections
            with Image.open(path) as img:rgb=img.convert('RGB')
            controls=[dict(role=role,name=w.accessibleName(),box=[v*scale for v in w.geometry().getRect()],
                          visible=w.isVisible(),enabled=w.isEnabled()) for role,w in zip(roles,widgets)]
            visual,words=observe(rgb)
            learned=Corrections([['Alerts','Notifications',True]])
            for command in ['press Apply','edit Project title','open Language','adjust Volume','toggle Alerts']:
                result=propose(command,visual,words,controls,learned)
                proposals.append(result)
            meta=Path(tmp)/'snapshot.json'
            meta.write_text(json.dumps(dict(size=list(rgb.size),rgb_sha256=digest(rgb),controls=controls)))
            if scale==1 and '--example' in sys.argv:
                folder=Path(__file__).with_name('example-panel')
                folder.mkdir(exist_ok=True)
                (folder/'panel.png').write_bytes(Path(path).read_bytes())
                (folder/'controls.json').write_text(json.dumps(json.loads(meta.read_text()),indent=2))
            check=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('vision.py')),path,'--propose','press Apply','--accessibility',str(meta)],timeout=40,env=dict(os.environ,HOME=tmp)))
            if check!=proposals[-5]:raise RuntimeError('Inconsistent CLI proposal')
            found=[]
            for detection in actual['controls']:
                x,y,w,h=detection['box']
                expected=next((role for role,widget in zip(roles,widgets) if widget.geometry().contains(int((x+w/2)/scale),int((y+h/2)/scale))),None)
                found.append(dict(**detection,expected=expected))
            results.append(dict(scale=scale,found=found,skipped=actual['skipped']))
        import switch_loop
        from Native.controls import TimingPolicy
        from PyQt5.QtGui import QImage
        class Panel:
            app='Finch fixture'
            clicks=0
            def controls(self):
                if not window.isActiveWindow():raise ValueError('Panel lost focus')
                rows=[dict(role=role,name=w.accessibleName(),box=list(w.geometry().getRect()),
                           enabled=w.isEnabled(),visible=w.isVisible()) for role,w in zip(roles,widgets)]
                rows[-1].update(uid=id(widgets[-1]),state=widgets[-1].isChecked())
                return rows
            def image(self):
                app.processEvents()
                img=window.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
                return Image.frombytes('RGBA',(img.width(),img.height()),img.bits().asstring(img.byteCount())).convert('RGB')
            def send(self,target):
                if target!=self.controls()[-1]:raise RuntimeError('Changed before click')
                self.clicks+=1
                widgets[-1].click()
                app.processEvents()
        panel=Panel()
        policy=TimingPolicy(Path(tmp)/'timing.json')
        policy.enabled=True
        actions=[]
        for desired,expected in [(True,1),(True,1),(False,2)]:
            reviewed=switch_loop.Review(panel,'Alerts',desired,learned,policy)
            verdict=reviewed.apply(True,lambda _:app.processEvents())
            if panel.clicks!=expected or widgets[-1].isChecked()!=desired:raise RuntimeError('Wrong switch state')
            actions.append(dict(on=desired,clicks=panel.clicks,verdict=verdict))
        if sum(n for row in policy.rows.values() for n,cost in row)!=2:raise RuntimeError('Wrong learning count')
        import action_loop
        class Actions(Panel):
            calls=0
            def controls(self):
                rows=super().controls()
                for row,w in zip(rows,widgets):row['uid']=id(w)
                return rows
            def read(self,row):
                if row['role']=='slider':return widgets[3].value(),(0,99)
                if row['role']=='dropdown':return widgets[2].currentText(),('English','French')
                return widgets[1].text(),False
            def send_action(self,verb,row,value):
                self.calls+=1
                w=next(w for w in widgets if id(w)==row['uid'])
                if verb=='press':w.click()
                elif verb=='edit':w.setText(value)
                elif verb=='select':w.setCurrentText(value)
                else:w.setValue(int(value))
                app.processEvents()
        widgets[0].clicked.connect(lambda:widgets[1].setText('Ready'))
        fixture=Actions()
        trials=[]
        for request in ['edit Project title to Atlas','select Language to French','adjust Volume to 42','press Apply expect Project title to Ready']:
            review=action_loop.Review(fixture,request,policy=policy)
            verdict=review.apply(True,lambda _:app.processEvents())
            trials.append(dict(request=request,verdict=verdict))
        if fixture.calls!=4:raise RuntimeError('Unexpected input count')
        import task_plan,strategy
        history=strategy.Strategy(Path(tmp)/'order.sqlite3')
        history.configure('on')
        job=task_plan.Task(fixture,'Set Language to English and set Volume to 60 then turn Notifications on',learned,policy,history)
        steps=[]
        while job.pending:
            steps.append(job.prepare())
            job.apply(True,lambda _:app.processEvents())
        if widgets[2].currentText()!='English' or widgets[3].value()!=60 or not widgets[4].isChecked():raise RuntimeError('Task failed')
        history=strategy.Strategy(history.path)
        repeat=task_plan.Task(fixture,'Set Volume to 42 and set Language to French',learned,policy,history)
        reordered=[]
        while repeat.pending:
            reordered.append(repeat.prepare())
            repeat.apply(True,lambda _:app.processEvents())
        if not reordered[0].startswith('Learned order • select') or widgets[2].currentText()!='French' or widgets[3].value()!=42:
            raise RuntimeError('Ordering preference did not persist')
        import learned_tasks
        memory=Path(tmp)/'learned.json'
        learned_tasks.remember(memory,job,'prepare team meeting',lambda _:True)
        decoded=learned_tasks.predict(learned_tasks.load(memory),fixture.app,'team meeting')
        expanded=learned_tasks.expand(decoded,['English','55','off'])
        recalled=task_plan.Task(fixture,expanded,learned,policy,history)
        reuse=[]
        while recalled.pending:
            reuse.append(recalled.prepare())
            recalled.apply(True,lambda _:app.processEvents())
        if widgets[2].currentText()!='English' or widgets[3].value()!=55 or widgets[4].isChecked():raise RuntimeError('Recall failed')
        other=task_plan.Task(fixture,'Set Project title to Atlas and set Volume to 42',learned,policy,history)
        while other.pending:
            other.prepare()
            other.apply(True,lambda _:app.processEvents())
        learned_tasks.remember(memory,other,'prepare draft',lambda _:True)
        combined,origins=learned_tasks.compose(learned_tasks.load(memory),fixture.app,'Project title to Ready then Language to French')
        if len(set(cue for _,cue in origins))!=2:raise RuntimeError('Expected separate histories')
        mix=task_plan.Task(fixture,combined,learned,policy,history)
        composed=[]
        while mix.pending:
            composed.append(mix.prepare())
            mix.apply(True,lambda _:app.processEvents())
        if (widgets[1].text(),widgets[2].currentText(),widgets[3].value(),widgets[4].isChecked())!=('Ready','French',42,False):
            raise RuntimeError('Unexpected result after composition')
        from world import World
        model=World(Path(tmp)/'transitions.db')
        model.configure('on')
        widgets[2].currentIndexChanged.connect(lambda _:widgets[3].setValue(20))
        baseline=task_plan.Task(fixture,'Set Volume to 60 and set Language to English',world=model)
        try:
            while baseline.pending:
                baseline.prepare()
                baseline.apply(True,lambda _:app.processEvents())
        except ValueError as exc:
            if 'Earlier goal changed' not in str(exc):raise
        else:raise RuntimeError('Missed a reset')
        model=World(model.path)
        forecast=task_plan.Task(fixture,'Set Volume to 55 and set Language to French',world=model)
        predicted=[]
        while forecast.pending:
            predicted.append(forecast.prepare())
            forecast.apply(True,lambda _:app.processEvents())
        if 'select Language' not in predicted[0] or widgets[3].value()!=55 or widgets[2].currentText()!='French':
            raise RuntimeError('Prediction failed')
    window.close()
    return dict(predicted_steps=predicted,composed_steps=composed,origins=origins,recalled_steps=reuse,reordered_steps=reordered,task_steps=steps,action_trials=trials,switch_trials=actions,proposals=proposals,trials=10,correct=sum(len({r['role'] for r in row['found'] if r['role']==r['expected']}) for row in results),
                wrong=sum(r['role']!=r['expected'] for row in results for r in row['found']),runs=results)
if __name__=='__main__':print(json.dumps(evaluate()))
