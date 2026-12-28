"""In-process PyQt5 adapter for a cooperating application on its GUI thread."""
from PyQt5.QtWidgets import QApplication,QCheckBox,QRadioButton,QTabBar,QTreeWidget,QTreeWidgetItem
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from .controls import Stop

class QtControls:
    def __init__(self,dialog,scope):
        self.dialog=dialog
        self.scope=scope
    def window_token(self,w):return w.windowTitle(),id(w)
    def activate(self,w):
        if not w.isVisible():raise Stop('Window closed.')
        w.activateWindow()
        QApplication.processEvents()
    def focus(self):
        if not self.current(self.dialog):raise Stop('No active dialog.')
        return self.dialog
    def current(self,w):
        return w is self.dialog and w.isVisible() and QApplication.activeWindow() is w
    def identity(self,w):return self.scope+'/'+w.metaObject().className()
    def role(self,e):
        if isinstance(e,QTreeWidgetItem):return 'tree item'
        if isinstance(e,tuple):return 'page tab'
        if isinstance(e,QRadioButton):return 'radio button'
        if isinstance(e,QCheckBox):return 'check box'
        return 'window'
    def children(self,w):
        if w is not self.dialog:return []
        result=w.findChildren(QCheckBox)+w.findChildren(QRadioButton)
        for bar in w.findChildren(QTabBar):result.extend((bar,i) for i in range(bar.count()))
        for tree in w.findChildren(QTreeWidget):
            pending=[tree.invisibleRootItem()]
            while pending:
                parent=pending.pop()
                for i in range(parent.childCount()):
                    item=parent.child(i)
                    if item.childCount() and not item.isHidden():
                        result.append(item)
                        if len(result)>800:raise Stop('Too many controls.')
                        if item.isExpanded():pending.append(item)
        return result
    def visible(self,e):
        if isinstance(e,QTreeWidgetItem):
            tree=e.treeWidget()
            return tree.isVisible() and tree.viewport().rect().intersects(tree.visualItemRect(e))
        if isinstance(e,tuple):
            b,i=e
            return b.isVisible() and b.isTabVisible(i) and b.rect().contains(b.tabRect(i).center())
        return e.isVisible()
    def label(self,e):
        if isinstance(e,QTreeWidgetItem):return e.text(0)
        text=e[0].tabText(e[1]) if isinstance(e,tuple) else e.text()
        return text.replace('&&','\0').replace('&','').replace('\0','&')
    def key(self,e):
        if isinstance(e,QTreeWidgetItem):return e.treeWidget().objectName()
        return (e[0] if isinstance(e,tuple) else e).objectName()
    def enabled(self,e):
        if isinstance(e,QTreeWidgetItem):return not e.isDisabled() and e.treeWidget().isEnabled()
        if isinstance(e,tuple):return e[0].isEnabled() and e[0].isTabEnabled(e[1])
        return e.isEnabled()
    def checked(self,e):
        if isinstance(e,QTreeWidgetItem):return e.isExpanded()
        if isinstance(e,tuple):return e[0].currentIndex()==e[1]
        if isinstance(e,QCheckBox) and e.checkState()==Qt.PartiallyChecked:return None
        return e.isChecked()
    def toggle(self,e):
        if not self.current(self.dialog) or not self.enabled(e) or not self.visible(e):raise Stop('Unavailable target.')
        if isinstance(e,QTreeWidgetItem):e.setExpanded(not e.isExpanded())
        elif isinstance(e,tuple):
            bar,i=e
            QTest.mouseClick(bar,Qt.LeftButton,pos=bar.tabRect(i).center())
        else:e.click()
        QApplication.processEvents()
