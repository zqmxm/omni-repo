package com.example.mockloc;
public class MainActivity extends android.app.Activity {
    private static final int COLOR_BG = 0;
    private static final int COLOR_BLUE = 0;
    private static final int COLOR_CARD = 255;
    private static final int COLOR_LINE = 0;
    private static final int COLOR_RED = 0;
    private static final int COLOR_SUB = 0;
    private static final int COLOR_TEXT = 0;
    private static final String K_CUSTOM = "custom";
    private static final String K_LAT = "gcj_lat";
    private static final String K_LNG = "gcj_lng";
    private static final String PREF = "mockloc";
    private static final double TARGET_GCJ_LAT = 28.011661;
    private static final double TARGET_GCJ_LNG = 120.685782;
    private android.widget.Button btnRun;
    private double gcjLat;
    private double gcjLng;
    private boolean running;
    private android.widget.TextView tvCheck;
    private android.widget.TextView tvStatus;
    private android.widget.TextView tvTag;
    private android.widget.TextView tvTarget;
    private android.widget.TextView tvWgs;
    private double wgsLat;
    private double wgsLng;

    static MainActivity()
    {
        com.example.mockloc.MainActivity.COLOR_BG = android.graphics.Color.rgb(240, 243, 248);
        com.example.mockloc.MainActivity.COLOR_TEXT = android.graphics.Color.rgb(28, 32, 38);
        com.example.mockloc.MainActivity.COLOR_SUB = android.graphics.Color.rgb(128, 136, 148);
        com.example.mockloc.MainActivity.COLOR_LINE = android.graphics.Color.rgb(233, 236, 242);
        com.example.mockloc.MainActivity.COLOR_BLUE = android.graphics.Color.rgb(47, 111, 237);
        com.example.mockloc.MainActivity.COLOR_RED = android.graphics.Color.rgb(229, 72, 77);
        return;
    }

    public MainActivity()
    {
        this.running = 0;
        return;
    }

    static synthetic void access$000(com.example.mockloc.MainActivity p0)
    {
        p0.updateCheck();
        return;
    }

    static synthetic boolean access$100(com.example.mockloc.MainActivity p0)
    {
        return p0.isMockAppSelected();
    }

    static synthetic android.widget.TextView access$1000(com.example.mockloc.MainActivity p0)
    {
        return p0.tvStatus;
    }

    static synthetic String access$1100(com.example.mockloc.MainActivity p0)
    {
        return p0.readClipboard();
    }

    static synthetic int access$1200()
    {
        return com.example.mockloc.MainActivity.COLOR_RED;
    }

    static synthetic double access$1300(com.example.mockloc.MainActivity p2)
    {
        return p2.wgsLat;
    }

    static synthetic double access$1400(com.example.mockloc.MainActivity p2)
    {
        return p2.wgsLng;
    }

    static synthetic void access$200(com.example.mockloc.MainActivity p0)
    {
        p0.start();
        return;
    }

    static synthetic boolean access$300(com.example.mockloc.MainActivity p0)
    {
        return p0.running;
    }

    static synthetic void access$400(com.example.mockloc.MainActivity p0)
    {
        p0.stop();
        return;
    }

    static synthetic void access$500(com.example.mockloc.MainActivity p0)
    {
        p0.showEditDialog();
        return;
    }

    static synthetic void access$600(com.example.mockloc.MainActivity p0)
    {
        p0.resetToPreset();
        return;
    }

    static synthetic void access$700(com.example.mockloc.MainActivity p0)
    {
        p0.loadPoint();
        return;
    }

    static synthetic void access$800(com.example.mockloc.MainActivity p0)
    {
        p0.refreshPointViews();
        return;
    }

    static synthetic void access$900(com.example.mockloc.MainActivity p0)
    {
        p0.inject();
        return;
    }

    private boolean batteryExempted()
    {
        int v0_1;
        int v0_3 = ((android.os.PowerManager) this.getSystemService("power"));
        if ((v0_3 == 0) || (!v0_3.isIgnoringBatteryOptimizations(this.getPackageName()))) {
            v0_1 = 0;
        } else {
            v0_1 = 1;
        }
        return v0_1;
    }

