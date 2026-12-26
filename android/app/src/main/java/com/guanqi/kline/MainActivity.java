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
    private FrameLayout root; private LinearLayout load; private TextView text; private ProgressBar bar; private Button retry, skip; private boolean want;
    private WebView web; private View full; private WebChromeClient.CustomViewCallback fullCb; private ValueCallback<Uri[]> pick;
    private final Handler h = new Handler(Looper.getMainLooper());

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        root = new FrameLayout(this); setContentView(root);
        load = new LinearLayout(this); load.setOrientation(LinearLayout.VERTICAL); load.setGravity(Gravity.CENTER); load.setPadding(80, 0, 80, 0);
        TextView t = new TextView(this); t.setText("短线道场"); t.setTextSize(26); t.setTextColor(0xFF1A2233); t.setGravity(Gravity.CENTER);
        text = new TextView(this); text.setTextSize(15); text.setTextColor(0xFF5A6478); text.setGravity(Gravity.CENTER); text.setPadding(0, 40, 0, 30);
        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal); bar.setMax(1000);
        retry = new Button(this); retry.setText("重试"); retry.setVisibility(View.GONE); retry.setOnClickListener(v -> begin());
        skip = new Button(this); skip.setText("先进去，后台更新"); skip.setVisibility(View.GONE);
        skip.setOnClickListener(v -> { skip.setVisibility(View.GONE); want = true; });
        load.addView(t); load.addView(text); load.addView(bar, new LinearLayout.LayoutParams(-1, -2)); load.addView(retry, new LinearLayout.LayoutParams(-2, -2)); load.addView(skip, new LinearLayout.LayoutParams(-2, -2));
        root.addView(load, new FrameLayout.LayoutParams(-1, -1));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);   // 第一次取行情要几分钟，别熄屏断网
        begin();
    }

    private void begin() {
        retry.setVisibility(View.GONE); text.setText("正在启动"); 
        new Thread(() -> {
            synchronized (Fetch.class) { if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext())); }
            PyObject m = Python.getInstance().getModule("app");
            m.callAttr("start", getApplicationInfo().sourceDir, getFilesDir().getAbsolutePath());
            long t0 = 0; want = false;
            while (!isDestroyed()) {
                try {
                    if (want) { want = false; m.callAttr("skip"); }
                    JSONObject s = new JSONObject(m.callAttr("status").toString());
                    String e = s.optString("err");
                    if (!e.isEmpty()) { h.post(() -> { text.setText("启动没成功：" + e); retry.setVisibility(View.VISIBLE); }); return; }
                    if (s.optInt("ok") == 1) { h.post(this::open); return; }
                    double p = s.optDouble("p"); String t = s.optString("t");
                    boolean can = s.optInt("can") == 1; if (can && t0 == 0) t0 = System.currentTimeMillis();
                    boolean show = can && s.optInt("skip") == 0 && System.currentTimeMillis() - t0 > 6000;
                    h.post(() -> { skip.setVisibility(show ? View.VISIBLE : View.GONE); text.setText(p > 0 && p < 1 ? t + " " + Math.round(p * 100) + "%" + (can ? "" : "\n第一次要下载约 150 MB，请连 Wi-Fi，不要退出") : t); bar.setProgress((int) (p * 1000)); });
                    Thread.sleep(200);
                } catch (Exception x) { return; }
            }
        }).start();
    }

    private void open() {
        if (web != null || isDestroyed()) return;
        getSharedPreferences("auto", 0).edit().putBoolean("on", true).apply(); Alarm.next(this);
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

    @Override protected void onResume() {
        super.onResume();
        if (web != null) new Thread(() -> { try { Python.getInstance().getModule("app").callAttr("resume"); } catch (Exception ignored) { } }).start();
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
        /** 状态栏、导航栏跟着主题变色；深色主题用浅色图标。 */
        @JavascriptInterface public void bar(String color, boolean dark) {
            final int c; try { c = Color.parseColor(color); } catch (IllegalArgumentException e) { return; }
            runOnUiThread(() -> {
                Window w = getWindow(); View d = w.getDecorView(); w.setStatusBarColor(c); w.setNavigationBarColor(c); d.setBackgroundColor(c); if (web != null && web.getParent() instanceof View) ((View) web.getParent()).setBackgroundColor(c);
                int f = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR, v = d.getSystemUiVisibility(); d.setSystemUiVisibility(dark ? v & ~f : v | f);
            });
        }
        /** 现在的网络是不是经过 VPN。 */
        @JavascriptInterface public boolean vpn() {
            try {
                android.net.ConnectivityManager c = (android.net.ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
                android.net.NetworkCapabilities k = c.getNetworkCapabilities(c.getActiveNetwork());
                return k != null && k.hasTransport(android.net.NetworkCapabilities.TRANSPORT_VPN);
            } catch (Exception e) { return false; }
        }
        /** 系统会不会为了省电拦住到点下载：1 不会，0 可能会。 */
        @JavascriptInterface public int free() { return ((PowerManager) getSystemService(POWER_SERVICE)).isIgnoringBatteryOptimizations(getPackageName()) ? 1 : 0; }
        /** 打开本程序的系统设置页，由用户自己允许自启动和后台运行。 */
        @JavascriptInterface public void settings() { startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
        /** 系统记下的最近几次退出原因，查闪退用；只显示在检测页，不会发出去。 */
        @JavascriptInterface public String exits() {
            if (Build.VERSION.SDK_INT < 30) return "";
            StringBuilder s = new StringBuilder();
            for (android.app.ApplicationExitInfo i : ((android.app.ActivityManager) getSystemService(ACTIVITY_SERVICE)).getHistoricalProcessExitReasons(null, 0, 6)) {
                int r = i.getReason();
                s.append(new java.text.SimpleDateFormat("MM-dd HH:mm", java.util.Locale.CHINA).format(new java.util.Date(i.getTimestamp()))).append("  ")
                    .append(r == 3 ? "内存不够，被系统关掉" : r == 4 || r == 5 ? "程序崩溃" : r == 6 ? "长时间没反应" : r == 2 ? "被系统终止（信号 " + i.getStatus() + "）" : r == 10 || r == 11 ? "手动关闭" : "其他（" + r + "）")
                    .append("  占用 ").append(i.getRss() / 1024).append(" MB\n");
            }
            return s.toString();
        }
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
