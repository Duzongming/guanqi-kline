package com.guanqi.kline;

import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.os.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;

/** 到点下载当天的竞价或日线：取完就停，最多 15 分钟。 */
public class Fetch extends Service {
    private boolean busy;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int f, int id) {
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(new NotificationChannel("auto", "自动下载行情", NotificationManager.IMPORTANCE_LOW));
        Notification n = new Notification.Builder(this, "auto").setSmallIcon(android.R.drawable.stat_sys_download).setContentTitle("短线道场").setContentText("正在下载当天的行情")
            .setContentIntent(PendingIntent.getActivity(this, 2, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE)).build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC); else startForeground(1, n);
        if (busy) return START_NOT_STICKY;
        busy = true;
        PowerManager.WakeLock w = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "guanqi:auto");
        w.acquire(15 * 60000L);
        new Thread(() -> {
            try {
                synchronized (Fetch.class) { if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext())); }
                Python.getInstance().getModule("app").callAttr("job", getApplicationInfo().sourceDir, getFilesDir().getAbsolutePath());
            } catch (Exception e) { android.util.Log.w("guanqi", "自动下载", e); }
            finally { if (w.isHeld()) w.release(); busy = false; stopForeground(true); stopSelf(); }
        }).start();
        return START_NOT_STICKY;
    }
}