    private android.view.View buildUi()
    {
        android.widget.ScrollView v1_1 = new android.widget.ScrollView(this);
        v1_1.setBackgroundColor(com.example.mockloc.MainActivity.COLOR_BG);
        v1_1.setFillViewport(1);
        com.example.mockloc.MainActivity$3 v3_3 = new android.widget.LinearLayout(this);
        v3_3.setOrientation(1);
        v3_3.setPadding(this.dp(18), this.dp(24), this.dp(18), this.dp(24));
        v1_1.addView(v3_3, new android.view.ViewGroup$LayoutParams(-1, -2));
        android.widget.Button v5_15 = new android.widget.TextView(this);
        v5_15.setText("\u6a21\u62df\u5b9a\u4f4d");
        v5_15.setTextSize(2, 1103101952);
        android.widget.Button v8_16 = com.example.mockloc.MainActivity.COLOR_TEXT;
        v5_15.setTextColor(v8_16);
        v5_15.setTypeface(0, 1);
        v3_3.addView(v5_15);
        android.widget.Button v5_33 = new android.widget.TextView(this);
        v5_33.setText("\u70b9\u4e00\u4e0b\u300c\u542f\u52a8\u300d\uff0c\u624b\u673a\u5b9a\u4f4d\u5c31\u56fa\u5b9a\u5728\u4e0b\u65b9\u7684\u70b9");
        v5_33.setTextSize(2, 1095761920);
        int v12 = com.example.mockloc.MainActivity.COLOR_SUB;
        v5_33.setTextColor(v12);
        int v13_3 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v13_3.topMargin = this.dp(4);
        v3_3.addView(v5_33, v13_3);
        android.widget.Button v5_35 = new android.widget.LinearLayout(this);
        v5_35.setOrientation(1);
        int v13_5 = new android.graphics.drawable.GradientDrawable();
        v13_5.setColor(-1);
        v13_5.setCornerRadius(((float) this.dp(14)));
        v5_35.setBackground(v13_5);
        v5_35.setPadding(this.dp(16), this.dp(16), this.dp(16), this.dp(16));
        com.example.mockloc.MainActivity$6 v2_58 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v2_58.topMargin = this.dp(18);
        v3_3.addView(v5_35, v2_58);
        com.example.mockloc.MainActivity$6 v2_60 = new android.widget.LinearLayout(this);
        v2_60.setOrientation(0);
        v5_35.addView(v2_60);
        android.widget.Button v10_25 = new android.widget.TextView(this);
        v10_25.setText("\u76ee\u6807\u4f4d\u7f6e");
        v10_25.setTextSize(2, 1095761920);
        v10_25.setTextColor(v12);
        v2_60.addView(v10_25, new android.widget.LinearLayout$LayoutParams(0, -2, 1065353216));
        android.widget.Button v10_27 = new android.widget.TextView(this);
        this.tvTag = v10_27;
        v10_27.setText("\u9884\u8bbe");
        this.tvTag.setTextSize(2, 1093664768);
        int v13_0 = com.example.mockloc.MainActivity.COLOR_BLUE;
        this.tvTag.setTextColor(v13_0);
        android.widget.Button v10_3 = new android.graphics.drawable.GradientDrawable();
        v10_3.setColor(android.graphics.Color.rgb(232, 240, 255));
        v10_3.setCornerRadius(((float) this.dp(6)));
        this.tvTag.setBackground(v10_3);
        this.tvTag.setPadding(this.dp(7), this.dp(2), this.dp(7), this.dp(2));
        v2_60.addView(this.tvTag);
        com.example.mockloc.MainActivity$6 v2_1 = new android.widget.TextView(this);
        this.tvTarget = v2_1;
        v2_1.setTextSize(2, 1101529088);
        this.tvTarget.setTextColor(v8_16);
        this.tvTarget.setTypeface(0, 1);
        this.tvTarget.setTextIsSelectable(1);
        com.example.mockloc.MainActivity$6 v2_6 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v2_6.topMargin = this.dp(6);
        v5_35.addView(this.tvTarget, v2_6);
        com.example.mockloc.MainActivity$6 v2_8 = new android.widget.TextView(this);
        v2_8.setText("GCJ-02 \u00b7 \u9ad8\u5fb7 / \u817e\u8baf / \u5fae\u4fe1\u5730\u56fe\u4e0a\u663e\u793a\u7684\u5750\u6807");
        v2_8.setTextSize(2, 1094189056);
        v2_8.setTextColor(v12);
        android.widget.Button v8_3 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v8_3.topMargin = this.dp(3);
        v5_35.addView(v2_8, v8_3);
        com.example.mockloc.MainActivity$6 v2_10 = new android.view.View(this);
        v2_10.setBackgroundColor(com.example.mockloc.MainActivity.COLOR_LINE);
        android.widget.Button v8_7 = new android.widget.LinearLayout$LayoutParams(-1, this.dp(1));
        v8_7.topMargin = this.dp(14);
        v8_7.bottomMargin = this.dp(12);
        v5_35.addView(v2_10, v8_7);
        com.example.mockloc.MainActivity$6 v2_12 = new android.widget.TextView(this);
        v2_12.setText("\u5b9e\u9645\u6ce8\u5165\u7cfb\u7edf\uff08WGS-84\uff09");
        v2_12.setTextSize(2, 1094713344);
        v2_12.setTextColor(v12);
        v5_35.addView(v2_12);
        com.example.mockloc.MainActivity$6 v2_14 = new android.widget.TextView(this);
        this.tvWgs = v2_14;
        v2_14.setTextSize(2, 1096810496);
        this.tvWgs.setTextColor(android.graphics.Color.rgb(70, 78, 90));
        this.tvWgs.setTextIsSelectable(1);
        com.example.mockloc.MainActivity$6 v2_18 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v2_18.topMargin = this.dp(4);
        v5_35.addView(this.tvWgs, v2_18);
        com.example.mockloc.MainActivity$6 v2_20 = new android.widget.TextView(this);
        v2_20.setText("\u7cfb\u7edf\u6309 WGS-84 \u63a5\u6536\uff0c\u9ad8\u5fb7\u7b49\u5730\u56fe\u4f1a\u81ea\u884c\u504f\u79fb\u56de GCJ-02\uff0c\u843d\u70b9\u5373\u4e0a\u65b9\u76ee\u6807\u70b9");
        v2_20.setTextSize(2, 1093664768);
        v2_20.setTextColor(v12);
        v2_20.setLineSpacing(((float) this.dp(2)), 1065353216);
        android.widget.Button v10_17 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v10_17.topMargin = this.dp(6);
        v5_35.addView(v2_20, v10_17);
        com.example.mockloc.MainActivity$6 v2_22 = new android.widget.Button(this);
        this.btnRun = v2_22;
        v2_22.setText("\u542f \u52a8");
        this.btnRun.setAllCaps(0);
        this.btnRun.setTextSize(2, 1099431936);
        this.btnRun.setTextColor(-1);
        com.example.mockloc.MainActivity$6 v2_27 = new android.graphics.drawable.GradientDrawable();
        v2_27.setColor(v13_0);
        v2_27.setCornerRadius(((float) this.dp(12)));
        this.btnRun.setBackground(v2_27);
        com.example.mockloc.MainActivity$6 v2_29 = new android.widget.LinearLayout$LayoutParams(-1, this.dp(58));
        v2_29.topMargin = this.dp(20);
        v3_3.addView(this.btnRun, v2_29);
        com.example.mockloc.MainActivity$6 v2_31 = new android.widget.TextView(this);
        this.tvStatus = v2_31;
        v2_31.setText("\u672a\u542f\u52a8");
        this.tvStatus.setTextSize(2, 1095761920);
        this.tvStatus.setTextColor(v12);
        this.tvStatus.setLineSpacing(((float) this.dp(2)), 1065353216);
        com.example.mockloc.MainActivity$6 v2_36 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v2_36.topMargin = this.dp(12);
        v3_3.addView(this.tvStatus, v2_36);
        com.example.mockloc.MainActivity$6 v2_38 = new android.widget.TextView(this);
        this.tvCheck = v2_38;
        v2_38.setTextSize(2, 1094713344);
        this.tvCheck.setTextColor(v12);
        this.tvCheck.setLineSpacing(((float) this.dp(2)), 1065353216);
        com.example.mockloc.MainActivity$6 v2_43 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v2_43.topMargin = this.dp(10);
        v3_3.addView(this.tvCheck, v2_43);
        com.example.mockloc.MainActivity$6 v2_45 = new android.widget.LinearLayout(this);
        v2_45.setOrientation(0);
        android.widget.Button v5_29 = new android.widget.LinearLayout$LayoutParams(-1, this.dp(42));
        v5_29.topMargin = this.dp(16);
        v3_3.addView(v2_45, v5_29);
        android.widget.Button v5_31 = this.smallBtn("\u6539\u5750\u6807");
        android.widget.Button v8_18 = this.smallBtn("\u6062\u590d\u9884\u8bbe");
        android.widget.Button v10_21 = this.smallBtn("\u5f00\u53d1\u8005\u9009\u9879");
        v2_45.addView(v5_31, new android.widget.LinearLayout$LayoutParams(0, -1, 1065353216));
        v2_45.addView(v8_18, new android.widget.LinearLayout$LayoutParams(0, -1, 1065353216));
        v2_45.addView(v10_21, new android.widget.LinearLayout$LayoutParams(0, -1, 1067030938));
        com.example.mockloc.MainActivity$6 v2_47 = new android.widget.TextView(this);
        v2_47.setText("\u9996\u6b21\u4f7f\u7528\u5fc5\u987b\u5148\u5f00\u6743\u9650\uff1a\u8bbe\u7f6e \u2192 \u7cfb\u7edf\u548c\u66f4\u65b0 \u2192 \u5f00\u53d1\u4eba\u5458\u9009\u9879 \u2192\u300c\u9009\u62e9\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u2192 \u9009\u300c\u6a21\u62df\u5b9a\u4f4d\u300d\u3002\n\u8363\u8000\u9632\u6740\u540e\u53f0\uff1a\u8bbe\u7f6e \u2192 \u5e94\u7528\u548c\u670d\u52a1 \u2192 \u5e94\u7528\u542f\u52a8\u7ba1\u7406 \u2192 \u672c\u5e94\u7528 \u2192 \u6539\u4e3a\u624b\u52a8\u7ba1\u7406\uff08\u4e09\u9879\u5168\u5f00\uff09\u3002\n\u7528\u4e8e\u5fae\u4fe1\u5171\u4eab\u4f4d\u7f6e\uff1a\u5148\u70b9\u542f\u52a8 \u2192 \u5f7b\u5e95\u9000\u51fa\u5fae\u4fe1\uff08\u8bbe\u7f6e\u2192\u5e94\u7528\u2192\u5fae\u4fe1\u2192\u5f3a\u884c\u505c\u6b62\uff09\u2192 \u518d\u6253\u5f00\u5fae\u4fe1\u53d1\u8d77\u5171\u4eab\u3002\u987a\u5e8f\u53cd\u4e86\u4f1a\u5148\u62ff\u5230\u771f\u5b9e\u4f4d\u7f6e\u3002");
        v2_47.setTextSize(2, 1094189056);
        v2_47.setTextColor(v12);
        v2_47.setLineSpacing(((float) this.dp(3)), 1065353216);
        android.widget.LinearLayout$LayoutParams v4_16 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v4_16.topMargin = this.dp(16);
        v3_3.addView(v2_47, v4_16);
        this.btnRun.setOnClickListener(new com.example.mockloc.MainActivity$3(this));
        v5_31.setOnClickListener(new com.example.mockloc.MainActivity$4(this));
        v8_18.setOnClickListener(new com.example.mockloc.MainActivity$5(this));
        v10_21.setOnClickListener(new com.example.mockloc.MainActivity$6(this));
        return v1_1;
    }

