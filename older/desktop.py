"""Windows adapter. Observe only a selected visible Calculator or Notepad."""
import time
import ctypes
from skills import Halt,Miss

def signature(w):
    info=w.element_info
    return [info.control_type,info.automation_id or '',w.window_text()]

def describe(s):
    return s[2] or s[1] or s[0]

class Desktop:
    def __init__(self):
        import win32gui,win32api,win32process,psutil
        from pywinauto import Desktop as UI
        self.gui,self.api=win32gui,win32api
        self.ui=UI(backend='uia')
        self.process=lambda hwnd:psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).name().lower()

    def pressed(self,k):
        return bool(self.api.GetAsyncKeyState(k)&0x8000)

    pump=staticmethod(lambda:None)

    def check(self):
        self.pump()
        if self.pressed(27) or time.monotonic()>self.deadline:
            raise Halt('Stopped or timed out.')
        if self.gui.GetForegroundWindow()!=self.hwnd or self.process(self.hwnd)!=self.exe:
            raise Halt('Window changed. Stopped.')
        if any(self.pressed(k) for k in (16,17,18,91,92)):
            raise Halt('Release modifier keys before running.')

    def pause(self,seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            self.check()
            time.sleep(.025)

    def begin(self,app):
        for _ in range(40):
            self.pump()
            if self.pressed(27): raise Halt('Cancelled.')
            time.sleep(.1)
        self.hwnd=self.gui.GetForegroundWindow()
        self.exe=self.process(self.hwnd)
        self.win=self.ui.window(handle=self.hwnd).wrapper_object()
        allowed={'Calculator':('calculatorapp.exe','calculator.exe','applicationframehost.exe'),
                 'Notepad':('notepad.exe',)}
        if self.exe not in allowed[app]:
            raise Halt('Switch to '+app+' during the four-second countdown.')
        self.deadline=time.monotonic()+90
        self.check()
        if app=='Calculator' and not any(w.element_info.automation_id=='num1Button' for w in self.buttons()):
            raise Halt('Use Windows Calculator in Standard mode.')

    def buttons(self):
        return [w for w in self.win.descendants(control_type='Button')
                if w.element_info.automation_id in CALC and w.is_visible() and w.is_enabled()]

    def result(self):
        matches=[w for w in self.win.descendants() if w.element_info.automation_id=='CalculatorResults' and w.is_visible()]
        if len(matches)!=1: raise Halt('Cannot identify the Calculator display.')
        return signature(matches[0])

    def keymap(self):
        return {w.element_info.automation_id:signature(w) for w in self.buttons()}

    def number_matches(self,goal):
        import re
        def read():
            self.check()
            text=self.result()[2].replace('−','-').replace(',','').replace(' ','')
            match=re.fullmatch(r'[^0-9+.-]*(-?[0-9]+)',text)
            return match and int(match.group(1))==goal
        for _ in range(10):
            if read():
                self.pause(.2)
                return bool(read())
            self.pause(.1)
        return False

    def matches(self,goal):
        self.check()
        return self.result()==goal

    def verify(self,goal):
        for _ in range(12):
            if self.matches(goal):
                self.pause(.2)
                return self.matches(goal)
            self.pause(.1)
        return False

    def act(self,target,method):
        hits=[w for w in self.buttons() if signature(w)==target]
        if len(hits)!=1: raise Miss('Missing or ambiguous button: '+describe(target))
        w=hits[0]
        self.check()
        if method=='click':
            p=w.rectangle().mid_point()
            if signature(self.ui.from_point(p.x,p.y))!=target or ctypes.windll.user32.GetAncestor(self.gui.WindowFromPoint((p.x,p.y)),2)!=self.hwnd:
                raise Halt('Button is obscured. Stopped.')
            self.check()
            w.click_input()
        else:
            try: w.iface_invoke.Invoke()
            except Exception as e: raise Miss('Could not invoke button.') from e
        self.pause(.25)

    def record(self):
        self.begin('Calculator')
        steps=[]
        while True:
            self.check()
            if self.pressed(0x78): # F9
                self.pause(.3)
                return steps,self.result()
            if self.pressed(0x77): # F8
                pos=self.api.GetCursorPos()
                sig=signature(self.ui.from_point(*pos))
                if sig[1] not in CALC: raise Halt('Hover directly over a supported Calculator key.')
                if len(steps)>=20: raise Halt('Maximum 20 steps.')
                if not steps and sig[1]!='clearButton': raise Halt('Start with C (clear).')
                while self.pressed(0x77): self.pause(.03)
                self.act(sig,'click')
                steps.append(sig)
                ctypes.windll.user32.MessageBeep(0)
            time.sleep(.025)

    def inspect(self):
        self.begin('Calculator')
        return describe(self.result())+'\n'+', '.join(describe(signature(w)) for w in self.buttons())

    def type_text(self,text):
        self.begin('Notepad')
        editors=[w for w in self.win.descendants() if w.element_info.control_type in ('Document','Edit')
                 and w.is_visible() and w.element_info.element.CurrentHasKeyboardFocus and w.class_name() in ('Edit','RichEditD2DPT','RichEditD2D','RICHEDIT50W')]
        if len(editors)!=1: raise Halt('Place the caret in the Notepad document.')
        editor=editors[0]
        for ch in text:
            self.check()
            if not editor.element_info.element.CurrentHasKeyboardFocus: raise Halt('Editor lost focus.')
            send_char(ch)
            self.pause(.025)
        return 'Text sent. Check Notepad.'

CALC={f'num{i}Button' for i in range(10)}|{'clearButton','plusButton','minusButton',
      'multiplyButton','divideButton','equalButton','decimalSeparatorButton','negateButton',
      'backSpaceButton','clearEntryButton','percentButton','squareButton','squareRootButton'}

def send_char(ch):
    # Send Unicode packets directly. Punctuation is never parsed as shortcuts.
    from ctypes import wintypes as w
    class Key(ctypes.Structure):
        _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),('time',w.DWORD),('extra',ctypes.c_size_t)]
    class Body(ctypes.Union):
        _fields_=[('key',Key),('mouse',ctypes.c_byte*(32 if ctypes.sizeof(ctypes.c_void_p)==8 else 24))]
    class Input(ctypes.Structure):
        _fields_=[('kind',w.DWORD),('body',Body)]
    pair=(Input*2)()
    for item,flags in zip(pair,(4,6)):
        item.kind=1
        item.body.key=Key(0,ord(ch),flags,0,0)
    if ctypes.windll.user32.SendInput(2,pair,ctypes.sizeof(Input))!=2:
        raise Halt('Windows rejected keyboard input.')
