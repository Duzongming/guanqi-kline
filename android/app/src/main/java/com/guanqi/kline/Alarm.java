package com.guanqi.kline;

import android.app.*;
import android.content.*;
import android.os.Build;
import java.util.*;

/** 交易日 9:25 竞价、15:02 日线、15:36 核对盘后交易、18:40 龙虎榜的闹钟。节假日也会响，程序自己看出休市就结束。 */
public class Alarm extends BroadcastReceiver {
    private static final int[][] AT = {{9, 25, 17}, {15, 2, 30}, {15, 36, 30}, {18, 40, 0}};

    /** 定下一次；第一次装好数据以后才开始定。 */
    static void next(Context c) {
        if (!c.getSharedPreferences("auto", 0).getBoolean("on", false)) return;
        long now = System.currentTimeMillis(), best = Long.MAX_VALUE;
        for (int[] a : AT) {
            Calendar k = Calendar.getInstance(TimeZone.getTimeZone("Asia/Shanghai"));
            k.set(Calendar.HOUR_OF_DAY, a[0]); k.set(Calendar.MINUTE, a[1]); k.set(Calendar.SECOND, a[2]); k.set(Calendar.MILLISECOND, 0);
            while (k.getTimeInMillis() <= now + 1000 || k.get(Calendar.DAY_OF_WEEK) == Calendar.SATURDAY || k.get(Calendar.DAY_OF_WEEK) == Calendar.SUNDAY) k.add(Calendar.DATE, 1);
            best = Math.min(best, k.getTimeInMillis());
        }
        AlarmManager m = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent p = PendingIntent.getBroadcast(c, 1, new Intent(c, Alarm.class).setAction("go"), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (Build.VERSION.SDK_INT < 31 || m.canScheduleExactAlarms()) m.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, best, p);
        else m.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, best, p);
    }

    @Override public void onReceive(Context c, Intent i) {
        next(c);
        if (!"go".equals(i.getAction())) return;
        try { c.startForegroundService(new Intent(c, Fetch.class)); } catch (RuntimeException ignored) { }   // 系统不让在后台开，就等下次打开程序时补
    }
}