    private int dp(int p2)
    {
        return Math.round((((float) p2) * this.getResources().getDisplayMetrics().density));
    }

    private boolean hasLocationPermission()
    {
        int v0_2;
        if (this.checkSelfPermission("android.permission.ACCESS_FINE_LOCATION") != 0) {
            v0_2 = 0;
        } else {
            v0_2 = 1;
        }
        return v0_2;
    }

    private void inject()
    {
        android.content.Intent v0_1 = new android.content.Intent(this, com.example.mockloc.MockService);
        v0_1.setAction("com.example.mockloc.START");
        v0_1.putExtra("lat", this.wgsLat);
        v0_1.putExtra("lng", this.wgsLng);
        this.startForegroundService(v0_1);
        return;
    }

    private boolean isMockAppSelected()
    {
        android.location.LocationManager v1_2 = ((android.location.LocationManager) this.getSystemService("location"));
        if (v1_2 != null) {
            try {
                v1_2.removeTestProvider("_mockloc_probe");
                try {
                    v1_2.addTestProvider("_mockloc_probe", 0, 0, 0, 0, 1, 1, 1, 1, 1);
                    v1_2.removeTestProvider("_mockloc_probe");
                    return 1;
                } catch (Exception v0) {
                    return 1;
                }
            } catch (android.location.LocationManager v2) {
            } catch (Exception v0) {
                return 0;
            }
            v1_2.addTestProvider("_mockloc_probe", 0, 0, 0, 0, 1, 1, 1, 1, 1);
            v1_2.removeTestProvider("_mockloc_probe");
            return 1;
        } else {
            return 0;
        }
    }

