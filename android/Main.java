package education.pitchlab.f5;
import android.app.*;
import android.os.Bundle;
import android.webkit.*;
import android.content.Intent;
import android.net.Uri;
import android.print.PrintManager;
import android.widget.Toast;
import java.io.*;
public class Main extends Activity {
 WebView view;
 String pending;
 static final String URL="https://pitchlab.invalid/index.html";
 void note(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
 public void onCreate(Bundle b){
  super.onCreate(b);view=new WebView(this);android.widget.FrameLayout frame=new android.widget.FrameLayout(this);
  frame.setBackgroundColor(0xfff5f6fa);frame.addView(view);setContentView(frame);
  getWindow().setStatusBarColor(0xfff5f6fa);getWindow().setNavigationBarColor(0xfff5f6fa);
  getWindow().getDecorView().setSystemUiVisibility(0x2000|0x10);
  if(android.os.Build.VERSION.SDK_INT>=30) Insets.apply(this,frame);
  WebSettings w=view.getSettings();w.setJavaScriptEnabled(true);w.setDomStorageEnabled(true);
  w.setAllowFileAccess(false);w.setAllowContentAccess(false);w.setBlockNetworkLoads(true);
  view.setWebViewClient(new WebViewClient(){
   public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
    try{if(URL.equals(r.getUrl().toString()))return new WebResourceResponse("text/html","UTF-8",getAssets().open("index.html"));}catch(IOException ignored){}
    return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
   }
   public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){
    Uri u=r.getUrl();if(URL.equals(u.toString()))return false;
    if(r.isForMainFrame()&&"https".equals(u.getScheme()))try{startActivity(new Intent(Intent.ACTION_VIEW,u));}catch(Exception e){note("Не вдалося відкрити посилання");}
    return true;
   }
  });
  view.setWebChromeClient(new WebChromeClient(){
   public boolean onJsAlert(WebView v,String url,String message,JsResult r){
    new AlertDialog.Builder(Main.this).setMessage(message).setCancelable(false).setPositiveButton("OK",(d,x)->r.confirm()).show();return true;
   }
   public boolean onJsConfirm(WebView v,String url,String message,JsResult r){
    new AlertDialog.Builder(Main.this).setMessage(message).setPositiveButton("Так",(d,x)->r.confirm()).setNegativeButton("Скасувати",(d,x)->r.cancel()).setOnCancelListener(d->r.cancel()).show();return true;
   }
  });
  view.addJavascriptInterface(new Bridge(),"PitchNative");try(InputStream in=getAssets().open("index.html");ByteArrayOutputStream buf=new ByteArrayOutputStream()){
   byte[] part=new byte[8192];int n;while((n=in.read(part))!=-1)buf.write(part,0,n);
   view.loadDataWithBaseURL(URL,buf.toString("UTF-8"),"text/html","UTF-8",URL);
  }catch(IOException e){note("Не вдалося відкрити курс");finish();}
 }
 static class Insets {
  static void apply(Activity a,android.view.View root){
   a.getWindow().setDecorFitsSystemWindows(false);
   android.view.WindowInsetsController controller=a.getWindow().getInsetsController();
   if(controller!=null)controller.setSystemBarsAppearance(24,24);
   root.setOnApplyWindowInsetsListener((v,w)->{
    android.graphics.Insets in=w.getInsets(android.view.WindowInsets.Type.systemBars()|android.view.WindowInsets.Type.displayCutout()|android.view.WindowInsets.Type.ime());
    v.setPadding(in.left,in.top,in.right,in.bottom);return android.view.WindowInsets.CONSUMED;
   });root.requestApplyInsets();
  }
 }
 public class Bridge {
  @JavascriptInterface public void openBackup(){runOnUiThread(()->{
   try{startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"),2);}
   catch(Exception e){note("Не вдалося відкрити резервну копію");}
  });}
  @JavascriptInterface public void save(String name,String data){runOnUiThread(()->{
   if(pending!=null)return;
   pending=data;
   try{startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain").putExtra(Intent.EXTRA_TITLE,name.replaceAll("[^a-zA-Z0-9_-]","_")+".txt"),1);}
   catch(Exception e){pending=null;note("Не вдалося відкрити вибір файлу");}
  });}
  @JavascriptInterface public void printPage(){runOnUiThread(()->((PrintManager)getSystemService(PRINT_SERVICE)).print("PitchLab",view.createPrintDocumentAdapter("PitchLab"),null));}
 }
 protected void onActivityResult(int code,int result,Intent intent){
  super.onActivityResult(code,result,intent);
  if(code==2){
   if(result!=RESULT_OK||intent==null||intent.getData()==null)return;
   try(InputStream in=getContentResolver().openInputStream(intent.getData());ByteArrayOutputStream buf=new ByteArrayOutputStream()){
    if(in==null)throw new IOException("no stream");
    byte[] part=new byte[8192];int n,total=0;
    while((n=in.read(part))!=-1){total+=n;if(total>4*1024*1024)throw new IOException("size");buf.write(part,0,n);}
    String text=buf.toString("UTF-8");
    view.evaluateJavascript("restoreBackupText("+org.json.JSONObject.quote(text)+")",null);
   }catch(Exception e){note("Не вдалося прочитати резервну копію");}
   return;
  }
  if(code!=1)return;
  String text=pending;pending=null;if(result!=RESULT_OK)return;
  try(OutputStream out=getContentResolver().openOutputStream(intent.getData(),"wt")){out.write(text.getBytes("UTF-8"));}
  catch(Exception e){note("Не вдалося зберегти. Повторіть експорт.");return;}note("Звіт збережено");
 }
 public void onBackPressed(){view.evaluateJavascript("document.querySelector('main .hero') ? true : (home(),false)",v->{if("true".equals(v))finish();});}
}
