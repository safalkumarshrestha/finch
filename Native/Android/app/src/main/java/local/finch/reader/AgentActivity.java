package local.finch.reader;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.*;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.util.Map;
import java.util.Set;

public final class AgentActivity extends Activity {
    private WebView web;
    private static final String HOST="appassets.androidplatform.net";
    private static final Set<String> HOSTS=Set.of("www.google.com","maps.apple.com");
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        web=new WebView(this);
        web.setOnApplyWindowInsetsListener((v,i)->{
            android.graphics.Insets edges=i.getInsets(android.view.WindowInsets.Type.systemBars());
            v.setPadding(edges.left,edges.top,edges.right,edges.bottom);
            return i;
        });
        setContentView(web);
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setUserAgentString(s.getUserAgentString()+" FinchEmbedded");
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest req){
                Uri u=req.getUrl();
                String path=u.getPath();
                if("https".equals(u.getScheme())&&HOST.equals(u.getHost())&&path!=null&&path.matches("/[a-z]+[.](html|js|svg|webmanifest)")){
                    String mime=path.endsWith(".js")?"text/javascript":path.endsWith(".html")?"text/html":
                        path.endsWith(".svg")?"image/svg+xml":"application/manifest+json";
                    try{
                        return new WebResourceResponse(mime,"UTF-8",200,"OK",Map.of("Cache-Control","no-store"),getAssets().open(path.substring(1)));
                    }catch(Exception ignored){}
                }
                return new WebResourceResponse("text/plain","UTF-8",404,"Missing",Map.of(),new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest request){
                Uri u=request.getUrl();
                if(!request.hasGesture()||!request.isForMainFrame())return true;
                String scheme=u.getScheme();
                if("intent".equals(scheme)){
                    String q=u.getSchemeSpecificPart();
                    if(!q.startsWith("0,0?q="))return true;
                    u=Uri.parse("geo:0,0?q="+Uri.encode(q.substring("0,0?q=".length())));
                }else if(!"mailto".equals(scheme)&&!("https".equals(scheme)&&u.getHost()!=null&&HOSTS.contains(u.getHost())))return true;
                try{startActivity(new Intent(Intent.ACTION_VIEW,u).addCategory(Intent.CATEGORY_BROWSABLE));}
                catch(Exception e){Toast.makeText(AgentActivity.this,"No compatible app",Toast.LENGTH_SHORT).show();}
                return true;
            }
        });
        web.loadUrl("https://"+HOST+"/index.html");
    }
    @Override protected void onDestroy(){
        if(web!=null)web.destroy();
        super.onDestroy();
    }
}
