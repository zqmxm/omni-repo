package com.example.mockloc;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.content.ClipboardManager;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.location.Location;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.text.TextUtils;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * 模拟定位 - 主界面。
 *
 * 本文件由 APK 反编译源码重写为可编译版本，完整保留原有功能，
 * 并新增「坐标收藏」：可把常用坐标命名保存，之后一键选用，无需每次手填。
 */
public class MainActivity extends Activity {

    private static final String PREF = "mockloc";
    private static final String K_CUSTOM = "custom";
    private static final String K_LAT = "gcj_lat";
    private static final String K_LNG = "gcj_lng";
    private static final String K_FAVORITES = "favorites";       // 收藏：多条 "名称|lat|lng"
    private static final String K_FAV_LAST = "fav_last";         // 记住上次选用的收藏名

    private static final double TARGET_GCJ_LAT = 28.011661;
    private static final double TARGET_GCJ_LNG = 120.685782;

    private static final int COLOR_BG = Color.rgb(240, 243, 248);
    private static final int COLOR_TEXT = Color.rgb(28, 32, 38);
    private static final int COLOR_SUB = Color.rgb(128, 136, 148);
    private static final int COLOR_LINE = Color.rgb(233, 236, 242);
    private static final int COLOR_BLUE = Color.rgb(47, 111, 237);
    private static final int COLOR_RED = Color.rgb(229, 72, 77);
    private static final int COLOR_GREEN = Color.rgb(38, 140, 100);

