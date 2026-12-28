package local.finch.reader;
import android.accessibilityservice.*;
import android.view.accessibility.*;
import android.widget.Toast;
import java.util.ArrayDeque;
import org.json.*;

public final class Reader extends AccessibilityService {
    static String snapshot="";
    static final java.util.ArrayList<OneChange> choices=new java.util.ArrayList<>();
    static OneChange armed;
    private boolean verifying=false;
    private void message(String text){Toast.makeText(this,text,Toast.LENGTH_LONG).show();}
    private void shortcut(){
        if(verifying)return;
        if(armed==null){capture();return;}
        OneChange request=armed;
        armed=null;
        choices.clear();
        try{
            AccessibilityNodeInfo target=request.resolve(getRootInActiveWindow());
            if(target==null){message("Expired, ambiguous or changed target. No action.");return;}
            if(target.isChecked()==request.goal){message("Already set.");return;}
            if(!target.performAction(AccessibilityNodeInfo.ACTION_CLICK)){
                message("Change rejected. No retry.");return;
            }
            verifying=true;
            new android.os.Handler(getMainLooper()).postDelayed(()->{
                try{
                    AccessibilityNodeInfo after=request.resolve(getRootInActiveWindow());
                    message(after!=null&&after.isChecked()==request.goal?"Change verified.":"Could not verify. Check the app.");
                }catch(Exception e){message("Could not verify. Check the app.");}
                finally{verifying=false;}
            },600);
        }catch(Exception e){message("Stopped. Check the app.");}
    }
    final AccessibilityButtonController.AccessibilityButtonCallback callback =
        new AccessibilityButtonController.AccessibilityButtonCallback(){
            @Override public void onClicked(AccessibilityButtonController c){shortcut();}
        };
    @Override protected void onServiceConnected(){
        getAccessibilityButtonController().registerAccessibilityButtonCallback(callback);
    }
    @Override public void onDestroy(){
        getAccessibilityButtonController().unregisterAccessibilityButtonCallback(callback);
        snapshot="";armed=null;choices.clear();
        super.onDestroy();
    }
    @Override public void onAccessibilityEvent(AccessibilityEvent e){}
    @Override public void onInterrupt(){}
    private String limit(CharSequence t){
        if(t==null)return "";
        String s=t.toString().trim();
        return s.substring(0,Math.min(s.length(),120));
    }
    private void capture(){
        snapshot="";choices.clear();
        java.util.ArrayList<OneChange> candidates=new java.util.ArrayList<>();
        try{
            AccessibilityNodeInfo root=getRootInActiveWindow();
            if(root==null)throw new IllegalStateException();
            ArrayDeque<AccessibilityNodeInfo> queue=new ArrayDeque<>();
            queue.add(root);
            JSONArray rows=new JSONArray();
            int visited=0;
            while(!queue.isEmpty() && visited++<600 && rows.length()<150){
                AccessibilityNodeInfo n=queue.remove();
                if(n.isPassword()||n.isEditable())continue;
                if(OneChange.eligible(n)&&!("android.widget.RadioButton".equals(String.valueOf(n.getClassName()))&&n.isChecked()))candidates.add(new OneChange(n));
                String cls=String.valueOf(n.getClassName());
                String role="";
                if(cls.equals("android.widget.Button")||cls.equals("android.widget.ImageButton"))role="button";
                if(cls.equals("android.widget.CheckBox"))role="checkbox";
                if(cls.equals("android.widget.Switch"))role="switch";
                if(cls.equals("android.widget.RadioButton"))role="radio";
                if(!role.isEmpty()&&n.isVisibleToUser()){
                    String name=limit(n.getContentDescription());
                    if(name.isEmpty())name=limit(n.getText());
                    if(!name.isEmpty())rows.put(new JSONObject().put("role",role).put("name",name)
                       .put("id",limit(n.getViewIdResourceName())).put("scope","Android")
                       .put("visible",true).put("enabled",n.isEnabled()));
                }
                for(int i=0;i<Math.min(64,n.getChildCount())&&queue.size()<600;i++){
                    AccessibilityNodeInfo child=n.getChild(i);
                    if(child!=null)queue.add(child);
                }
            }
            AccessibilityNodeInfo now=getRootInActiveWindow();
            if(now==null||now.getWindowId()!=root.getWindowId()||rows.length()==0)throw new IllegalStateException();
            snapshot=new JSONObject().put("format","finch.screen.1").put("source","Android").put("controls",rows).toString();
            choices.addAll(candidates);
            Toast.makeText(this,"Open Finch Reader to review "+rows.length()+" controls",Toast.LENGTH_LONG).show();
        }catch(Exception e){Toast.makeText(this,"No stable supported controls",Toast.LENGTH_SHORT).show();}
    }
}
