"""libatspi one-shot process. Keep accessible references alive until process exit."""
import ctypes as c
import os
P,I,S=c.c_void_p,c.c_int,c.c_char_p
class EnumValue(c.Structure):
    _fields_=[('value',I),('name',S),('nick',S)]
def bind(lib,name,out,*args):
    f=getattr(lib,name)
    f.restype=out
    f.argtypes=args
    return f

class Linux:
    platform='Linux'
    def __init__(self):
        lib=c.CDLL('libatspi.so.0')
        g=c.CDLL('libgobject-2.0.so.0')
        self.free=bind(g,'g_free',None,P)
        klass=bind(g,'g_type_class_ref',P,c.c_size_t)(bind(lib,'atspi_state_type_get_type',c.c_size_t)())
        lookup=bind(g,'g_enum_get_value_by_name',c.POINTER(EnumValue),P,S)
        self.flags={k:lookup(klass,('ATSPI_STATE_'+k).encode()).contents.value for k in ('ACTIVE','ENABLED','VISIBLE','SHOWING')}
        self.init=bind(lib,'atspi_init',I)
        self.desktop=bind(lib,'atspi_get_desktop',P,I)
        self.count=bind(lib,'atspi_accessible_get_child_count',I,P,P)
        self.child=bind(lib,'atspi_accessible_get_child_at_index',P,P,I,P)
        self.states=bind(lib,'atspi_accessible_get_state_set',P,P)
        self.contains=bind(lib,'atspi_state_set_contains',I,P,I)
        self.text={k:bind(lib,'atspi_accessible_get_'+k,P,P,P) for k in ['role_name','name','accessible_id'] if hasattr(lib,'atspi_accessible_get_'+k)}
    def read(self,w,k):
        if k not in self.text:return ''
        p=self.text[k](w,None)
        if not p:return ''
        try:return c.string_at(p).decode('utf8','replace')
        finally:self.free(p)
    def flag(self,w,k):
        s=self.states(w)
        return bool(s and self.contains(s,self.flags[k]))
    def children(self,w):
        return [child for i in range(min(64,self.count(w,None))) if (child:=self.child(w,i,None))]
    def focus(self):
        if not os.environ.get('DBUS_SESSION_BUS_ADDRESS') and not os.environ.get('DISPLAY'):
            raise RuntimeError('Run from your graphical desktop session.')
        if self.init() not in (0,1):raise RuntimeError('AT-SPI initialization failed')
        d=self.desktop(0)
        if not d:raise RuntimeError('Desktop unavailable')
        wins=[w for app in self.children(d) for w in self.children(app) if self.current(w)]
        if len(wins)!=1:raise RuntimeError('Need one active accessible window.')
        return wins[0]
    def current(self,w):return self.flag(w,'ACTIVE')
    def role(self,w):return self.read(w,'role_name')
    def visible(self,w):return self.flag(w,'VISIBLE') and self.flag(w,'SHOWING')
    def enabled(self,w):return self.flag(w,'ENABLED')
    def key(self,w):return self.read(w,'accessible_id')
    def label(self,w):return self.read(w,'name')

class Boxes(Linux):
    def window_token(self,w):
        pid=self.pid(w,None)
        if not pid:raise RuntimeError('Window closed.')
        return self.label(w),(pid,w)
    def activate(self,w):
        lib=c.CDLL('libatspi.so.0')
        component=bind(lib,'atspi_accessible_get_component_iface',P,P,P)(w,None)
        if not component or not bind(lib,'atspi_component_grab_focus',I,P,P)(component,None):
            raise RuntimeError('Focus request rejected.')
    def __init__(self):
        super().__init__()
        lib=c.CDLL('libatspi.so.0')
        g=c.CDLL('libgobject-2.0.so.0')
        klass=bind(g,'g_type_class_ref',P,c.c_size_t)(bind(lib,'atspi_state_type_get_type',c.c_size_t)())
        lookup=bind(g,'g_enum_get_value_by_name',c.POINTER(EnumValue),P,S)
        for k in ('CHECKED','INDETERMINATE','SELECTED','EXPANDABLE','EXPANDED'):
            self.flags[k]=lookup(klass,('ATSPI_STATE_'+k).encode()).contents.value
        self.pid=bind(lib,'atspi_accessible_get_process_id',c.c_uint,P,P)
        self.iface=bind(lib,'atspi_accessible_get_action_iface',P,P)
        self.num=bind(lib,'atspi_action_get_n_actions',I,P,P)
        self.title=bind(lib,'atspi_action_get_action_name',P,P,I,P)
        self.act=bind(lib,'atspi_action_do_action',I,P,I,P)
    def children(self,w):
        if self.count(w,None)>64:raise RuntimeError('Too many children to disambiguate.')
        return super().children(w)
    def identity(self,w):
        return os.readlink('/proc/%d/exe'%self.pid(w,None))
    def checked(self,w):
        if self.role(w).lower()=='tree item':return self.flag(w,'EXPANDED') if self.flag(w,'EXPANDABLE') else None
        if self.role(w).lower()=='page tab':return self.flag(w,'SELECTED')
        return None if self.flag(w,'INDETERMINATE') else self.flag(w,'CHECKED')
    def toggle(self,w):
        iface=self.iface(w)
        if not iface:raise RuntimeError('No AT-SPI action interface.')
        allowed=(b'click',b'toggle',b'press',b'select',b'activate')
        if self.role(w).lower()=='tree item':
            allowed=(b'expand or contract',b'expand or collapse',b'collapse' if self.checked(w) else b'expand')
        for i in range(self.num(iface,None)):
            addr=self.title(iface,i,None)
            if not addr:continue
            name=c.string_at(addr).lower();self.free(addr)
            if name in allowed:
                if self.act(iface,i,None):return
                break
        raise RuntimeError('No supported checkbox action.')