    private void loadPoint()
    {
        double[] v0_2 = this.getSharedPreferences("mockloc", 0);
        if (!v0_2.getBoolean("custom", 0)) {
            this.gcjLat = 28.011661;
            this.gcjLng = 120.685782;
            this.tvTag.setText("\u9884\u8bbe");
        } else {
            this.gcjLat = Double.longBitsToDouble(v0_2.getLong("gcj_lat", Double.doubleToLongBits(28.011661)));
            this.gcjLng = Double.longBitsToDouble(v0_2.getLong("gcj_lng", Double.doubleToLongBits(120.685782)));
            this.tvTag.setText("\u81ea\u5b9a\u4e49");
        }
        double[] v0_4 = com.example.mockloc.Coordinates.gcj2wgs(this.gcjLat, this.gcjLng);
        this.wgsLat = v0_4[0];
        this.wgsLng = v0_4[1];
        return;
    }

    private android.widget.EditText numField(String p3, String p4)
    {
        android.widget.EditText v0_1 = new android.widget.EditText(this);
        v0_1.setHint(p3);
        v0_1.setText(p4);
        v0_1.setTextSize(2, 1098907648);
        v0_1.setInputType(12290);
        android.widget.LinearLayout$LayoutParams v3_1 = new android.widget.LinearLayout$LayoutParams(-1, -2);
        v3_1.topMargin = this.dp(8);
        v0_1.setLayoutParams(v3_1);
        return v0_1;
    }

