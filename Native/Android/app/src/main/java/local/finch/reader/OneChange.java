package local.finch.reader;

import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Objects;

// A single local change, armed by an explicit review. Never handles events.
final class OneChange {
    final String pkg, resource, label, kind;
    final int window;
    final boolean goal;
    long expires;
    OneChange(AccessibilityNodeInfo n){
        pkg=n.getPackageName().toString();
        window=n.getWindowId();
        resource=n.getViewIdResourceName();
        label=n.getText().toString().trim();
        kind=String.valueOf(n.getClassName());
        goal=kind.equals("android.widget.RadioButton")||!n.isChecked();
    }
    static boolean eligible(AccessibilityNodeInfo n){
        return n.isVisibleToUser()&&n.isEnabled()&&n.isClickable()&&n.isCheckable()
            &&!n.isPassword()&&!n.isEditable()&&n.getPackageName()!=null
            &&supported(String.valueOf(n.getClassName()))
            &&n.getViewIdResourceName()!=null&&n.getText()!=null
            &&!n.getText().toString().trim().isEmpty()&&n.getText().length()<=100
            &&!n.getText().toString().matches("(?s).*[\\p{Cc}\\p{Cf}].*");
    }
    static boolean supported(String type){
        return type.equals("android.widget.CheckBox")||type.equals("android.widget.Switch")||type.equals("android.widget.RadioButton");
    }
    String title(){return (kind.equals("android.widget.RadioButton")?"Select ":goal?"Turn on ":"Turn off ")+label+"\n"+pkg+" • "+resource;}
    void arm(){expires=SystemClock.elapsedRealtime()+30000;}
    AccessibilityNodeInfo resolve(AccessibilityNodeInfo root){
        if(root==null||expires==0||SystemClock.elapsedRealtime()>expires||window!=root.getWindowId()||
           !pkg.contentEquals(String.valueOf(root.getPackageName())))return null;
        AccessibilityNodeInfo found=null;
        ArrayDeque<AccessibilityNodeInfo> queue=new ArrayDeque<>();
        queue.add(root);int count=0;
        while(!queue.isEmpty()){
            if(++count>600)return null;
            AccessibilityNodeInfo n=queue.remove();
            if(n.isEditable()||n.isPassword())continue;
            if(Objects.equals(resource,n.getViewIdResourceName())&&n.isVisibleToUser()){
                if(found!=null||!kind.equals(String.valueOf(n.getClassName()))||!eligible(n)||!pkg.equals(n.getPackageName().toString())||
                    !label.equals(n.getText().toString().trim()))return null;
                found=n;
            }
            if(n.getChildCount()>64)return null;
            for(int i=0;i<n.getChildCount();i++){
                AccessibilityNodeInfo child=n.getChild(i);
                if(child==null||queue.size()>600)return null;
                queue.add(child);
            }
        }
        return found;
    }
}
