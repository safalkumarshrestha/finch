package local.finch.reader;
import android.app.Activity;
import android.os.Bundle;
import android.provider.Settings;
import android.content.Intent;
import android.widget.*;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

public class MainActivity extends Activity {
    TextView preview;
    LinearLayout targets;
    String pending;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView scroll=new ScrollView(this);
        LinearLayout box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(40,110,40,80);
        scroll.addView(box);setContentView(scroll);
        Button agent=new Button(this);agent.setText("Open Finch agent");
        agent.setOnClickListener(v->startActivity(new Intent(this,AgentActivity.class)));box.addView(agent);
        TextView text=new TextView(this);
        text.setText(getString(R.string.disclosure)+"\nEnable Finch Reader and assign its accessibility shortcut. In a non-sensitive app press the shortcut, then reopen Finch Reader to review.");
        box.addView(text);
        Button settings=new Button(this);settings.setText("Accessibility settings");
        settings.setOnClickListener(v->startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));box.addView(settings);
        Button save=new Button(this);save.setText("Export reviewed JSON");
        save.setOnClickListener(v->{
            if(preview.getText().length()==0)return;
            pending=preview.getText().toString();
            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/json")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"Finch-screen.json"),1);
        });box.addView(save);
        Button clear=new Button(this);clear.setText("Discard and cancel pending change");
        clear.setOnClickListener(v->{Reader.snapshot="";Reader.armed=null;Reader.choices.clear();targets.removeAllViews();pending=null;preview.setText("");});box.addView(clear);
        targets=new LinearLayout(this);targets.setOrientation(LinearLayout.VERTICAL);box.addView(targets);
        preview=new TextView(this);box.addView(preview);
    }
    @Override protected void onResume(){super.onResume();preview.setText(Reader.snapshot);
        targets.removeAllViews();
        for(OneChange req:Reader.choices){
            Button row=new Button(this);row.setText(req.title());
            row.setOnClickListener(v->new android.app.AlertDialog.Builder(this)
                .setTitle("Review one setting change")
                .setMessage(req.title()+"\nReturn to the same window and press the accessibility shortcut once within 30 seconds. Do not use for permissions, payments or sensitive settings.")
                .setNegativeButton("Cancel",null)
                .setPositiveButton("Prepare once",(d,i)->{
                    req.arm();Reader.armed=req;
                    Toast.makeText(this,"Ready for one shortcut press",Toast.LENGTH_LONG).show();
                }).show());
            targets.addView(row);
        }
    }
    @Override protected void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);
        if(code==1&&result==RESULT_OK&&pending!=null&&data!=null){
            try(OutputStream out=getContentResolver().openOutputStream(data.getData())){
                out.write(pending.getBytes(StandardCharsets.UTF_8));
            }catch(Exception e){Toast.makeText(this,"Export failed",Toast.LENGTH_SHORT).show();}
        }
        pending=null;
    }
}
