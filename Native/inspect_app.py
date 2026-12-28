"""Explicit one-shot desktop reader. Never starts a listener or sends input."""
import sys, os, time, json, tempfile
from pathlib import Path
from collections import deque

ROLES={
    'button':'button','push button':'button','axbutton':'button',
    'radiobutton':'radio','radio button':'radio','axradiobutton':'radio','axtab':'tab',
    'tabitem':'tab','page tab':'tab','axtab':'tab',
    'checkbox':'checkbox','check box':'checkbox','axcheckbox':'checkbox',
    'menuitem':'menu','menu item':'menu','axmenuitem':'menu',
    'hyperlink':'link','link':'link','axlink':'link'
}

def capture(reader):
    window=reader.focus()
    queue=deque([window])
    rows=[]
    visited=0
    while queue and visited<600 and len(rows)<150:
        el=queue.popleft()
        visited+=1
        role=reader.role(el).lower()
        if role in ('password text','edit','entry','axtextfield','axtextarea','axsecuretextfield','document','text'):
            continue
        if role in ROLES and reader.visible(el):
            name=reader.label(el).strip()[:120]
            if name:
                rows.append(dict(role=ROLES[role],name=name,id=reader.key(el)[:120],
                                 enabled=bool(reader.enabled(el)),visible=True,scope=reader.platform))
        queue.extend(reader.children(el)[:64])
    if not reader.current(window):raise RuntimeError('Focus changed. Snapshot discarded.')
    if not rows:raise RuntimeError('No supported controls. Try another window or check accessibility permissions.')
    return dict(format='finch.screen.1',source=reader.platform,controls=rows)

class Windows:
    platform='Windows'
    def __init__(self):
        import win32gui
        from pywinauto import Desktop
        self.gui=win32gui
        self.ui=Desktop(backend='uia')
    def focus(self):
        self.h=self.gui.GetForegroundWindow()
        if not self.h:raise RuntimeError('No foreground window')
        return self.ui.window(handle=self.h).wrapper_object()
    def current(self,w):return self.gui.GetForegroundWindow()==self.h
    def role(self,w):return 'edit' if w.element_info.element.CurrentIsPassword else (w.element_info.control_type or '')
    def visible(self,w):return w.is_visible() and not w.element_info.element.CurrentIsOffscreen
    def enabled(self,w):return w.is_enabled()
    def key(self,w):return w.element_info.automation_id or ''
    def label(self,w):return w.element_info.name or ''
    def children(self,w):return w.children()

class Mac:
    platform='macOS'
    def __init__(self):
        import ApplicationServices as ax
        self.ax=ax
        if not ax.AXIsProcessTrusted():raise RuntimeError('Grant Accessibility permission to your terminal and restart it.')
    def attr(self,w,k):
        err,v=self.ax.AXUIElementCopyAttributeValue(w,k,None)
        return v if not err else None
    def focus(self):
        app=self.attr(self.ax.AXUIElementCreateSystemWide(),'AXFocusedApplication')
        w=self.attr(app,'AXFocusedWindow') if app else None
        if not w:raise RuntimeError('No focused AX window')
        return w
    def current(self,w):return self.focus()==w
    def role(self,w):return str(self.attr(w,'AXRole') or '')
    def visible(self,w):return not self.attr(w,'AXHidden') and bool(self.attr(w,'AXSize'))
    def enabled(self,w):return bool(self.attr(w,'AXEnabled'))
    def label(self,w):return str(self.attr(w,'AXTitle') or self.attr(w,'AXDescription') or '')
    def key(self,w):return str(self.attr(w,'AXIdentifier') or '')
    def children(self,w):
        children=self.attr(w,'AXVisibleChildren')
        return list(self.attr(w,'AXChildren') or []) if children is None else list(children)

def main():
    print('One-time inspection of the focused window. Control labels and IDs may contain private information.')
    if input('Type READ and switch to a non-sensitive app within 5 seconds: ')!='READ':return
    time.sleep(5)
    if sys.platform=='win32':reader=Windows()
    elif sys.platform=='darwin':reader=Mac()
    elif sys.platform.startswith('linux'):
        from linux_atspi import Linux
        reader=Linux()
    else:raise RuntimeError('Unsupported desktop')
    obj=capture(reader)
    print(len(obj['controls']),'controls. First five labels:',[c['name'] for c in obj['controls'][:5]])
    if input('Type SAVE to write local JSON, or press Enter to discard: ')!='SAVE':return
    with tempfile.NamedTemporaryFile(mode='w',dir=Path.cwd(),prefix='Finch-screen-',suffix='.json',delete=False) as f:
        json.dump(obj,f)
    print('Open in Finch Portable > Native snapshot:',f.name)

if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('Inspection stopped: '+str(e))