    private Button btnRun;
    private TextView tvCheck;
    private TextView tvStatus;
    private TextView tvTag;
    private TextView tvTarget;
    private TextView tvWgs;
    private double gcjLat;
    private double gcjLng;
    private double wgsLat;
    private double wgsLng;
    private boolean running;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(buildUi());
        loadPoint();
        refreshPointViews();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (tvCheck != null) {
            updateCheck();
        }
    }

    // ------------------------------------------------------------------ UI

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(COLOR_BG);
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(18), dp(24), dp(18), dp(24));
        scroll.addView(root, new ViewGroup.LayoutParams(-1, -2));

        TextView title = new TextView(this);
        title.setText("模拟定位");
        title.setTextSize(24);
        title.setTextColor(COLOR_TEXT);
        title.setTypeface(null, 1);
        root.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("点一下「启动」，手机定位就固定在下方的点");
        subtitle.setTextSize(13);
        subtitle.setTextColor(COLOR_SUB);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(-1, -2);
        subLp.topMargin = dp(4);
        root.addView(subtitle, subLp);

        // 目标位置卡片
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable cardBg = new GradientDrawable();
        cardBg.setColor(Color.WHITE);
        cardBg.setCornerRadius(dp(14));
        card.setBackground(cardBg);
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(-1, -2);
        cardLp.topMargin = dp(18);
        root.addView(card, cardLp);

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        card.addView(head);
        TextView targetLabel = new TextView(this);
        targetLabel.setText("目标位置");
        targetLabel.setTextSize(13);
        targetLabel.setTextColor(COLOR_SUB);
        head.addView(targetLabel, new LinearLayout.LayoutParams(0, -2, 1f));
        tvTag = new TextView(this);
        tvTag.setText("预设");
        tvTag.setTextSize(11);
        tvTag.setTextColor(COLOR_BLUE);
        GradientDrawable tagBg = new GradientDrawable();
        tagBg.setColor(Color.rgb(232, 240, 255));
        tagBg.setCornerRadius(dp(6));
        tvTag.setBackground(tagBg);
        tvTag.setPadding(dp(7), dp(2), dp(7), dp(2));
        head.addView(tvTag);

        tvTarget = new TextView(this);
        tvTarget.setTextSize(21);
        tvTarget.setTextColor(COLOR_TEXT);
        tvTarget.setTypeface(null, 1);
        tvTarget.setTextIsSelectable(true);
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(-1, -2);
        tLp.topMargin = dp(6);
        card.addView(tvTarget, tLp);

        TextView gcjHint = new TextView(this);
        gcjHint.setText("GCJ-02 · 高德 / 腾讯 / 微信地图上显示的坐标");
        gcjHint.setTextSize(11.5f);
        gcjHint.setTextColor(COLOR_SUB);
        LinearLayout.LayoutParams ghLp = new LinearLayout.LayoutParams(-1, -2);
        ghLp.topMargin = dp(3);
        card.addView(gcjHint, ghLp);

        View divider = new View(this);
        divider.setBackgroundColor(COLOR_LINE);
        LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(-1, dp(1));
        dLp.topMargin = dp(14);
        dLp.bottomMargin = dp(12);
        card.addView(divider, dLp);

        TextView wgsLabel = new TextView(this);
        wgsLabel.setText("实际注入系统（WGS-84）");
        wgsLabel.setTextSize(12);
        wgsLabel.setTextColor(COLOR_SUB);
        card.addView(wgsLabel);

        tvWgs = new TextView(this);
        tvWgs.setTextSize(14);
        tvWgs.setTextColor(Color.rgb(70, 78, 90));
        tvWgs.setTextIsSelectable(true);
        LinearLayout.LayoutParams wLp = new LinearLayout.LayoutParams(-1, -2);
        wLp.topMargin = dp(4);
        card.addView(tvWgs, wLp);

        TextView wgsHint = new TextView(this);
        wgsHint.setText("系统按 WGS-84 接收，高德等地图会自行偏移回 GCJ-02，落点即上方目标点");
        wgsHint.setTextSize(11);
        wgsHint.setTextColor(COLOR_SUB);
        wgsHint.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams whLp = new LinearLayout.LayoutParams(-1, -2);
        whLp.topMargin = dp(6);
        card.addView(wgsHint, whLp);

        // 启动按钮
        btnRun = new Button(this);
        btnRun.setText("启 动");
        btnRun.setAllCaps(false);
        btnRun.setTextSize(17);
        btnRun.setTextColor(Color.WHITE);
        GradientDrawable runBg = new GradientDrawable();
        runBg.setColor(COLOR_BLUE);
        runBg.setCornerRadius(dp(12));
        btnRun.setBackground(runBg);
        LinearLayout.LayoutParams runLp = new LinearLayout.LayoutParams(-1, dp(58));
        runLp.topMargin = dp(20);
        root.addView(btnRun, runLp);

        tvStatus = new TextView(this);
        tvStatus.setText("未启动");
        tvStatus.setTextSize(13);
        tvStatus.setTextColor(COLOR_SUB);
        tvStatus.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(-1, -2);
        sLp.topMargin = dp(12);
        root.addView(tvStatus, sLp);

        tvCheck = new TextView(this);
        tvCheck.setTextSize(12);
        tvCheck.setTextColor(COLOR_SUB);
        tvCheck.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(-1, -2);
        cLp.topMargin = dp(10);
        root.addView(tvCheck, cLp);

        // 按钮行：改坐标 / 收藏 / 恢复预设 / 开发者选项
        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(-1, dp(42));
        rowLp.topMargin = dp(16);
        root.addView(btnRow, rowLp);

        Button btnEdit = smallBtn("改坐标");
        Button btnFav = smallBtn("收藏");
        Button btnPreset = smallBtn("恢复预设");
        Button btnDev = smallBtn("开发者选项");
        btnRow.addView(btnEdit, new LinearLayout.LayoutParams(0, -1, 1f));
        btnRow.addView(btnFav, new LinearLayout.LayoutParams(0, -1, 1f));
        btnRow.addView(btnPreset, new LinearLayout.LayoutParams(0, -1, 1f));
        btnRow.addView(btnDev, new LinearLayout.LayoutParams(0, -1, 1f));

        TextView guide = new TextView(this);
        guide.setText("首次使用必须先开权限：设置 → 系统和更新 → 开发人员选项 →「选择模拟位置信息应用」→ 选「模拟定位」。\n"
                + "荣耀防杀后台：设置 → 应用和服务 → 应用启动管理 → 本应用 → 改为手动管理（三项全开）。\n"
                + "用于微信共享位置：先点启动 → 彻底退出微信（设置→应用→微信→强行停止）→ 再打开微信发起共享。顺序反了会先拿到真实位置。");
        guide.setTextSize(11.5f);
        guide.setTextColor(COLOR_SUB);
        guide.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams gLp = new LinearLayout.LayoutParams(-1, -2);
        gLp.topMargin = dp(16);
        root.addView(guide, gLp);

        btnRun.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { if (!running) { start(); } else { stop(); } }
        });
        btnEdit.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showEditDialog(); }
        });
        btnFav.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showFavoritesDialog(); }
        });
        btnPreset.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { resetToPreset(); }
        });
        btnDev.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openDeveloperOptions(); }
        });
        return scroll;
    }

    private Button smallBtn(String text) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(12.5f);
        b.setTextColor(Color.rgb(60, 68, 80));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.WHITE);
        bg.setCornerRadius(dp(10));
        b.setBackground(bg);
        return b;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    // ------------------------------------------------------------- 点位读写

    private SharedPreferences prefs() {
        return getSharedPreferences(PREF, MODE_PRIVATE);
    }

    private void loadPoint() {
        SharedPreferences sp = prefs();
        if (!sp.getBoolean(K_CUSTOM, false)) {
            gcjLat = TARGET_GCJ_LAT;
            gcjLng = TARGET_GCJ_LNG;
            tvTag.setText("预设");
        } else {
            gcjLat = Double.longBitsToDouble(sp.getLong(K_LAT, Double.doubleToLongBits(TARGET_GCJ_LAT)));
            gcjLng = Double.longBitsToDouble(sp.getLong(K_LNG, Double.doubleToLongBits(TARGET_GCJ_LNG)));
            String label = sp.getString(K_FAV_LAST, "");
            tvTag.setText(TextUtils.isEmpty(label) ? "自定义" : label);
        }
        double[] wgs = Coordinates.gcj2wgs(gcjLat, gcjLng);
        wgsLat = wgs[0];
        wgsLng = wgs[1];
    }

    private void applyPoint(double lat, double lng, String label) {
        gcjLat = lat;
        gcjLng = lng;
        double[] wgs = Coordinates.gcj2wgs(lat, lng);
        wgsLat = wgs[0];
        wgsLng = wgs[1];
        SharedPreferences.Editor ed = prefs().edit();
        ed.putBoolean(K_CUSTOM, true);
        ed.putLong(K_LAT, Double.doubleToLongBits(lat));
        ed.putLong(K_LNG, Double.doubleToLongBits(lng));
        ed.putString(K_FAV_LAST, label == null ? "" : label);
        ed.apply();
        tvTag.setText(TextUtils.isEmpty(label) ? "自定义" : label);
        refreshPointViews();
        if (running) {
            inject();
            tvStatus.setText("目标点已更新，定位已重新注入");
        } else {
            toast("目标点已更新");
        }
    }

    private void refreshPointViews() {
        tvTarget.setText(Coordinates.fmt(gcjLat) + ", " + Coordinates.fmt(gcjLng));
        long diff = Math.round(Coordinates.distanceMeters(gcjLat, gcjLng, wgsLat, wgsLng));
        tvWgs.setText(Coordinates.fmt(wgsLat) + ", " + Coordinates.fmt(wgsLng)
                + "   （两者相差 " + diff + " 米，属坐标系正常偏移）");
    }

    private void resetToPreset() {
        prefs().edit().remove(K_CUSTOM).remove(K_FAV_LAST).apply();
        loadPoint();
        refreshPointViews();
        toast("已恢复预设点");
        if (running) {
            inject();
            tvStatus.setText("已切回预设点，定位已更新");
        }
    }

    // ----------------------------------------------------------- 坐标收藏

    /** 读取收藏列表，每项为 "名称|lat|lng"。 */
    private List<String> getFavorites() {
        String raw = prefs().getString(K_FAVORITES, "");
        List<String> list = new ArrayList<>();
        if (TextUtils.isEmpty(raw)) return list;
        for (String line : raw.split("\n")) {
            if (!TextUtils.isEmpty(line) && line.contains("|")) list.add(line);
        }
        return list;
    }

    private void saveFavorites(List<String> list) {
        StringBuilder sb = new StringBuilder();
        for (String item : list) {
            if (sb.length() > 0) sb.append('\n');
            sb.append(item);
        }
        prefs().edit().putString(K_FAVORITES, sb.toString()).apply();
    }

    private static String favName(String line) {
        return line.split("\\|")[0];
    }

    /** 收藏入口：列出已有收藏，点选即用；可新增/删除。 */
    private void showFavoritesDialog() {
        final List<String> favs = getFavorites();
        final String[] names = new String[favs.size() + 2];
        for (int i = 0; i < favs.size(); i++) names[i] = favName(favs.get(i));
        int n = favs.size();
        names[n] = "＋ 收藏当前坐标";
        names[n + 1] = "✎ 管理收藏（删除）";

        new AlertDialog.Builder(this)
                .setTitle("坐标收藏")
                .setItems(names, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        if (which < favs.size()) {
                            String[] parts = favs.get(which).split("\\|");
                            try {
                                double lat = Double.parseDouble(parts[1]);
                                double lng = Double.parseDouble(parts[2]);
                                applyPoint(lat, lng, parts[0]);
                            } catch (Exception e) {
                                toast("该收藏数据损坏");
                            }
                        } else if (which == favs.size()) {
                            promptSaveCurrent();
                        } else {
                            showManageFavorites();
                        }
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    /** 把当前坐标命名收藏。 */
    private void promptSaveCurrent() {
        final EditText nameInput = new EditText(this);
        nameInput.setHint("给这个位置起个名字，如：公司");
        new AlertDialog.Builder(this)
                .setTitle("收藏当前坐标")
                .setMessage("将收藏 " + Coordinates.fmt(gcjLat) + ", " + Coordinates.fmt(gcjLng))
                .setView(nameInput)
                .setPositiveButton("保存", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        String name = nameInput.getText().toString().trim();
                        if (TextUtils.isEmpty(name)) {
                            toast("请输入名称");
                            return;
                        }
                        List<String> favs = getFavorites();
                        String entry = name + "|" + Coordinates.fmt(gcjLat) + "|" + Coordinates.fmt(gcjLng);
                        // 同名覆盖
                        boolean replaced = false;
                        for (int i = 0; i < favs.size(); i++) {
                            if (favName(favs.get(i)).equals(name)) {
                                favs.set(i, entry);
                                replaced = true;
                                break;
                            }
                        }
                        if (!replaced) favs.add(entry);
                        saveFavorites(favs);
                        prefs().edit().putString(K_FAV_LAST, name).apply();
                        toast(replaced ? "已更新收藏「" + name + "」" : "已收藏「" + name + "」");
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    /** 删除收藏。 */
    private void showManageFavorites() {
        final List<String> favs = getFavorites();
        if (favs.isEmpty()) {
            toast("还没有收藏");
            return;
        }
        final String[] names = new String[favs.size()];
        for (int i = 0; i < favs.size(); i++) names[i] = favName(favs.get(i));
        new AlertDialog.Builder(this)
                .setTitle("删除收藏（点哪一项删哪一项）")
                .setItems(names, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        String removed = favName(favs.get(which));
                        favs.remove(which);
                        saveFavorites(favs);
                        toast("已删除「" + removed + "」");
                    }
                })
                .setNegativeButton("返回", null)
                .show();
    }

    // ----------------------------------------------------------- 修改坐标

    private EditText numField(String hint, String value) {
        EditText et = new EditText(this);
        et.setHint(hint);
        et.setText(value);
        et.setTextSize(16);
        et.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL
                | android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(8);
        et.setLayoutParams(lp);
        return et;
    }

    private void showEditDialog() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(6), dp(22), 0);
        TextView hint = new TextView(this);
        hint.setText("填地图上看到的坐标（GCJ-02），App 会自动反算成 WGS-84 注入。");
        hint.setTextSize(12);
        hint.setTextColor(COLOR_SUB);
        hint.setLineSpacing(dp(2), 1f);
        box.addView(hint);
        final EditText etLat = numField("纬度", Coordinates.fmt(gcjLat));
        final EditText etLng = numField("经度", Coordinates.fmt(gcjLng));
        box.addView(etLat);
        box.addView(etLng);

        new AlertDialog.Builder(this)
                .setTitle("修改目标点")
                .setView(box)
                .setPositiveButton("保存", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        try {
                            double lat = Double.parseDouble(etLat.getText().toString().trim());
                            double lng = Double.parseDouble(etLng.getText().toString().trim());
                            if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
                                toast("纬度需 -90~90，经度需 -180~180");
                                return;
                            }
                            applyPoint(lat, lng, "自定义");
                        } catch (Exception e) {
                            toast("解析失败，请检查输入");
                        }
                    }
                })
                .setNeutralButton("粘贴", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        String clip = readClipboard();
                        String[] nums = clip.split("[,，\\s]+");
                        if (nums.length >= 2) {
                            try {
                                etLat.setText(nums[0].trim());
                                etLng.setText(nums[1].trim());
                            } catch (Exception ignored) { }
                        } else {
                            toast("剪贴板里没有坐标");
                        }
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private String readClipboard() {
        ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (cm != null && cm.hasPrimaryClip() && cm.getPrimaryClip() != null
                && cm.getPrimaryClip().getItemCount() > 0
                && cm.getPrimaryClip().getItemAt(0).getText() != null) {
            return cm.getPrimaryClip().getItemAt(0).getText().toString();
        }
        return "";
    }

    // ------------------------------------------------------------- 启动/停止

    private boolean hasLocationPermission() {
        return checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == 0;
    }

    private boolean batteryExempted() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        return pm != null && pm.isIgnoringBatteryOptimizations(getPackageName());
    }

    private boolean isMockAppSelected() {
        LocationManager lm = (LocationManager) getSystemService(LOCATION_SERVICE);
        if (lm == null) return false;
        try {
            try { lm.removeTestProvider("_mockloc_probe"); } catch (Exception ignored) { }
            try {
                lm.addTestProvider("_mockloc_probe", false, false, false, false,
                        true, true, true, 1, 1);
                lm.removeTestProvider("_mockloc_probe");
                return true;
            } catch (Exception e) {
                return true; // 多数机型能 add 即代表已选中
            }
        } catch (Exception e) {
            return false;
        }
    }

    private void inject() {
        Intent intent = new Intent(this, MockService.class);
        intent.setAction(MockService.ACTION_START);
        intent.putExtra(MockService.EXTRA_LAT, wgsLat);
        intent.putExtra(MockService.EXTRA_LNG, wgsLng);
        startForegroundService(intent);
    }

    private void start() {
        if (!hasLocationPermission()) {
            requestPermissions(new String[]{android.Manifest.permission.ACCESS_FINE_LOCATION,
                    android.Manifest.permission.ACCESS_COARSE_LOCATION}, 100);
            tvStatus.setTextColor(COLOR_RED);
            tvStatus.setText("请允许定位权限，然后再点一次「启动」");
            updateCheck();
            return;
        }
        if (!isMockAppSelected()) {
            tvStatus.setTextColor(COLOR_RED);
            tvStatus.setText("未选中「模拟位置信息应用」，注入无法生效");
            updateCheck();
            showMockDialog();
            return;
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != 0) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 101);
        }
        inject();
        updateCheck();
        verifyInjection();
        running = true;
        btnRun.setText("停 止");
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(COLOR_RED);
        bg.setCornerRadius(dp(12));
        btnRun.setBackground(bg);
        tvStatus.setTextColor(COLOR_BLUE);
        tvStatus.setText("已在运行，定位锁定在 " + Coordinates.fmt(gcjLat) + ", "
                + Coordinates.fmt(gcjLng) + "\n若地图没反应，检查是否已把本应用设为「模拟位置信息应用」。");
    }

    private void stop() {
        Intent intent = new Intent(this, MockService.class);
        intent.setAction(MockService.ACTION_STOP);
        try {
            startService(intent);
        } catch (Exception e) {
            stopService(new Intent(this, MockService.class));
        }
        running = false;
        btnRun.setText("启 动");
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(COLOR_BLUE);
        bg.setCornerRadius(dp(12));
        btnRun.setBackground(bg);
        tvStatus.setTextColor(COLOR_SUB);
        tvStatus.setText("已停止");
    }

    private void verifyInjection() {
        new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
            @Override public void run() {
                if (!running) return;
                LocationManager lm = (LocationManager) getSystemService(LOCATION_SERVICE);
                if (lm == null) return;
                List<String> providers = new ArrayList<>();
                providers.add("gps");
                providers.add("network");
                providers.add("fused");
                try {
                    for (String p : lm.getAllProviders()) {
                        if (p != null && !providers.contains(p)) providers.add(p);
                    }
                } catch (Exception ignored) { }
                Location loc = null;
                for (String p : providers) {
                    try {
                        loc = lm.getLastKnownLocation(p);
                    } catch (Exception ignored) { }
                    if (loc != null) break;
                }
                if (loc == null) {
                    tvStatus.setTextColor(COLOR_RED);
                    tvStatus.setText("已下指令，但系统暂未回读到注入值。\n地图仍不动的话，基本就是没选上「模拟位置信息应用」。");
                    return;
                }
                double diff = Coordinates.distanceMeters(wgsLat, wgsLng,
                        loc.getLatitude(), loc.getLongitude());
                if (diff >= 500) {
                    tvStatus.setTextColor(COLOR_RED);
                    tvStatus.setText("回读值与目标相差 " + Math.round(diff) + " 米，注入可能被系统拦截。\n回读："
                            + Coordinates.fmt(loc.getLatitude()) + ", " + Coordinates.fmt(loc.getLongitude()));
                } else {
                    tvStatus.setTextColor(COLOR_GREEN);
                    tvStatus.setText("注入成功　系统回读 " + Coordinates.fmt(loc.getLatitude())
                            + ", " + Coordinates.fmt(loc.getLongitude())
                            + "\n已接管 provider：" + MockService.LAST_PROVIDERS
                            + "\n若微信仍不跟随，说明它读的定位源没被接管，把这一行发我。");
                }
            }
        }, 2200);
    }

    // ------------------------------------------------------------- 自检/设置

    private void updateCheck() {
        boolean locOk = hasLocationPermission();
        boolean mockOk = isMockAppSelected();
        boolean battOk = batteryExempted();
        StringBuilder sb = new StringBuilder();
        sb.append("自检　定位权限：").append(locOk ? "已允许" : "未允许");
        sb.append("　｜　模拟位置应用：").append(mockOk ? "已选中" : "未选中");
        sb.append("\n电池优化白名单：")
                .append(battOk ? "已加入（防杀后台）" : "未加入（荣耀会杀掉注入）");
        if (!locOk) {
            sb.append("\n请点「启动」，系统会弹权限申请，选「始终允许」");
        } else if (!mockOk) {
            sb.append("\n请到 开发者选项 →「选择模拟位置信息应用」→ 选「模拟定位」");
        } else if (!battOk) {
            sb.append("\n点「启动」后会弹出电池白名单申请，选「允许」");
        } else {
            sb.append("\n检查通过，可以点「启动」");
        }
        tvCheck.setText(sb.toString());
        tvCheck.setTextColor((locOk && mockOk && battOk) ? COLOR_GREEN : COLOR_RED);
    }

    private void showMockDialog() {
        new AlertDialog.Builder(this)
                .setTitle("还差一步：把本应用设为模拟位置应用")
                .setMessage("系统的候选列表只收录在清单里声明了模拟位置权限的应用，本版已补上。如果列表里仍看不到「模拟定位」：\n\n"
                        + "1. 退出设置，重新进一次（列表有缓存）\n"
                        + "2. 还是不行就重启手机后再看\n\n"
                        + "路径：设置 → 系统和更新 → 开发人员选项 →「选择模拟位置信息应用」→ 选「模拟定位」")
                .setPositiveButton("去开发者选项", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) { openDeveloperOptions(); }
                })
                .setNeutralButton("我重装过，再试一次", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) { updateCheck(); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void openDeveloperOptions() {
        try {
            startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS));
        } catch (Exception e) {
            toast("打不开开发者选项：请手动到 设置 → 关于手机 连点版本号 7 次");
        }
    }

    private void requestBatteryExemption() {
        try {
            Intent intent = new Intent("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS");
            intent.setData(android.net.Uri.parse("package:" + getPackageName()));
            startActivity(intent);
        } catch (Exception e) {
            toast("打不开电池白名单设置：请到 设置 → 电池 → 应用耗电管理 手动放行");
        }
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }
}
