package com.guanqi.kline;

import android.app.Activity;
import android.content.*;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final String URL = "http://127.0.0.1:8720/";
    private FrameLayout root; private LinearLayout load; private TextView text; private ProgressBar bar; private Button retry;
    private WebView web; private View full; private WebChromeClient.CustomViewCallback fullCb; private ValueCallback<Uri[]> pick;
    private final Handler h = new Handler(Looper.getMainLooper());

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        root = new FrameLayout(this); setContentView(root);
        load = new LinearLayout(this); load.setOrientation(LinearLayout.VERTICAL); load.setGravity(Gravity.CENTER); load.setPadding(80, 0, 80, 0);
        TextView t = new TextView(this); t.setText("观棋K线"); t.setTextSize(26); t.setTextColor(0xFF1A2233); t.setGravity(Gravity.CENTER);
        text = new TextView(this); text.setTextSize(15); text.setTextColor(0xFF5A6478); text.setGravity(Gravity.CENTER); text.setPadding(0, 40, 0, 30);
        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal); bar.setMax(1000);
        retry = new Button(this); retry.setText("重试"); retry.setVisibility(View.GONE); retry.setOnClickListener(v -> begin());
        load.addView(t); load.addView(text); load.addView(bar, new LinearLayout.LayoutParams(-1, -2)); load.addView(retry, new LinearLayout.LayoutParams(-2, -2));
        root.addView(load, new FrameLayout.LayoutParams(-1, -1));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);   // 第一次取行情要几分钟，别熄屏断网
        begin();
    }

    private void begin() {
        retry.setVisibility(View.GONE); text.setText("正在启动"); 
        new Thread(() -> {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
            PyObject m = Python.getInstance().getModule("app");
            m.callAttr("start", getApplicationInfo().sourceDir, getFilesDir().getAbsolutePath());
            while (!isDestroyed()) {
                try {
                    JSONObject s = new JSONObject(m.callAttr("status").toString());
                    String e = s.optString("err");
                    if (!e.isEmpty()) { h.post(() -> { text.setText("启动没成功：" + e); retry.setVisibility(View.VISIBLE); }); return; }
                    if (s.optInt("ok") == 1) { h.post(this::open); return; }
                    double p = s.optDouble("p"); String t = s.optString("t");
                    h.post(() -> { text.setText(p > 0 && p < 1 ? t + " " + Math.round(p * 100) + "%\n第一次要下载约 150 MB，请连 Wi-Fi，不要退出" : t); bar.setProgress((int) (p * 1000)); });
                    Thread.sleep(200);
                } catch (Exception x) { return; }
            }
        }).start();
    }

    private void open() {
        if (web != null || isDestroyed()) return;
        if (new File(getExternalFilesDir(null), "debug").exists()) WebView.setWebContentsDebuggingEnabled(true);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setTextZoom(100); s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false); s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.addJavascriptInterface(new Bridge(), "GQApp");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (r.getUrl().toString().startsWith(URL)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (ActivityNotFoundException ignored) { }
                return true;
            }
            @Override public void onPageFinished(WebView v, String u) { load.setVisibility(View.GONE); getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { root.removeView(web); web.destroy(); web = null; open(); return true; }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (pick != null) pick.onReceiveValue(null);
                pick = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try { startActivityForResult(i, 1); } catch (ActivityNotFoundException e) { pick = null; return false; }
                return true;
            }
            @Override public void onShowCustomView(View v, CustomViewCallback cb) { full = v; fullCb = cb; root.addView(v, new FrameLayout.LayoutParams(-1, -1)); bars(false); }
            @Override public void onHideCustomView() { if (full != null) root.removeView(full); full = null; bars(true); }
        });
        root.addView(web, 0, new FrameLayout.LayoutParams(-1, -1));
        web.loadUrl(URL);
    }

    private void bars(boolean on) {
        getWindow().getDecorView().setSystemUiVisibility(on ? View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR : View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override protected void onActivityResult(int q, int r, Intent d) {
        if (q != 1 || pick == null) return;
        Uri[] u = null;
        if (r == RESULT_OK && d != null) {
            ClipData c = d.getClipData();
            if (c != null) { u = new Uri[c.getItemCount()]; for (int k = 0; k < u.length; k++) u[k] = c.getItemAt(k).getUri(); }
            else if (d.getData() != null) u = new Uri[]{d.getData()};
        }
        pick.onReceiveValue(u); pick = null;
    }

    @Override public void onBackPressed() {
        if (full != null) { fullCb.onCustomViewHidden(); return; }
        if (web == null) { moveTaskToBack(true); return; }
        web.evaluateJavascript("!!(window.GQ&&GQ.back&&GQ.back())", v -> { if (!"true".equals(v)) moveTaskToBack(true); });
    }

    @Override protected void onDestroy() { if (web != null) { root.removeView(web); web.destroy(); web = null; } super.onDestroy(); }

    class Bridge {
        /** 导出的文件存到手机「下载」目录，返回给页面显示的提示。 */
        @JavascriptInterface public String save(String name, String b64) {
            try {
                byte[] b = Base64.decode(b64, Base64.DEFAULT);
                name = name.replaceAll("[\\\\/:*?\"<>|]", "_");
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues v = new ContentValues(); v.put(MediaStore.MediaColumns.DISPLAY_NAME, name); v.put(MediaStore.MediaColumns.MIME_TYPE, "application/octet-stream");
                    Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                    try (OutputStream o = getContentResolver().openOutputStream(u)) { o.write(b); }
                    return "已存到「下载」：" + name;
                }
                File f = new File(getExternalFilesDir(null), name);
                try (OutputStream o = new FileOutputStream(f)) { o.write(b); }
                return "已存到 " + f.getPath();
            } catch (Exception e) { return "没存成功：" + e.getMessage(); }
        }
    }
}