    private String readClipboard()
    {
        CharSequence v0_5 = ((android.content.ClipboardManager) this.getSystemService("clipboard"));
        String v1 = "";
        if ((v0_5 != null) && ((v0_5.hasPrimaryClip()) && (v0_5.getPrimaryClip() != null))) {
            CharSequence v0_2 = v0_5.getPrimaryClip().getItemAt(0);
            if (v0_2.getText() != null) {
                v1 = v0_2.getText().toString();
            }
            return v1;
        } else {
            return "";
        }
    }

    private void refreshPointViews()
    {
        this.tvTarget.setText(new StringBuilder().append(com.example.mockloc.Coordinates.fmt(this.gcjLat)).append(", ").append(com.example.mockloc.Coordinates.fmt(this.gcjLng)).toString());
        this.tvWgs.setText(new StringBuilder().append(com.example.mockloc.Coordinates.fmt(this.wgsLat)).append(", ").append(com.example.mockloc.Coordinates.fmt(this.wgsLng)).append("   \uff08\u4e24\u8005\u76f8\u5dee ").append(Math.round(com.example.mockloc.Coordinates.distanceMeters(this.gcjLat, this.gcjLng, this.wgsLat, this.wgsLng))).append(" \u7c73\uff0c\u5c5e\u5750\u6807\u7cfb\u6b63\u5e38\u504f\u79fb\uff09").toString());
        return;
    }

