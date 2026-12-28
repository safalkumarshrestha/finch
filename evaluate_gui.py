"""Real offscreen dialogs in an isolated process. No external desktop connection."""
import os,json,tempfile,time
from pathlib import Path

def main(folder):
    os.environ.update(QT_QPA_PLATFORM='offscreen',HOME=folder,XDG_RUNTIME_DIR=folder,
                      XDG_CONFIG_HOME=folder,XDG_CACHE_HOME=folder,XDG_DATA_HOME=folder)
    from PyQt5.QtWidgets import QFontDialog,QTabWidget,QWidget,QCheckBox,QRadioButton
    from qgis.core import QgsApplication
    from qgis.gui import QgsNewVectorLayerDialog,QgsProjectionSelectionDialog
    from Native.qt_controls import QtControls
    from Native.controls import replay,observe_settings,interpret,demonstration,execute_sequence
    QgsApplication.setPrefixPath('/usr',True)
    global app
    app=QgsApplication([],False);app.initQgis()
    results=[]
    def show(w):
        w.show();w.activateWindow();app.processEvents()
        return QtControls(w,'isolated-evaluation')
    def trial(reader,command,check,goal=None):
        start=time.perf_counter()
        profile=goal or interpret(observe_settings(reader),command)
        trace=[]
        replay(reader,profile,trace.append,lambda _:app.processEvents())
        if not check():raise RuntimeError('Independent state check failed')
        replay(reader,profile,trace.append,lambda _:app.processEvents())
        if not check() or 'already set' not in trace[-1]:raise RuntimeError('Repeated action')
        results.append(dict(dialog=reader.identity(reader.dialog),command=command,trace=trace,
                            ms=round((time.perf_counter()-start)*1000,2)))
    font=QFontDialog();r=show(font)
    before=observe_settings(r)
    box=next(x for x in font.findChildren(QCheckBox) if r.label(x)=='Underline')
    box.click();app.processEvents()
    learned=demonstration(before,observe_settings(r))
    font.close();app.processEvents()
    font=QFontDialog();font.resize(820,490);r=show(font)
    trial(r,'Reproduce demonstrated underline',lambda:font.currentFont().underline(),learned)
    trial(r,'on strikeout',lambda:font.currentFont().strikeOut())
    font.close()
    w=QgsNewVectorLayerDialog();r=show(w)
    for label in ['M values','None']:
        trial(r,'select '+label,lambda:next(x for x in w.findChildren(QRadioButton) if x.text()==label).isChecked())
    w.close()
    w=QgsProjectionSelectionDialog();r=show(w)
    box=w.findChild(QCheckBox,'cbxHideDeprecated');prior=box.isChecked()
    trial(r,('off' if prior else 'on')+' deprecated',lambda:box.isChecked()!=prior)
    w.close()
    tabs=QTabWidget()
    for name in ['Overview','Layout','Data']:tabs.addTab(QWidget(),name)
    tabs.resize(700,400);r=show(tabs)
    trial(r,'select Layout',lambda:tabs.currentIndex()==1)
    from PyQt5.QtWidgets import QVBoxLayout
    tabs.setCurrentIndex(0)
    panel=tabs.widget(2)
    layout=QVBoxLayout(panel)
    target=QCheckBox('Show totals');layout.addWidget(target)
    app.processEvents()
    first=interpret(observe_settings(r),'select Data')
    tabs.setCurrentIndex(2);app.processEvents()
    second=interpret(observe_settings(r),'on totals')
    tabs.setCurrentIndex(0);app.processEvents()
    if target.isVisible():raise RuntimeError('Test prerequisite not met')
    trace=[];start=time.perf_counter()
    sequence={'app':first['app'],'stages':[first,second]}
    execute_sequence(r,sequence,trace.append,lambda _:app.processEvents())
    if tabs.currentIndex()!=2 or not target.isChecked():raise RuntimeError('Sequence failed')
    execute_sequence(r,sequence,trace.append,lambda _:app.processEvents())
    if trace[-1]!='Show totals already set':raise RuntimeError('Repeated sequence')
    results.append(dict(dialog=r.identity(tabs),command='Select Data then enable Show totals',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from Native.controls import tab_state,search_tabs
    tabs.setCurrentIndex(1);target.setChecked(False);app.processEvents()
    identity,approved,_=tab_state(r,tabs)
    start=time.perf_counter()
    route=search_tabs(r,tabs,(identity,approved),'Show totals',True,lambda _:app.processEvents())
    if target.isChecked() or tabs.currentIndex()!=1:raise RuntimeError('Discovery changed the setting or failed to restore Layout')
    trace=['Restored Layout with Show totals unchanged']
    tabs.resize(810,500);app.processEvents()
    execute_sequence(r,route,trace.append,lambda _:app.processEvents())
    if tabs.currentIndex()!=2 or not target.isChecked():raise RuntimeError('Discovered route failed')
    results.append(dict(dialog=identity,command='find on Show totals',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from PyQt5.QtWidgets import QTreeWidget,QTreeWidgetItem
    from Native.controls import navigate,scan
    tree=QTreeWidget();tree.setHeaderHidden(True);layout.addWidget(tree)
    group=QTreeWidgetItem(tree,['Display'])
    nested=QTreeWidgetItem(group,['Charts'])
    leaf=QTreeWidgetItem(nested,[''])
    option=QCheckBox('Show legend')
    tree.setItemWidget(leaf,0,option)
    tabs.setCurrentIndex(0);app.processEvents()
    start=time.perf_counter()
    route=navigate(r,tabs,identity,[g for g,_ in scan(r,tabs)],'Show legend','on',lambda _:app.processEvents())
    if option.isChecked() or group.isExpanded() or nested.isExpanded() or tabs.currentIndex()!=0:
        raise RuntimeError('Unexpected state after navigation')
    trace=['Returned to Overview without changing Show legend']
    execute_sequence(r,route,trace.append,lambda _:app.processEvents())
    if tabs.currentIndex()!=2 or not option.isChecked() or not nested.isExpanded() or not group.isExpanded():
        raise RuntimeError('Tree navigation failed')
    execute_sequence(r,route,trace.append,lambda _:app.processEvents())
    if trace[-1]!='Show legend already set':raise RuntimeError('Replay failed')
    results.append(dict(dialog=identity,command='navigate on Show legend',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from Native.controls import RoutePolicy,Stop
    tabs.setCurrentIndex(0);target.setChecked(False);app.processEvents()
    stale={'app':identity,'stages':[interpret(observe_settings(r),'select Layout'),second]}
    choices={'A old layout':stale,'B current data':sequence}
    path=Path(folder)/'routes.json'
    policy=RoutePolicy(path);policy.enabled=True
    args=(r,tabs,choices,'on','Show totals')
    trace=[];start=time.perf_counter()
    initial=policy.rank(*args)[0]
    if initial[2]!='A old layout':raise RuntimeError('Unexpected starting order')
    try:policy.execute(*args,initial,trace.append,lambda _:app.processEvents())
    except Stop as e:trace.append(str(e))
    else:raise RuntimeError('Stale route allowed')
    if target.isChecked() or tabs.currentIndex()!=1:raise RuntimeError('Unexpected fallback')
    tabs.setCurrentIndex(0);app.processEvents()
    policy=RoutePolicy(path)
    better=policy.rank(*args)[0]
    if better[2]!='B current data':raise RuntimeError('Failed to demote stale route')
    policy.execute(*args,better,trace.append,lambda _:app.processEvents())
    if not target.isChecked() or tabs.currentIndex()!=2:raise RuntimeError('Preferred route failed')
    tabs.setCurrentIndex(0);app.processEvents()
    ranking=RoutePolicy(path).rank(*args)
    if ranking[0][4:]!=(1,0) or ranking[1][4:]!=(0,1):raise RuntimeError('Incorrect rewards')
    results.append(dict(dialog=identity,command='suggest on Show totals',before=initial[2],after=ranking[0][2],trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from Native.controls import MissingTarget,plan_recovery,apply_recovery
    tabs.setCurrentIndex(2);target.setObjectName('totals-id');target.setChecked(False)
    app.processEvents()
    old=dict(app=identity,stages=[first,interpret(observe_settings(r),'on totals')])
    layout.removeWidget(target)
    QVBoxLayout(tabs.widget(1)).addWidget(target)
    tabs.setCurrentIndex(0);app.processEvents()
    args=(r,tabs,{'Only old route':old},'on','Show totals')
    trace=[];start=time.perf_counter()
    try:policy.execute(*args,policy.rank(*args)[0],trace.append,lambda _:app.processEvents())
    except MissingTarget as error:missing=error
    else:raise RuntimeError('Missing target not detected')
    if tabs.currentIndex()!=2 or target.isChecked():raise RuntimeError('Unexpected change before recovery')
    repaired=plan_recovery(r,tabs,missing,lambda _:app.processEvents())
    if tabs.currentIndex()!=2 or target.isChecked():raise RuntimeError('Recovery search changed the setting')
    trace.append('Search restored Data. Show totals unchanged.')
    apply_recovery(r,tabs,missing,repaired,trace.append,lambda _:app.processEvents())
    if tabs.currentIndex()!=1 or not target.isChecked():raise RuntimeError('Replanning failed')
    trace.append('Verified move from Data to Layout')
    results.append(dict(dialog=identity,command='Recover moved Show totals with one stale route',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from Native.controls import compose_plan,run_plan
    grid=QCheckBox('Show grid');grid.setObjectName('grid-id')
    tabs.widget(1).layout().addWidget(grid)
    tips=QCheckBox('Show tips');tips.setObjectName('tips-id')
    layout.insertWidget(0,tips)
    target.setChecked(False);tips.setChecked(True)
    tabs.setCurrentIndex(0);app.processEvents()
    layout_step=interpret(observe_settings(r),'select Layout')
    tabs.setCurrentIndex(1);app.processEvents()
    skills={name:dict(app=identity,stages=[layout_step,interpret(observe_settings(r),'on '+name)]) for name in ['grid','totals']}
    tabs.setCurrentIndex(2);app.processEvents()
    skills['tips']=dict(app=identity,stages=[first,interpret(observe_settings(r),'off tips')])
    for joiner,expected in [(' and ',[1,2]),(' then ',[1,2,1])]:
        tabs.setCurrentIndex(0);target.setChecked(False);grid.setChecked(False);tips.setChecked(True);app.processEvents()
        command=joiner.join(['on Show grid','off Show tips','on Show totals'])
        visits=[];tabs.currentChanged.connect(visits.append)
        trace=[];start=time.perf_counter()
        plan=compose_plan(r,tabs,skills,command,policy)
        if visits or grid.isChecked() or target.isChecked() or not tips.isChecked():raise RuntimeError('Planning changed the dialog')
        run_plan(r,tabs,plan,trace.append,lambda _:app.processEvents())
        tabs.currentChanged.disconnect(visits.append)
        if visits!=expected or not grid.isChecked() or not target.isChecked() or tips.isChecked():
            raise RuntimeError('Unexpected plan outcome: '+str(visits))
        results.append(dict(dialog=identity,command=command,routines=plan['names'],visits=visits,trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    from Native.controls import discover_plan,acquire_skills
    for labels in [('Show grid','Show totals','Show legend'),('Axis marks','Row counts','Color guide')]:
        tabs.setCurrentIndex(0);nested.setExpanded(False);group.setExpanded(False)
        for box,label in zip((grid,target,option),labels):
            box.setText(label);box.setChecked(False)
        target.setChecked(True)
        app.processEvents()
        command=f'on {labels[0]} and on {labels[2]} and off {labels[1]}'
        preview=[g for g,_ in scan(r,tabs)]
        visits=[];tabs.currentChanged.connect(visits.append)
        trace=[];start=time.perf_counter()
        plan=discover_plan(r,tabs,identity,preview,command,policy,lambda _:app.processEvents())
        tabs.currentChanged.disconnect(visits.append)
        if visits!=[1,0,2,0] or group.isExpanded() or nested.isExpanded() or grid.isChecked() or not target.isChecked() or option.isChecked():
            raise RuntimeError('Discovery changed the starting state or visited extra tabs')
        if len(plan['profile']['stages'])!=6:raise RuntimeError('Shared route was not grouped')
        candidates=run_plan(r,tabs,plan,trace.append,lambda _:app.processEvents())
        if not grid.isChecked() or target.isChecked() or not option.isChecked():
            raise RuntimeError('Unseen multi-goal plan failed')
        results.append(dict(dialog=identity,command=command,saved_routines=0,discovery_visits=visits,trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
        path=Path(folder)/'acquired.json'
        library=json.loads(path.read_text()) if path.exists() else {}
        names=acquire_skills(path,library,candidates,lambda _:True)
        if len(names)!=3:raise RuntimeError('Expected three separate routines')
        tabs.setCurrentIndex(0);nested.setExpanded(False);group.setExpanded(False)
        grid.setChecked(False);target.setChecked(True);option.setChecked(False)
        app.processEvents()
        reloaded=json.loads(path.read_text())
        single=compose_plan(r,tabs,reloaded,'off '+labels[1],policy)
        reuse=[]
        run_plan(r,tabs,single,reuse.append,lambda _:app.processEvents())
        if grid.isChecked() or target.isChecked() or option.isChecked():raise RuntimeError('Failed isolated reuse')
        results.append(dict(dialog=identity,acquired=names,reused=single['names'],trace=reuse))
    from Native.controls import english_settings
    grid.setText('Show grid');grid.setChecked(False)
    tips.setText('Show tips');tips.setChecked(True)
    tabs.setCurrentIndex(0);app.processEvents()
    for utterance,expected in [('Could you hide tips after showing the grid?', ['Show grid verified','Show tips verified']),
                                ('Please switch Show grid off.', ['Show grid verified'])]:
        trace=[];start=time.perf_counter()
        command=english_settings(utterance)
        preview=[g for g,_ in scan(r,tabs)]
        plan=discover_plan(r,tabs,identity,preview,command,policy,lambda _:app.processEvents())
        run_plan(r,tabs,plan,trace.append,lambda _:app.processEvents())
        actual=[line for line in trace if line in ('Show grid verified','Show tips verified')]
        if actual!=expected or tips.isChecked() or grid.isChecked()!=(len(expected)==2):
            raise RuntimeError('English request did not match the resulting controls')
        results.append(dict(dialog=identity,command=utterance,parsed=command,trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    tabs.close()
    from Native.controls import pin_window,run_queue
    first=QFontDialog();second=QFontDialog()
    first.setWindowTitle('Report font');second.setWindowTitle('Caption font')
    a=show(first)
    queue=[pin_window(a,interpret(observe_settings(a),'on underline'))]
    b=show(second)
    queue.append(pin_window(b,interpret(observe_settings(b),'on strikeout')))
    a.activate(first)
    trace=[];start=time.perf_counter()
    run_queue(queue,trace.append,lambda _:app.processEvents())
    if (not first.currentFont().underline() or first.currentFont().strikeOut() or
            not second.currentFont().strikeOut() or second.currentFont().underline() or
            not b.current(second)):raise RuntimeError('Mixed up windows')
    results.append(dict(dialog='Two QFontDialogs',command='Underline report, strike out caption',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    first.close();second.close()
    from Native.controls import start_demo,finish_demo,template,bind_next,save
    start=time.perf_counter()
    demos=[]
    for title,label in [('Report','Underline'),('Caption','Strikeout')]:
        dialog=QFontDialog();dialog.setWindowTitle(title)
        reader=show(dialog)
        record=start_demo(reader)
        next(x for x in dialog.findChildren(QCheckBox) if reader.label(x)==label).click()
        app.processEvents()
        demos.append(finish_demo(record))
        dialog.close()
    path=Path(folder)/'workflow.json'
    save(path,{'Formatting':template(demos)})
    items=json.loads(path.read_text())['Formatting']
    pending=[]
    for title in ['Report','Caption']:
        dialog=QFontDialog();dialog.setWindowTitle(title);dialog.resize(890,510)
        pending.append(bind_next(items,pending,show(dialog)))
    report,caption=[r.window for r,_ in pending]
    trace=[]
    for _ in range(2):
        pending[0][0].activate(report)
        run_queue(pending,trace.append,lambda _:app.processEvents())
        if (not report.currentFont().underline() or report.currentFont().strikeOut() or
                caption.currentFont().underline() or not caption.currentFont().strikeOut()):
            raise RuntimeError('Demonstrated workflow failed')
    if sum('already set' in x for x in trace)!=2:raise RuntimeError('Repeated workflow changed state')
    results.append(dict(dialog='Reopened QFontDialogs',command='Learn, save, reload, rebind and replay twice',trace=trace,ms=round((time.perf_counter()-start)*1000,2)))
    report.close();caption.close()
    from Native.controls import TimingPolicy
    import statistics
    font=QFontDialog();reader=show(font)
    path=Path(folder)/'timing.json'
    samples=[]
    for mode,count in [('fixed',6),('training',6),('reload',6)]:
        if mode=='training':
            reader.timing=TimingPolicy(path);reader.timing.enabled=True
        if mode=='reload':reader.timing=TimingPolicy(path)
        for n in range(count):
            command=('off' if font.currentFont().underline() else 'on')+' underline'
            profile=interpret(observe_settings(reader),command)
            trace=[];delays=[]
            def pause(delay):
                delays.append(round(delay*1000))
                time.sleep(delay);app.processEvents()
            start=time.perf_counter()
            replay(reader,profile,trace.append,pause)
            ms=round((time.perf_counter()-start)*1000,2)
            if font.currentFont().underline()!=command.startswith('on') or 'verified' not in trace[-1]:
                raise RuntimeError('Unverified timing trial')
            samples.append(dict(mode=mode,ms=ms,waits=delays))
    if not reader.timing.enabled or len(reader.timing.rows)!=1:raise RuntimeError('Timing history lost')
    medians={mode:statistics.median(s['ms'] for s in samples if s['mode']==mode) for mode in ('fixed','training','reload')}
    results.append(dict(dialog='QFontDialog',command='Adaptive verification timing',samples=samples,median_ms=medians))
    font.close()
    import sys
    if '--pixels' in sys.argv:
        import subprocess,vision
        from PyQt5.QtGui import QImage
        from PyQt5.QtWidgets import QStyle,QStyleOptionButton
        dialog=QFontDialog();dialog.resize(740,510);show(dialog)
        controls={b.text().replace('&',''):b for b in dialog.findChildren(QCheckBox)}
        controls['Underline'].setChecked(True);controls['Strikeout'].setChecked(False)
        app.processEvents()
        for scale,flip in ((1,False),(2,False),(1,True),(2,True)):
            controls['Underline'].setChecked(not flip);controls['Strikeout'].setChecked(flip)
            app.processEvents()
            image=dialog.grab().toImage().scaled(dialog.width()*scale,dialog.height()*scale).convertToFormat(QImage.Format_RGBA8888)
            rgba=image.bits().asstring(image.byteCount())
            rgb=bytearray(rgba);del rgb[3::4]
            words=vision.recognize(bytes(rgb),image.width(),image.height())
            js="""const V=require('./Portable/vision.js'),img={width:%d,height:%d,data:require('fs').readFileSync(0)};
            console.log(JSON.stringify(['Underline','Strikeout'].map(label=>V.checkbox(img,%s,label))))"""%(image.width(),image.height(),json.dumps(words))
            found=json.loads(subprocess.check_output(['node','-e',js],input=rgba,cwd=Path(__file__).parent,timeout=12))
            for name,box in zip(('Underline','Strikeout'),found):
                b=controls[name]
                opt=QStyleOptionButton();opt.initFrom(b)
                rect=b.style().subElementRect(QStyle.SE_CheckBoxIndicator,opt,b)
                center=b.mapTo(dialog,rect.center())
                error=max(abs(x*scale-y) for x,y in zip((center.x(),center.y()),box['center']))
                if error>2*scale or box['state']!=('marked' if b.isChecked() else 'empty'):
                    raise RuntimeError('Incorrect pixel prediction '+str((name,box,error)))
                score=vision.pixel_model.verify(vision.Frame((),image.width(),image.height(),bytes(rgb)),box)
                results.append(dict(dialog='QFontDialog pixels only',neural_score=round(score,5),command=name,scale=scale,box=box,max_axis_error_px=error))
        screenshot=Path(folder)/'fixture.png'
        if not image.save(str(screenshot)):raise RuntimeError('Screenshot fixture unavailable')
        output=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('vision.py')),str(screenshot),'Strikeout'],timeout=40))
        if not output['read_only'] or output['state']!='marked':raise RuntimeError('Read-only screenshot test failed')
        results.append(dict(dialog='Read-only screenshot CLI',result=output))
        from PyQt5.QtCore import QPoint,Qt
        from PyQt5.QtTest import QTest
        class LiveQt:
            clicks=0
            def frame(self):
                if app.activeWindow()!=dialog:raise RuntimeError('Lost focus')
                im=dialog.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
                raw=bytearray(im.bits().asstring(im.byteCount()));del raw[3::4]
                return vision.Frame((id(dialog),dialog.pos().x(),dialog.pos().y()),im.width(),im.height(),bytes(raw))
            def target(self,point):return dialog.childAt(QPoint(*point))
            def click(self,point,target):
                if target!=self.target(point):raise RuntimeError('Hit test changed')
                self.clicks+=1
                QTest.mouseClick(target,Qt.LeftButton,pos=target.mapFrom(dialog,QPoint(*point)))
                app.processEvents()
        source=LiveQt()
        for goal,expected in [(True,1),(True,1),(False,2)]:
            start=time.perf_counter()
            review=vision.PixelReview(source,'Underline',goal)
            verdict=review.apply(True,lambda _:app.processEvents())
            if (source.clicks!=expected or controls['Underline'].isChecked()!=goal or
                    not controls['Strikeout'].isChecked()):raise RuntimeError('Pixel action failed')
            results.append(dict(dialog='Live Qt pixel action',goal=goal,verdict=verdict,clicks_so_far=source.clicks,ms=round(1000*(time.perf_counter()-start),1)))
        dialog.close()
        from PyQt5.QtWidgets import QDialog,QLineEdit,QComboBox,QPushButton,QLabel
        dialog=QDialog();dialog.resize(640,320)
        dialog.setStyleSheet("QDialog {background: white} QWidget {font-size: 21px; color: black} QLineEdit,QComboBox,QPushButton {background:white;border: 1px solid #aaa;padding: 6px;}")
        labels=[]
        for y,name in [(36,'Query'),(111,'Category')]:
            field=QLabel(name,dialog);field.setGeometry(28,y,160,46);labels.append(field)
        edit=QLineEdit(dialog);edit.setGeometry(235,36,305,46)
        combo=QComboBox(dialog);combo.addItems(['Title','Author']);combo.setGeometry(235,111,305,46)
        button=QPushButton('Preview',dialog);button.setGeometry(235,195,205,49)
        status=QLabel('',dialog);status.setGeometry(28,255,240,46)
        button.clicked.connect(lambda:status.setText('Ready'))
        show(dialog);button.setFocus();app.processEvents()
        class FormQt(LiveQt):
            def marker(self,t,s):
                return t[0].currentIndex() if s.role=='choose' else bool(t[0].text())
            def controls(self,role):
                cls={'fill':QLineEdit,'choose':QComboBox,'press':QPushButton}[role]
                return [(c,(c.x(),c.y(),c.x()+c.width(),c.y()+c.height())) for c in dialog.findChildren(cls) if c.isVisible() and c.isEnabled()]
            def value(self,t,s):
                return t[0].currentText() if s.role=='choose' else t[0].text()
            def act(self,t,s):
                c=t[0]
                if s.role=='fill':QTest.keyClicks(c,s.value)
                elif s.role=='choose':c.setCurrentText(s.value)
                else:QTest.mouseClick(c,Qt.LeftButton)
                app.processEvents()
        src=FormQt()
        for step in vision.parse_form('fill Query with Mars then choose Author for Category then press Preview expect Ready'):
            item=vision.FormReview(src,step)
            verdict=item.apply(True,lambda _:app.processEvents())
            results.append(dict(dialog='Qt form',role=step.role,verdict=verdict))
        if (edit.text(),combo.currentText(),status.text())!=('Mars','Author','Ready'):raise RuntimeError('Wrong form state')
        edit.clear();combo.setCurrentIndex(0);status.clear();app.processEvents()
        before=vision.form_snapshot(src)
        edit.setText('Mars');combo.setCurrentIndex(1);app.processEvents()
        learned=vision.learn_form('QtTest',before,vision.form_snapshot(src),'press Preview expect Ready')
        stored=json.dumps(learned)
        if 'Mars' in stored or 'Author' in stored:raise RuntimeError('Demonstration value retained.')
        edit.clear();dialog.resize(700,350);app.processEvents()
        trace=[]
        for step in vision.bind_form(json.loads(stored),'QtTest',{'Query':'Saturn','Category':'Title'}):
            trace.append(vision.FormReview(src,step).apply(True,lambda _:app.processEvents()))
        if (edit.text(),combo.currentText(),status.text())!=('Saturn','Title','Ready'):raise RuntimeError('Form adaptation failed')
        results.append(dict(dialog='Qt form',command='Demonstrate and replay new values',trace=trace,template=learned))
        history=vision.FormDiscovery(Path(folder)/'discovery.db')
        history.configure('on')
        for n,(query,category) in enumerate([('Mars','Author'),('Saturn','Title')]):
            edit.clear();status.clear();combo.setCurrentIndex(n);app.processEvents()
            steps=vision.parse_form(f'fill Query with {query} then choose {category} for Category then press Preview expect Ready')
            run=vision.VerifiedFormRun(steps)
            for step in steps:
                run.apply(vision.FormReview(src,step),True,lambda _:app.processEvents())
            if (edit.text(),combo.currentText(),status.text())!=(query,category,'Ready'):raise RuntimeError('Incorrect discovery trial')
            history=vision.FormDiscovery(history.path)
            candidate=run.suggest(history,'QtTest',{})
            if (n==0 and candidate is not None) or (n==1 and candidate!=learned):raise RuntimeError('Incorrect suggestion threshold')
        results.append(dict(dialog='Qt form',command='Discover repeated form after restart',verified_runs=2,proposed=candidate))
        predictor=vision.NextForm(Path(folder)/'next.db')
        predictor.configure('on')
        forms={'query':dict(app='QtTest',steps=[learned['steps'][0]]),
               'category':dict(app='QtTest',steps=[learned['steps'][1]])}
        sequence=['query','category','query','category','query']
        predictions=[]
        for i,name in enumerate(sequence):
            edit.clear();status.clear();combo.setCurrentIndex(0);app.processEvents()
            values={'Query':'Mars'} if name=='query' else {'Category':'Author'}
            steps=vision.bind_form(forms[name],'QtTest',values)
            run=vision.VerifiedFormRun(steps)
            run.apply(vision.FormReview(src,steps[0]),True,lambda _:app.processEvents())
            predictor=vision.NextForm(predictor.path)
            guess=run.predict(predictor,'QtTest',name,forms,now=100+i)
            predictions.append(guess['name'] if guess else None)
        if predictions!=[None,None,None,None,'category'] or combo.currentIndex()!=0:
            raise RuntimeError('Unexpected prediction or automatic action')
        results.append(dict(dialog='Qt form',command='Predict next saved form',sequence=sequence,predictions=predictions))
        dialog.close()
    print(json.dumps(dict(backend='Qt offscreen, in process',runs=results,verified=len(results)),indent=2))

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as directory:
        try:main(directory)
        finally:
            if 'app' in globals():
                import gc
                gc.collect()
                app.processEvents()
                app.exitQgis()

