package com.example.mockloc;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.location.Location;
import android.location.LocationManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Random;
import java.util.Set;

/**
 * 模拟定位 - 前台注入服务。
 * 由 APK 反编译源码重写为可编译版本，逻辑与原版一致。
 */
public class MockService extends Service {

    public static final String ACTION_START = "com.example.mockloc.START";
    public static final String ACTION_STOP = "com.example.mockloc.STOP";
    public static final String EXTRA_LAT = "lat";
    public static final String EXTRA_LNG = "lng";
    public static volatile String LAST_PROVIDERS = "";

    private static final String CHANNEL_ID = "mockloc";
    private static final long INTERVAL_MS = 1000L;
    private static final int NOTI_ID = 1001;
    private static final String[] BASELINE = {"gps", "network", "fused"};

    private LocationManager lm;
    private Handler handler;
    private PowerManager.WakeLock wakeLock;
    private final List<String> activeProviders = new ArrayList<>();
    private final Random rnd = new Random();
    private double lat;
    private double lng;
    private boolean active;
    private Runnable ticker;

    @Override
    public void onCreate() {
        super.onCreate();
        lm = (LocationManager) getSystemService(LOCATION_SERVICE);
        handler = new Handler(Looper.getMainLooper());
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(intent.getAction())) {
            shutdown();
            stopSelf();
            return START_NOT_STICKY;
        }
        lat = intent.getDoubleExtra(EXTRA_LAT, 0);
        lng = intent.getDoubleExtra(EXTRA_LNG, 0);
        startForeground(NOTI_ID, buildNotification());
        if (installProviders()) {
            acquireWakeLock();
            startTicker();
            return START_STICKY;
        }
        stopSelf();
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        shutdown();
        super.onDestroy();
    }

    private boolean installProviders() {
        Set<String> wanted = new LinkedHashSet<>();
        for (String s : BASELINE) wanted.add(s);
        try {
            for (String p : lm.getAllProviders()) {
                if (p != null && p.length() > 0) wanted.add(p);
            }
        } catch (Exception ignored) { }

        activeProviders.clear();
        String err = null;
        for (String p : wanted) {
            try {
                addProvider(p, "gps".equals(p));
                activeProviders.add(p);
            } catch (Exception e) {
                err = "缺少模拟位置权限：请到 开发者选项 →「选择模拟位置信息应用」→ 选「模拟定位」";
            }
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < activeProviders.size(); i++) {
            if (i > 0) sb.append(", ");
            sb.append(activeProviders.get(i));
        }
        LAST_PROVIDERS = sb.toString();
        if (!activeProviders.isEmpty()) return true;
        toast(err != null ? err : "初始化失败：没有可用的定位 provider");
        return false;
    }

    private void addProvider(String provider, boolean gps) {
        try {
            lm.addTestProvider(provider, false, gps, false, false,
                    true, true, true, 1, 1);
        } catch (Exception ignored) { }
        lm.setTestProviderEnabled(provider, true);
    }

    private Location buildLocation(String provider, float accuracy) {
        Location loc = new Location(provider);
        // 极小随机抖动，让轨迹看起来自然（约 ±1 米）
        loc.setLatitude(lat + (rnd.nextDouble() - 0.5) * 1.6e-5);
        loc.setLongitude(lng + (rnd.nextDouble() - 0.5) * 1.6e-5);
        loc.setAltitude(rnd.nextDouble() * 4.0 + 52.0);
        loc.setAccuracy(accuracy);
        loc.setVerticalAccuracyMeters(accuracy * 0.5f);
        loc.setBearing(rnd.nextFloat() * 360f);
        loc.setBearingAccuracyDegrees(10f);
        loc.setSpeed(rnd.nextFloat() * 1.2f + 0.3f);
        loc.setSpeedAccuracyMetersPerSecond(0.5f);
        loc.setTime(System.currentTimeMillis());
        loc.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
        if ("gps".equals(provider)) {
            Bundle extras = new Bundle();
            extras.putInt("satellites", rnd.nextInt(5) + 9);
            loc.setExtras(extras);
        }
        return loc;
    }

    private void pushOnce() {
        for (String provider : activeProviders) {
            try {
                float accuracy = "gps".equals(provider)
                        ? (rnd.nextFloat() * 3f + 3f)
                        : (rnd.nextFloat() * 10f + 20f);
                lm.setTestProviderLocation(provider, buildLocation(provider, accuracy));
            } catch (Exception ignored) { }
        }
    }

    private void startTicker() {
        stopTicker();
        active = true;
        ticker = new Runnable() {
            @Override public void run() {
                if (!active) return;
                pushOnce();
                handler.postDelayed(this, INTERVAL_MS);
            }
        };
        handler.post(ticker);
        // 前几次快速注入，尽快让地图/微信拿到位置
        for (int i = 1; i <= 4; i++) {
            handler.postDelayed(new Runnable() {
                @Override public void run() { if (active) pushOnce(); }
            }, i * 150L);
        }
    }

    private void stopTicker() {
        active = false;
        if (ticker != null) {
            handler.removeCallbacks(ticker);
            ticker = null;
        }
    }

    private void acquireWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) return;
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (pm == null) return;
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mockloc:inject");
        wakeLock.setReferenceCounted(false);
        wakeLock.acquire();
    }

    private void releaseWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        wakeLock = null;
    }

    private void shutdown() {
        stopTicker();
        releaseWakeLock();
        for (String provider : activeProviders) {
            try {
                lm.setTestProviderEnabled(provider, false);
                lm.removeTestProvider(provider);
            } catch (Exception ignored) { }
        }
        activeProviders.clear();
    }

    private Notification buildNotification() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (nm != null && nm.getNotificationChannel(CHANNEL_ID) == null) {
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "模拟定位",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (android.os.Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent pi = PendingIntent.getActivity(this, 0, open, flags);
        return new Notification.Builder(this, CHANNEL_ID)
                .setContentTitle("模拟定位运行中")
                .setContentText(Coordinates.fmt(lat) + ", " + Coordinates.fmt(lng))
                .setSmallIcon(android.R.drawable.ic_menu_mylocation)
                .setContentIntent(pi)
                .setOngoing(true)
                .build();
    }

    private void toast(String msg) {
        Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_LONG).show();
    }
}