    private void requestBatteryExemption()
    {
        try {
            android.widget.Toast v0_2 = new android.content.Intent("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS");
            v0_2.setData(android.net.Uri.parse(new StringBuilder().append("package:").append(this.getPackageName()).toString()));
            this.startActivity(v0_2);
        } catch (android.widget.Toast v0) {
            android.widget.Toast.makeText(this, "\u6253\u4e0d\u5f00\u7535\u6c60\u767d\u540d\u5355\u8bbe\u7f6e\uff1a\u8bf7\u5230 \u8bbe\u7f6e \u2192 \u7535\u6c60 \u2192 \u5e94\u7528\u8017\u7535\u7ba1\u7406 \u624b\u52a8\u653e\u884c", 1).show();
        }
        return;
    }

    private void resetToPreset()
    {
        this.getSharedPreferences("mockloc", 0).edit().remove("custom").apply();
        this.loadPoint();
        this.refreshPointViews();
        android.widget.Toast.makeText(this, "\u5df2\u6062\u590d\u9884\u8bbe\u70b9", 0).show();
        if (this.running) {
            this.inject();
            this.tvStatus.setText("\u5df2\u5207\u56de\u9884\u8bbe\u70b9\uff0c\u5b9a\u4f4d\u5df2\u66f4\u65b0");
        }
        return;
    }

    private void showEditDialog()
    {
        android.app.AlertDialog v0_1 = new android.widget.LinearLayout(this);
        v0_1.setOrientation(1);
        v0_1.setPadding(this.dp(22), this.dp(6), this.dp(22), 0);
        android.widget.EditText v1_2 = new android.widget.TextView(this);
        v1_2.setText("\u586b\u5730\u56fe\u4e0a\u770b\u5230\u7684\u5750\u6807\uff08GCJ-02\uff09\uff0cApp \u4f1a\u81ea\u52a8\u53cd\u7b97\u6210 WGS-84 \u6ce8\u5165\u3002");
        v1_2.setTextSize(2, 1094713344);
        v1_2.setTextColor(com.example.mockloc.MainActivity.COLOR_SUB);
        v1_2.setLineSpacing(((float) this.dp(2)), 1065353216);
        v0_1.addView(v1_2);
        android.widget.EditText v1_6 = this.numField("\u7eac\u5ea6", com.example.mockloc.Coordinates.fmt(this.gcjLat));
        android.widget.EditText v2_8 = this.numField("\u7ecf\u5ea6", com.example.mockloc.Coordinates.fmt(this.gcjLng));
        v0_1.addView(v1_6);
        v0_1.addView(v2_8);
        android.app.AlertDialog v0_6 = new android.app.AlertDialog$Builder(this).setTitle("\u4fee\u6539\u76ee\u6807\u70b9").setView(v0_1).setPositiveButton("\u4fdd\u5b58", 0).setNegativeButton("\u53d6\u6d88", 0).setNeutralButton("\u7c98\u8d34", 0).create();
        v0_6.setOnShowListener(new com.example.mockloc.MainActivity$7(this, v0_6, v1_6, v2_8));
        v0_6.show();
        return;
    }

    private void showMockDialog()
    {
        new android.app.AlertDialog$Builder(this).setTitle("\u8fd8\u5dee\u4e00\u6b65\uff1a\u628a\u672c\u5e94\u7528\u8bbe\u4e3a\u6a21\u62df\u4f4d\u7f6e\u5e94\u7528").setMessage("\u7cfb\u7edf\u7684\u5019\u9009\u5217\u8868\u53ea\u6536\u5f55\u5728\u6e05\u5355\u91cc\u58f0\u660e\u4e86\u6a21\u62df\u4f4d\u7f6e\u6743\u9650\u7684\u5e94\u7528\uff0c\u672c\u7248\u5df2\u8865\u4e0a\u3002\u5982\u679c\u5217\u8868\u91cc\u4ecd\u770b\u4e0d\u5230\u300c\u6a21\u62df\u5b9a\u4f4d\u300d\uff1a\n\n1. \u9000\u51fa\u8bbe\u7f6e\uff0c\u91cd\u65b0\u8fdb\u4e00\u6b21\uff08\u5217\u8868\u6709\u7f13\u5b58\uff09\n2. \u8fd8\u662f\u4e0d\u884c\u5c31\u91cd\u542f\u624b\u673a\u540e\u518d\u770b\n\n\u8def\u5f84\uff1a\u8bbe\u7f6e \u2192 \u7cfb\u7edf\u548c\u66f4\u65b0 \u2192 \u5f00\u53d1\u4eba\u5458\u9009\u9879 \u2192\u300c\u9009\u62e9\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u2192 \u9009\u300c\u6a21\u62df\u5b9a\u4f4d\u300d").setPositiveButton("\u53bb\u5f00\u53d1\u8005\u9009\u9879", new com.example.mockloc.MainActivity$2(this)).setNeutralButton("\u6211\u91cd\u88c5\u8fc7\uff0c\u518d\u8bd5\u4e00\u6b21", new com.example.mockloc.MainActivity$1(this)).setNegativeButton("\u53d6\u6d88", 0).show();
        return;
    }

