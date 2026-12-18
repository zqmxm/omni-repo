package com.example.mockloc;
public class MockService extends android.app.Service {
    public static final String ACTION_START = "com.example.mockloc.START";
    public static final String ACTION_STOP = "com.example.mockloc.STOP";
    private static final String[] BASELINE = None;
    private static final String CHANNEL_ID = "mockloc";
    public static final String EXTRA_LAT = "lat";
    public static final String EXTRA_LNG = "lng";
    private static final long INTERVAL_MS = 1000;
    public static volatile String LAST_PROVIDERS = "";
    private static final int NOTI_ID = 1001;
    private boolean active;
    private final java.util.List activeProviders;
    private android.os.Handler handler;
    private double lat;
    private android.location.LocationManager lm;
    private double lng;
    private final java.util.Random rnd;
    private Runnable ticker;
    private android.os.PowerManager$WakeLock wakeLock;

    static MockService()
    {
        com.example.mockloc.MockService.BASELINE = new String[] {"gps", "network", "fused"});
        com.example.mockloc.MockService.LAST_PROVIDERS = "";
        return;
    }

    public MockService()
    {
        this.activeProviders = new java.util.ArrayList();
        this.rnd = new java.util.Random();
        this.active = 0;
        return;
    }

    static synthetic boolean access$000(com.example.mockloc.MockService p0)
    {
        return p0.active;
    }

    static synthetic void access$100(com.example.mockloc.MockService p0)
    {
        p0.pushOnce();
        return;
    }

    static synthetic android.os.Handler access$200(com.example.mockloc.MockService p0)
    {
        return p0.handler;
    }

    private void acquireWakeLock()
    {
        try {
            android.os.PowerManager$WakeLock v0_0 = this.wakeLock;
        } catch (android.os.PowerManager$WakeLock v0) {
            return;
        }
        if ((v0_0 == null) || (!v0_0.isHeld())) {
            android.os.PowerManager$WakeLock v0_6 = ((android.os.PowerManager) this.getSystemService("power"));
            if (v0_6 != null) {
                android.os.PowerManager$WakeLock v0_1 = v0_6.newWakeLock(1, "mockloc:inject");
                this.wakeLock = v0_1;
                v0_1.setReferenceCounted(0);
                this.wakeLock.acquire();
                return;
            } else {
                return;
            }
        } else {
            return;
        }
    }

    private void addProvider(String p12, boolean p13)
    {
        try {
            this.lm.addTestProvider(p12, 0, p13, 0, 0, 1, 1, 1, 1, 1);
        } catch (android.location.LocationManager v13) {
        }
        this.lm.setTestProviderEnabled(p12, 1);
        return;
    }

    private android.location.Location buildLocation(String p10, float p11)
    {
        android.location.Location v0_1 = new android.location.Location(p10);
        String v1_17 = ((this.rnd.nextDouble() - 0.5) * 1.6e-05);
        double v7_2 = ((this.rnd.nextDouble() - 0.5) * 1.6e-05);
        v0_1.setLatitude((this.lat + v1_17));
        v0_1.setLongitude((this.lng + v7_2));
        v0_1.setAltitude(((this.rnd.nextDouble() * 4.0) + 52.0));
        v0_1.setAccuracy(p11);
        v0_1.setVerticalAccuracyMeters((p11 * 1070386381));
        v0_1.setBearing((this.rnd.nextFloat() * 1135869952));
        v0_1.setBearingAccuracyDegrees(1084227584);
        v0_1.setSpeed(((this.rnd.nextFloat() * 1045220557) + 1041865114));
        v0_1.setSpeedAccuracyMetersPerSecond(1051931443);
        v0_1.setTime(System.currentTimeMillis());
        v0_1.setElapsedRealtimeNanos(android.os.SystemClock.elapsedRealtimeNanos());
        if ("gps".equals(p10)) {
            android.os.Bundle v10_3 = new android.os.Bundle();
            v10_3.putInt("satellites", (this.rnd.nextInt(5) + 9));
            v0_1.setExtras(v10_3);
        }
        return v0_1;
    }

    private android.app.Notification buildNotification()
    {
        android.app.Notification v0_5 = ((android.app.NotificationManager) this.getSystemService("notification"));
        if ((v0_5 != null) && (v0_5.getNotificationChannel("mockloc") == null)) {
            android.app.NotificationChannel v3_1 = new android.app.NotificationChannel("mockloc", "\u6a21\u62df\u5b9a\u4f4d", 3);
            v3_1.setShowBadge(0);
            v0_5.createNotificationChannel(v3_1);
        }
        android.app.Notification v0_2 = new android.content.Intent(this, com.example.mockloc.MainActivity);
        android.app.Notification v0_3 = android.app.PendingIntent.getActivity(this, 0, v0_2, 201326592);
        return new android.app.Notification$Builder(this, "mockloc").setContentTitle("\u6a21\u62df\u5b9a\u4f4d\u8fd0\u884c\u4e2d").setContentText(new StringBuilder().append(this.lat).append(", ").append(this.lng).toString()).setSmallIcon(17301575).setContentIntent(v0_3).setOngoing(1).build();
    }

    private boolean installProviders()
    {
        int v0_1 = new java.util.LinkedHashSet();
        String v1_1 = com.example.mockloc.MockService.BASELINE;
        int v2_3 = v1_1.length;
        String v4_3 = 0;
        while (v4_3 < v2_3) {
            v0_1.add(v1_1[v4_3]);
            v4_3++;
        }
        try {
            String v1_0 = this.lm.getAllProviders().iterator();
        } catch (String v1) {
            this.activeProviders.clear();
            int v0_2 = v0_1.iterator();
            String v1_3 = 0;
            while (v0_2.hasNext()) {
                int v2_7 = ((String) v0_2.next());
                try {
                    this.addProvider(v2_7, "gps".equals(v2_7));
                    this.activeProviders.add(v2_7);
                } catch (String v1) {
                    v1_3 = "\u7f3a\u5c11\u6a21\u62df\u4f4d\u7f6e\u6743\u9650\uff1a\u8bf7\u5230 \u5f00\u53d1\u8005\u9009\u9879 \u2192\u300c\u9009\u62e9\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u2192 \u9009\u300c\u6a21\u62df\u5b9a\u4f4d\u300d";
                } catch (int v2) {
                }
            }
            int v0_4 = new StringBuilder();
            int v2_5 = 0;
            while (v2_5 < this.activeProviders.size()) {
                if (v2_5 > 0) {
                    v0_4.append(", ");
                }
                v0_4.append(((String) this.activeProviders.get(v2_5)));
                v2_5++;
            }
            com.example.mockloc.MockService.LAST_PROVIDERS = v0_4.toString();
            if (!this.activeProviders.isEmpty()) {
                return 1;
            } else {
                if (v1_3 == null) {
                    v1_3 = "\u521d\u59cb\u5316\u5931\u8d25\uff1a\u6ca1\u6709\u53ef\u7528\u7684\u5b9a\u4f4d provider";
                }
                this.toast(v1_3);
                return 0;
            }
        }
        while (v1_0.hasNext()) {
            int v2_2 = ((String) v1_0.next());
            if ((v2_2 != 0) && (v2_2.length() > 0)) {
                v0_1.add(v2_2);
            }
        }
    }

    private void pushOnce()
    {
        int v0 = 0;
        while (v0 < this.activeProviders.size()) {
            Exception v1_4 = ((String) this.activeProviders.get(v0));
            try {
                android.location.Location v2_5;
                if (!"gps".equals(v1_4)) {
                    v2_5 = ((this.rnd.nextFloat() * 1091567616) + 1099956224);
                    this.lm.setTestProviderLocation(v1_4, this.buildLocation(v1_4, v2_5));
                } else {
                    v2_5 = ((this.rnd.nextFloat() * 1084227584) + 1086324736);
                }
                v0++;
            } catch (Exception v1) {
            }
        }
        return;
    }

    private void releaseWakeLock()
    {
        try {
            android.os.PowerManager$WakeLock v0_0 = this.wakeLock;
        } catch (android.os.PowerManager$WakeLock v0) {
            this.wakeLock = 0;
            return;
        }
        if ((v0_0 == null) || (!v0_0.isHeld())) {
            this.wakeLock = 0;
            return;
        } else {
            this.wakeLock.release();
            this.wakeLock = 0;
            return;
        }
    }

    private void shutdown()
    {
        this.stopTicker();
        this.releaseWakeLock();
        int v1 = 0;
        while (v1 < this.activeProviders.size()) {
            Exception v2_2 = ((String) this.activeProviders.get(v1));
            try {
                this.lm.setTestProviderEnabled(v2_2, 0);
                this.lm.removeTestProvider(v2_2);
            } catch (Exception v2) {
            }
            v1++;
        }
        this.activeProviders.clear();
        return;
    }

    private void startTicker()
    {
        this.stopTicker();
        int v0 = 1;
        this.active = 1;
        android.os.Handler v1_2 = new com.example.mockloc.MockService$1(this);
        this.ticker = v1_2;
        this.handler.post(v1_2);
        while (v0 <= 4) {
            this.handler.postDelayed(new com.example.mockloc.MockService$2(this), (((long) v0) * 150));
            v0++;
        }
        return;
    }

    private void stopTicker()
    {
        this.active = 0;
        int v0_1 = this.ticker;
        if (v0_1 != 0) {
            this.handler.removeCallbacks(v0_1);
            this.ticker = 0;
        }
        return;
    }

    private void toast(String p3)
    {
        android.widget.Toast.makeText(this.getApplicationContext(), p3, 1).show();
        return;
    }

    public android.os.IBinder onBind(android.content.Intent p1)
    {
        return 0;
    }

    public void onCreate()
    {
        super.onCreate();
        this.lm = ((android.location.LocationManager) this.getSystemService("location"));
        this.handler = new android.os.Handler(android.os.Looper.getMainLooper());
        return;
    }

    public void onDestroy()
    {
        this.shutdown();
        super.onDestroy();
        return;
    }

    public int onStartCommand(android.content.Intent p5, int p6, int p7)
    {
        if (p5 != 0) {
            if (!"com.example.mockloc.STOP".equals(p5.getAction())) {
                this.lat = p5.getDoubleExtra("lat", 0);
                this.lng = p5.getDoubleExtra("lng", 0);
                this.startForeground(1001, this.buildNotification());
                if (this.installProviders()) {
                    this.acquireWakeLock();
                    this.startTicker();
                    return 1;
                } else {
                    this.stopSelf();
                    return 2;
                }
            } else {
                this.shutdown();
                this.stopSelf();
                return 2;
            }
        } else {
            this.stopSelf();
            return 2;
        }
    }
}
