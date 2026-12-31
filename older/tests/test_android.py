"""Compile the production target matcher against minimal fake API objects."""
import shutil,subprocess,tempfile,unittest
from pathlib import Path
base=Path(__file__).resolve().parents[1]/'Native/Android'
sources=list((base/'app/src/main/java/local/finch/reader').glob('*.java'))
def jdk():
    if not shutil.which('java'):return False
    return 'jdk.compiler@' in subprocess.run(['java','--list-modules'],text=True,capture_output=True).stdout
@unittest.skipUnless(jdk(),'JDK 17+ required for Java harness')
class Android(unittest.TestCase):
    def test_parse(self):
        subprocess.run(['java',base/'ParseCheck.java',*sources],check=True)
    def test_match(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'SystemClock.java').write_text('''package android.os;
public class SystemClock {public static long now=10;public static long elapsedRealtime(){return now;}}''')
            (p/'AccessibilityNodeInfo.java').write_text('''package android.view.accessibility;
public class AccessibilityNodeInfo {
 public boolean editable=false,enabled=true; public String label="Grid"; public int window=4;
 public String app="sample";public AccessibilityNodeInfo child;
 public int getWindowId(){return window;} public String getPackageName(){return app;}
 public String kind="android.widget.CheckBox"; public String getClassName(){return kind;}
 public String getText(){return label;} public boolean isVisibleToUser(){return true;}
 public boolean isChecked(){return false;} public boolean isEnabled(){return enabled;}
 public boolean isClickable(){return true;} public boolean isCheckable(){return true;}
 public boolean isEditable(){return editable;} public boolean isPassword(){return false;}
 public String getViewIdResourceName(){return "sample:id/grid";}
 public int getChildCount(){return child==null?0:1;}
 public AccessibilityNodeInfo getChild(int i){return child;}
}''')
            (p/'Probe.java').write_text('''package local.finch.reader;
import android.view.accessibility.AccessibilityNodeInfo;
class Probe {
 public static void main(String[] args){
  var n=new AccessibilityNodeInfo();var choice=new OneChange(n);
  choice.arm();assert choice.resolve(n)==n;
  for(String type:new String[]{"android.widget.Switch","android.widget.RadioButton"}){
    n.kind=type;assert choice.resolve(n)==null;
    var next=new OneChange(n);next.arm();assert next.resolve(n)==n;assert next.goal;
  }
  n.kind="android.widget.Button";assert !OneChange.eligible(n);n.kind="android.widget.CheckBox";
  n.window=6;assert choice.resolve(n)==null;n.window=4;
  n.app="other";assert choice.resolve(n)==null;n.app="sample";
  n.child=new AccessibilityNodeInfo();assert choice.resolve(n)==null;n.child=null;
  n.enabled=false;assert choice.resolve(n)==null;n.enabled=true;
  n.label="Other";assert choice.resolve(n)==null;n.label="Grid";
  n.editable=true;assert choice.resolve(n)==null;n.editable=false;
  android.os.SystemClock.now=30011;assert choice.resolve(n)==null;
 }
}''')
            change=next(x for x in sources if x.name=='OneChange.java')
            subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-d',p,change,*p.glob('*.java')],check=True)
            subprocess.run(['java','-ea','-cp',p,'local.finch.reader.Probe'],check=True)