    private android.widget.Button smallBtn(String p4)
    {
        android.widget.Button v0_1 = new android.widget.Button(this);
        v0_1.setText(p4);
        v0_1.setAllCaps(0);
        v0_1.setTextSize(2, 1095237632);
        v0_1.setTextColor(android.graphics.Color.rgb(60, 68, 80));
        android.graphics.drawable.GradientDrawable v4_3 = new android.graphics.drawable.GradientDrawable();
        v4_3.setColor(-1);
        v4_3.setCornerRadius(((float) this.dp(10)));
        v0_1.setBackground(v4_3);
        return v0_1;
    }

    private void start()
    {
        if (this.hasLocationPermission()) {
            if (this.isMockAppSelected()) {
                if ((android.os.Build$VERSION.SDK_INT >= 33) && (this.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != 0)) {
                    this.requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}), 101);
                }
                this.inject();
                this.updateCheck();
                this.verifyInjection();
                this.running = 1;
                this.btnRun.setText("\u505c \u6b62");
                String[] v0_5 = new android.graphics.drawable.GradientDrawable();
                v0_5.setColor(com.example.mockloc.MainActivity.COLOR_RED);
                v0_5.setCornerRadius(((float) this.dp(12)));
                this.btnRun.setBackground(v0_5);
                this.tvStatus.setTextColor(com.example.mockloc.MainActivity.COLOR_BLUE);
                this.tvStatus.setText(new StringBuilder().append("\u5df2\u5728\u8fd0\u884c\uff0c\u5b9a\u4f4d\u9501\u5b9a\u5728 ").append(com.example.mockloc.Coordinates.fmt(this.gcjLat)).append(", ").append(com.example.mockloc.Coordinates.fmt(this.gcjLng)).append("\n\u82e5\u5730\u56fe\u6ca1\u53cd\u5e94\uff0c\u68c0\u67e5\u662f\u5426\u5df2\u628a\u672c\u5e94\u7528\u8bbe\u4e3a\u300c\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u3002").toString());
                return;
            } else {
                this.tvStatus.setTextColor(com.example.mockloc.MainActivity.COLOR_RED);
                this.tvStatus.setText("\u672a\u9009\u4e2d\u300c\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\uff0c\u6ce8\u5165\u65e0\u6cd5\u751f\u6548");
                this.updateCheck();
                this.showMockDialog();
                return;
            }
        } else {
            this.requestPermissions(new String[] {"android.permission.ACCESS_FINE_LOCATION", "android.permission.ACCESS_COARSE_LOCATION"}), 100);
            this.tvStatus.setTextColor(com.example.mockloc.MainActivity.COLOR_RED);
            this.tvStatus.setText("\u8bf7\u5141\u8bb8\u5b9a\u4f4d\u6743\u9650\uff0c\u7136\u540e\u518d\u70b9\u4e00\u6b21\u300c\u542f\u52a8\u300d");
            this.updateCheck();
            return;
        }
    }

    private void stop()
    {
        android.widget.TextView v0_5 = new android.content.Intent(this, com.example.mockloc.MockService);
        v0_5.setAction("com.example.mockloc.STOP");
        try {
            this.startService(v0_5);
        } catch (android.widget.TextView v0) {
            this.stopService(new android.content.Intent(this, com.example.mockloc.MockService));
        }
        this.running = 0;
        this.btnRun.setText("\u542f \u52a8");
        android.widget.TextView v0_4 = new android.graphics.drawable.GradientDrawable();
        v0_4.setColor(com.example.mockloc.MainActivity.COLOR_BLUE);
        v0_4.setCornerRadius(((float) this.dp(12)));
        this.btnRun.setBackground(v0_4);
        this.tvStatus.setTextColor(com.example.mockloc.MainActivity.COLOR_SUB);
        this.tvStatus.setText("\u5df2\u505c\u6b62");
        return;
    }

    private void updateCheck()
    {
        String v5_0;
        int v0_0 = this.hasLocationPermission();
        int v1_0 = this.isMockAppSelected();
        int v2_0 = this.batteryExempted();
        android.widget.TextView v3_3 = new StringBuilder();
        StringBuilder vtmp4 = v3_3.append("\u81ea\u68c0\u3000\u5b9a\u4f4d\u6743\u9650\uff1a");
        if (v0_0 == 0) {
            v5_0 = "\u672a\u5141\u8bb8";
        } else {
            v5_0 = "\u5df2\u5141\u8bb8";
        }
        String v5_1;
        vtmp4.append(v5_0);
        StringBuilder vtmp6 = v3_3.append("\u3000\uff5c\u3000\u6a21\u62df\u4f4d\u7f6e\u5e94\u7528\uff1a");
        if (v1_0 == 0) {
            v5_1 = "\u672a\u9009\u4e2d";
        } else {
            v5_1 = "\u5df2\u9009\u4e2d";
        }
        String v5_2;
        vtmp6.append(v5_1);
        StringBuilder vtmp8 = v3_3.append("\n\u7535\u6c60\u4f18\u5316\u767d\u540d\u5355\uff1a");
        if (v2_0 == 0) {
            v5_2 = "\u672a\u52a0\u5165\uff08\u8363\u8000\u4f1a\u6740\u6389\u6ce8\u5165\uff09";
        } else {
            v5_2 = "\u5df2\u52a0\u5165\uff08\u9632\u6740\u540e\u53f0\uff09";
        }
        vtmp8.append(v5_2);
        if ((v0_0 == 0) || ((v1_0 == 0) || (v2_0 == 0))) {
            if (v0_0 != 0) {
                if (v1_0 != 0) {
                    v3_3.append("\n\u70b9\u300c\u542f\u52a8\u300d\u540e\u4f1a\u5f39\u51fa\u7535\u6c60\u767d\u540d\u5355\u7533\u8bf7\uff0c\u9009\u300c\u5141\u8bb8\u300d");
                } else {
                    v3_3.append("\n\u8bf7\u5230 \u5f00\u53d1\u8005\u9009\u9879 \u2192\u300c\u9009\u62e9\u6a21\u62df\u4f4d\u7f6e\u4fe1\u606f\u5e94\u7528\u300d\u2192 \u9009\u300c\u6a21\u62df\u5b9a\u4f4d\u300d");
                }
            } else {
                v3_3.append("\n\u8bf7\u70b9\u300c\u542f\u52a8\u300d\uff0c\u7cfb\u7edf\u4f1a\u5f39\u6743\u9650\u7533\u8bf7\uff0c\u9009\u300c\u59cb\u7ec8\u5141\u8bb8\u300d");
            }
        } else {
            v3_3.append("\n\u68c0\u67e5\u901a\u8fc7\uff0c\u53ef\u4ee5\u70b9\u300c\u542f\u52a8\u300d");
        }
        int v0_1;
        this.tvCheck.setText(v3_3.toString());
        android.widget.TextView v3_1 = this.tvCheck;
        if ((v0_0 == 0) || ((v1_0 == 0) || (v2_0 == 0))) {
            v0_1 = com.example.mockloc.MainActivity.COLOR_RED;
        } else {
            v0_1 = android.graphics.Color.rgb(38, 140, 100);
        }
        v3_1.setTextColor(v0_1);
        return;
    }

    private void verifyInjection()
    {
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(new com.example.mockloc.MainActivity$8(this), 2200);
        return;
    }

    protected void onCreate(android.os.Bundle p1)
    {
        super.onCreate(p1);
        this.setContentView(this.buildUi());
        this.loadPoint();
        this.refreshPointViews();
        return;
    }

    protected void onResume()
    {
        super.onResume();
        if (this.tvCheck != null) {
            this.updateCheck();
        }
        return;
    }
}
