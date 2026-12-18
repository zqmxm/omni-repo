package com.example.mockloc;
 class MainActivity$8 implements java.lang.Runnable {
    final synthetic com.example.mockloc.MainActivity this$0;

    MainActivity$8(com.example.mockloc.MainActivity p1)
    {
        this.this$0 = p1;
        return;
    }

    public void run()
    {
        if (com.example.mockloc.MainActivity.access$300(this.this$0)) {
            String v0_17 = ((android.location.LocationManager) this.this$0.getSystemService("location"));
            if (v0_17 != null) {
                String v1_5 = new java.util.ArrayList();
                v1_5.add("gps");
                v1_5.add("network");
                v1_5.add("fused");
                try {
                    String v2_9 = v0_17.getAllProviders().iterator();
                } catch (String v2) {
                    String v1_16 = v1_5.iterator();
                    while (v1_16.hasNext()) {
                        try {
                            String v2_11 = v0_17.getLastKnownLocation(((String) v1_16.next()));
                        } catch (String v2) {
                        }
                        if (v2_11 != null) {
                        }
                        if (v2_11 != null) {
                            String v0_15 = com.example.mockloc.Coordinates.distanceMeters(com.example.mockloc.MainActivity.access$1300(this.this$0), com.example.mockloc.MainActivity.access$1400(this.this$0), v2_11.getLatitude(), v2_11.getLongitude());
                            if (v0_15 >= 500.0) {
                                com.example.mockloc.MainActivity.access$1000(this.this$0).setTextColor(com.example.mockloc.MainActivity.access$1200());
                                com.example.mockloc.MainActivity.access$1000(this.this$0).setText(new StringBuilder().append("\u56de\u8bfb\u503c\u4e0e\u76ee\u6807\u76f8\u5dee ").append(Math.round(v0_15)).append(" \u7c73\uff0c\u6ce8\u5165\u53ef\u80fd\u88ab\u7cfb\u7edf\u62e6\u622a\u3002\n\u56de\u8bfb\uff1a").append(com.example.mockloc.Coordinates.fmt(v2_11.getLatitude())).append(", ").append(com.example.mockloc.Coordinates.fmt(v2_11.getLongitude())).toString());
                            } else {
                                com.example.mockloc.MainActivity.access$1000(this.this$0).setTextColor(android.graphics.Color.rgb(38, 140, 100));
                                com.example.mockloc.MainActivity.access$1000(this.this$0).setText(new StringBuilder().append("\u6ce8\u5165\u6210\u529f\u3000\u7cfb\u7edf\u56de\u8bfb ").append(com.example.mockloc.Coordinates.fmt(v2_11.getLatitude())).append(", ").append(com.example.mockloc.Coordinates.fmt(v2_11.getLongitude())).append("\n\u5df2\u63a5\u7ba1 provider\uff1a").append(com.example.mockloc.MockService.LAST_PROVIDERS).append("\n\u82e5\u5fae\u4fe1\u4ecd\u4e0d\u8ddf\u968f\uff0c\u8bf4\u660e\u5b83\u8bfb\u7684\u5b9a\u4f4d\u6e90\u6ca1\u88ab\u63a5\u7ba1\uff0c\u628a\u8fd9\u4e00\u884c\u53d1\u6211\u3002").toString());
                            }
                            return;
                        } else {
                            com.example.mockloc.MainActivity.access$1000(this.this$0).setTextColor(com.example.mockloc.MainActivity.access$1200());
                            com.example.mockloc.MainActivity.access$1000(this.this$0).setText("\u5df2\u4e0b\u6307\u4ee4\uff0c\u4f46\u7cfb\u7edf\u6682\u672a\u56de\u8bfb\u5230\u6ce8\u5165\u503c\u3002\n\u5730\u56fe\u4ecd\u4e0d\u52a8\u7684\u8bdd\uff0c\u57fa\u672c\u5c31\u662f\u6ca1\u9009\u4e0a\u300c\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u3002");
                            return;
                        }
                    }
                    v2_11 = 0;
                }
                while (v2_9.hasNext()) {
                    android.widget.TextView v3_5 = ((String) v2_9.next());
                    if ((v3_5 != null) && (!v1_5.contains(v3_5))) {
                        v1_5.add(v3_5);
                    }
                }
            } else {
                return;
            }
        } else {
            return;
        }
    }
}
