package com.zqmxm.videodl;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/**
 * 一键视频下载的主页面（支持多条链接同时下载）。
 *
 * <p>用法：粘贴网址（可一次多行）→ 点「添加」→ 点「全部下载」→ 等着即可。
 * v1.9 新增：自定义请求头、行内暂停/继续、实时速度、导出错误日志。</p>
 */
public class MainActivity extends Activity {
    private static final int REQ_PERMISSIONS = 2001;
    private static final int REQ_PICK_DIR = 2002;

    private static final String PREF_NAME = "videodl_prefs";
    private static final String KEY_TREE_URI = "save_tree_uri";
    private static final String KEY_TREE_NAME = "save_tree_name";
    private static final String KEY_FORMAT = "save_format";
    private static final String KEY_SPEED = "speed_mode";
    private static final String KEY_PARALLEL = "parallel_videos";
    private static final String KEY_COOKIE = "req_cookie";
    private static final String KEY_REFERER = "req_referer";
    private static final String KEY_UA = "req_ua";
    /** v6.9：跨站来源校验头（猫抓 requestHeaders.origin）。 */
    private static final String KEY_ORIGIN = "req_origin";
    private static final String KEY_BATCH_URLS = "batch_urls";
    private static final String KEY_BATCH_DONE = "batch_done";
    private static final String KEY_BATCH_ACTIVE = "batch_active"; // v4.9：与 DownloadService 共用，判断进程被杀后是否需续传
    private static final String KEY_BATCH_SUMMARY = "batch_summary";
    private static final String KEY_TASK_STATUS = "task_status_";
    private static final String KEY_TASK_RC = "task_rc_";
    private static final String SEP = "\n<<<>>>\n";

    private EditText urlInput;
    private Button addButton;
    private Button downloadButton;
    private Button clearButton;
    private Button pickDirButton;
    private Button resetDirButton;
    private Button headerButton;
    private Button exportLogButton;
    private Button captureButton;
    private TextView saveLocationText;
    private TextView headerSummaryText;
    private RadioGroup formatGroup;
    private RadioButton formatMp4;
    private RadioButton formatTs;
    private Spinner speedSpinner;
    private Spinner parallelSpinner;
    private TextView statusText;
    private ProgressBar progressBar;
    private LinearLayout listBox;
    private TextView emptyHint;

    private final List<String> urls = new ArrayList<>();
    private final List<TextView> rowStatusViews = new ArrayList<>();
    private final List<Button> rowActionViews = new ArrayList<>();
    private final List<Button> rowDeleteViews = new ArrayList<>();
    private boolean running = false;
    private final boolean[] paused = new boolean[256];

    private String treeUriStr;
    private String saveLocationName = "手机「下载」目录";
    private String format = FormatKit.MP4;
    private String speed = SpeedKit.FAST;

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (!DownloadService.ACTION_PROGRESS.equals(intent.getAction())) return;
            int index = intent.getIntExtra(DownloadService.EXTRA_INDEX, -1);
            String status = intent.getStringExtra(DownloadService.EXTRA_STATUS);
            int done = intent.getIntExtra(DownloadService.EXTRA_DONE, 0);
            int total = intent.getIntExtra(DownloadService.EXTRA_TOTAL, 0);
            boolean finished = intent.getBooleanExtra(DownloadService.EXTRA_FINISHED, false);
            boolean batchDone = intent.getBooleanExtra(DownloadService.EXTRA_BATCH_DONE, false);

            if (index < 0) {
                if (!TextUtils.isEmpty(status)) statusText.setText(status);
                if (batchDone) {
                    running = false;
                    setRunningUI(false);
                    if (!TextUtils.isEmpty(status)) Toast.makeText(MainActivity.this, status, Toast.LENGTH_LONG).show();
                }
                return;
            }

            setRowStatus(index, status);
            if (status != null && status.startsWith("已暂停")) paused[index] = true;
            else if (status != null && (status.startsWith("排队") || status.startsWith("完成"))) paused[index] = false;
            refreshRowAction(index);
            if (finished) {
                int fin = countFinished();
                progressBar.setMax(Math.max(urls.size(), 1));
                progressBar.setProgress(fin);
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("一键视频下载");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFFFFFFFF);
        int pad = dp(16);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("一键视频下载");
        title.setTextSize(20);
        title.setTextColor(0xFF222222);
        title.setGravity(Gravity.CENTER);
        root.addView(title, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView tip = new TextView(this);
        tip.setText("粘贴网址（可一次粘贴多行）→「添加」→「全部下载」。支持断点续传、自定义请求头。");
        tip.setTextSize(13);
        tip.setTextColor(0xFF666666);
        tip.setPadding(0, dp(8), 0, dp(8));
        root.addView(tip);

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        urlInput = new EditText(this);
        urlInput.setHint("粘贴 m3u8 / mp4 直链，或猫抓扩展页面链接（自动转真实地址 + 请求头），一行一个");
        urlInput.setTextSize(14);
        urlInput.setMinLines(2);
        urlInput.setMaxLines(4);
        addButton = new Button(this);
        addButton.setText("添加");
        inputRow.addView(urlInput, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        inputRow.addView(addButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(inputRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        addButton.setOnClickListener(v -> addUrls());

        saveLocationText = new TextView(this);
        saveLocationText.setTextSize(13);
        saveLocationText.setTextColor(0xFF444444);
        saveLocationText.setPadding(0, dp(10), 0, dp(4));
        root.addView(saveLocationText);
        LinearLayout dirRow = new LinearLayout(this);
        dirRow.setOrientation(LinearLayout.HORIZONTAL);
        pickDirButton = new Button(this);
        pickDirButton.setText("选择保存文件夹");
        resetDirButton = new Button(this);
        resetDirButton.setText("恢复默认");
        dirRow.addView(pickDirButton, 0);
        dirRow.addView(resetDirButton, 1);
        root.addView(dirRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        pickDirButton.setOnClickListener(v -> openFolderPicker());
        resetDirButton.setOnClickListener(v -> resetFolder());

        TextView formatLabel = new TextView(this);
        formatLabel.setText("保存格式：");
        formatLabel.setTextSize(13);
        formatLabel.setTextColor(0xFF444444);
        formatLabel.setPadding(0, dp(10), 0, dp(2));
        root.addView(formatLabel);
        formatGroup = new RadioGroup(this);
        formatGroup.setOrientation(LinearLayout.HORIZONTAL);
        formatMp4 = new RadioButton(this);
        formatMp4.setId(0x4D503401);
        formatMp4.setText("MP4（推荐，通用）");
        formatTs = new RadioButton(this);
        formatTs.setId(0x54530001);
        formatTs.setText("TS（原始拼接，最快）");
        formatMp4.setTextSize(13);
        formatTs.setTextSize(13);
        formatGroup.addView(formatMp4);
        formatGroup.addView(formatTs);
        root.addView(formatGroup, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        formatGroup.setOnCheckedChangeListener((group, checkedId) -> {
            format = checkedId == formatTs.getId() ? FormatKit.TS : FormatKit.MP4;
            getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit().putString(KEY_FORMAT, format).apply();
        });

        TextView speedLabel = new TextView(this);
        speedLabel.setText("下载加速：");
        speedLabel.setTextSize(13);
        speedLabel.setTextColor(0xFF444444);
        speedLabel.setPadding(0, dp(8), 0, dp(2));
        root.addView(speedLabel);
        speedSpinner = new Spinner(this);
        String[] speedItems = { SpeedKit.label(SpeedKit.STANDARD), SpeedKit.label(SpeedKit.FAST),
                SpeedKit.label(SpeedKit.TURBO), SpeedKit.label(SpeedKit.INSANE),
                SpeedKit.label(SpeedKit.ULTRA) }; // v5.9：可选超频档（默认不选）
        ArrayAdapter<String> speedAdapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, speedItems);
        speedAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        speedSpinner.setAdapter(speedAdapter);
        root.addView(speedSpinner, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        speedSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, android.view.View view, int pos, long id) {
                speed = pos == 0 ? SpeedKit.STANDARD : (pos == 2 ? SpeedKit.TURBO
                        : (pos == 3 ? SpeedKit.INSANE : (pos == 4 ? SpeedKit.ULTRA : SpeedKit.FAST)));
                getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit().putString(KEY_SPEED, speed).apply();
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });

        TextView parallelLabel = new TextView(this);
        parallelLabel.setText("同时下载条数：");
        parallelLabel.setTextSize(13);
        parallelLabel.setTextColor(0xFF444444);
        parallelLabel.setPadding(0, dp(8), 0, dp(2));
        root.addView(parallelLabel);
        parallelSpinner = new Spinner(this);
        String[] parallelItems = {
                SpeedKit.parallelLabel(SpeedKit.PARALLEL_ONE),
                SpeedKit.parallelLabel(SpeedKit.PARALLEL_TWO),
                SpeedKit.parallelLabel(SpeedKit.PARALLEL_FOUR)
        };
        ArrayAdapter<String> parallelAdapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, parallelItems);
        parallelAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        parallelSpinner.setAdapter(parallelAdapter);
        root.addView(parallelSpinner, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        parallelSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, android.view.View view, int pos, long id) {
                int pv = pos == 0 ? SpeedKit.PARALLEL_ONE : (pos == 2 ? SpeedKit.PARALLEL_FOUR : SpeedKit.PARALLEL_TWO);
                getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit().putInt(KEY_PARALLEL, pv).apply();
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });

        // 自定义请求头 + 导出日志
        LinearLayout toolRow = new LinearLayout(this);
        toolRow.setOrientation(LinearLayout.HORIZONTAL);
        headerButton = new Button(this);
        headerButton.setText("高级：请求头");
        exportLogButton = new Button(this);
        exportLogButton.setText("导出错误日志");
        captureButton = new Button(this);
        captureButton.setText("网页抓址");
        toolRow.addView(headerButton, 0);
        toolRow.addView(exportLogButton, 1);
        toolRow.addView(captureButton, 2);
        root.addView(toolRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        headerButton.setOnClickListener(v -> openHeaderDialog());
        exportLogButton.setOnClickListener(v -> exportLogs());
        captureButton.setOnClickListener(v -> openCapture());
        // v7.1：来源站单独一行、不再藏在「高级」里。跨站 HLS 的 403 几乎都卡在这一步。
        final Button originButton = new Button(this);
        originButton.setText("来源站（跨站 403 必填，点这里一键填）");
        originButton.setTextSize(13);
        originButton.setTextColor(0xFFB71C1C);
        root.addView(originButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        originButton.setOnClickListener(v -> openOriginDialog());
        // v7.3：把「复制猫抓链接 → 粘进来 → 填来源站 → 点下载」收成一步。
        final Button oneClickButton = new Button(this);
        oneClickButton.setText("一键粘贴猫抓链接并下载");
        oneClickButton.setTextSize(15);
        oneClickButton.setTextColor(0xFFFFFFFF);
        GradientDrawable oneBg = new GradientDrawable();
        oneBg.setCornerRadius(dp(8));
        oneBg.setColor(0xFF1565C0);
        oneClickButton.setBackground(oneBg);
        root.addView(oneClickButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        oneClickButton.setOnClickListener(v -> oneClickFromClipboard());

        headerSummaryText = new TextView(this);
        headerSummaryText.setTextSize(12);
        headerSummaryText.setTextColor(0xFF888888);
        root.addView(headerSummaryText);
        headerButton.setOnLongClickListener(v -> { clearHeaders(); return true; });

        TextView listLabel = new TextView(this);
        listLabel.setText("下载列表：");
        listLabel.setTextSize(14);
        listLabel.setTextColor(0xFF333333);
        listLabel.setPadding(0, dp(10), 0, dp(2));
        root.addView(listLabel);

        listBox = new LinearLayout(this);
        listBox.setOrientation(LinearLayout.VERTICAL);
        emptyHint = new TextView(this);
        emptyHint.setText("（还没有链接，先在上面粘贴并点「添加」）");
        emptyHint.setTextSize(13);
        emptyHint.setTextColor(0xFF999999);
        listBox.addView(emptyHint);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(listBox, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        downloadButton = new Button(this);
        downloadButton.setText("全部下载");
        clearButton = new Button(this);
        clearButton.setText("清空");
        btnRow.addView(downloadButton, 0);
        btnRow.addView(clearButton, 1);
        root.addView(btnRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // v4.9：后台保活引导入口——荣耀/MagicOS 等 ROM 会冻结后台网络，加白名单才能真正持续下载。
        final Button batteryButton = new Button(this);
        batteryButton.setText("后台保活设置（防中断）");
        batteryButton.setTextSize(13);
        batteryButton.setTextColor(0xFF6A1B9A);
        root.addView(batteryButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        batteryButton.setOnClickListener(v -> openBatteryWhitelistSettings());

        downloadButton.setOnClickListener(v -> startDownload());
        clearButton.setOnClickListener(v -> clearList());

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progressBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        statusText = new TextView(this);
        statusText.setText("就绪");
        statusText.setTextSize(14);
        statusText.setTextColor(0xFF333333);
        statusText.setPadding(0, dp(8), 0, dp(4));
        root.addView(statusText);

        setContentView(root);
        refreshSaveLocationLabel();
        restoreFormat();
        restoreSpeed();
        restoreParallel();
        refreshHeaderSummary();
        requestPermissionsIfNeeded();
    }

    /** v6.6：打开可见浏览器抓址页，用户手动过验证/点播放后挑一条地址回填。 */
    private void openCapture() {
        String seed = urlInput.getText().toString().trim();
        CatLinkKit.Info ci = CatLinkKit.parse(seed);
        if (ci != null && ci.valid()) seed = ci.url;   // v6.9：扩展页链接先转成真实播放列表
        if (!seed.startsWith("http")) {
            String first = UrlKit.splitUrls(seed).isEmpty() ? "" : UrlKit.splitUrls(seed).get(0);
            seed = first;
        }
        if (seed.isEmpty() && !urls.isEmpty()) seed = urls.get(0);
        Intent it = new Intent(this, CaptureActivity.class);
        if (!seed.isEmpty()) it.putExtra(CaptureActivity.EXTRA_URL, seed);
        startActivityForResult(it, CaptureActivity.requestCode());
    }

    /**
     * v7.3 一键：读剪贴板 → 复用 addUrls 的猫抓链接转换与自动填头 → 直接开下。
     * 前提：剪贴板里得有猫抓的来源信息（initiator / requestHeaders），或此前已保存过【来源站】。
     * 若两者都没有，明确告诉用户去点【来源站】，不做必然 403 的盲跑。
     */
    private void oneClickFromClipboard() {
        if (running) {
            Toast.makeText(this, "正在下载中，请稍候", Toast.LENGTH_SHORT).show();
            return;
        }
        String clip = readClipboardText();
        if (TextUtils.isEmpty(clip)) {
            Toast.makeText(this,
                    "剪贴板是空的。先在猫抓里复制那条 chrome-extension://.../m3u8.html?... "
                            + "（含 initiator / requestHeaders）的链接，再点这个按钮",
                    Toast.LENGTH_LONG).show();
            return;
        }
        urlInput.setText(clip);
        addUrls();
        if (urls.isEmpty()) {
            Toast.makeText(this, "没解出可下载的视频地址，请换一条猫抓链接", Toast.LENGTH_LONG).show();
            return;
        }
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        String og = sp.getString(KEY_ORIGIN, "");
        if (TextUtils.isEmpty(og)) {
            Toast.makeText(this,
                    "已添加地址，但剪贴板里没有猫抓来源信息 → 请先点【来源站】填 "
                            + "https://c31.c31djm8.com:51222，再点「全部下载」",
                    Toast.LENGTH_LONG).show();
            return;
        }
        Toast.makeText(this, "来源站已就绪（" + og + "），开始下载", Toast.LENGTH_SHORT).show();
        startDownload();
    }

    /**
     * v6.9：粘贴智能归一化。
     * ① 猫抓扩展的 chrome-extension://.../m3u8.html?... 自动换成真实播放列表地址；
     * ② 扩展页里带的 origin / referer 自动写进「高级：请求头」（不覆盖用户手填值）；
     * ③ _key 密钥地址直接跳过并提示，不再混进下载队列。
     */
    private void addUrls() {
        if (running) {
            Toast.makeText(this, "正在下载中，不能添加", Toast.LENGTH_SHORT).show();
            return;
        }
        String text = urlInput.getText().toString();
        CatLinkKit.Batch nb = CatLinkKit.normalize(text);
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        SharedPreferences.Editor ed = sp.edit();
        boolean filled = false;
        // v7.1：即使没粘完整 chrome-extension 行，只要片段里有 initiator / requestHeaders，
        // 也把来源站提出来自动填头（纯文本识别，不误伤只粘 m3u8 地址的情况）。
        String autoSite = CatLinkKit.catSourceRootFrom(text);
        String originToUse = nb.origin != null ? nb.origin : autoSite;
        if (originToUse != null && TextUtils.isEmpty(sp.getString(KEY_ORIGIN, ""))) {
            ed.putString(KEY_ORIGIN, originToUse); filled = true;
        }
        String ref = nb.referer;
        if (ref == null && originToUse != null) ref = originToUse + "/";
        if (ref != null && TextUtils.isEmpty(sp.getString(KEY_REFERER, ""))) {
            ed.putString(KEY_REFERER, ref); filled = true;
        }
        if (filled) { ed.apply(); refreshHeaderSummary(); }

        List<String> batch = UrlKit.splitUrls(nb.text);
        if (batch.isEmpty()) {
            String msg = nb.converted > 0
                    ? "猫抓扩展链接里没解出视频地址，请把 url= 后面的真实 m3u8 地址粘进来"
                    : "没找到合法网址，应以 http:// 或 https:// 开头";
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show();
            return;
        }
        int added = 0, skippedKey = 0;
        for (String u : batch) {
            if (CatLinkKit.isKeyUrl(u)) { skippedKey++; continue; }
            if (urls.contains(u)) continue; // 列表内去重
            urls.add(u);
            addRow(urls.size() - 1, "待下载");
            added++;
        }
        urlInput.setText("");
        StringBuilder tail = new StringBuilder();
        if (nb.converted > 0) tail.append("，已转换 ").append(nb.converted).append(" 条猫抓链接");
        if (filled) tail.append("，已自动填入 Origin/Referer");
        if (skippedKey > 0) tail.append("，忽略 ").append(skippedKey).append(" 条密钥地址（APP 会自动取）");
        String diagTail = "";
        if (added > 0) {
            String hint = CatLinkKit.signatureHint(urls.get(urls.size() - 1));
            if (hint != null && hint.contains("很可能已过期")) diagTail = "\n⚠ " + hint;
            else if (TextUtils.isEmpty(sp.getString(KEY_ORIGIN, "")))
                diagTail = "\n若报 403，点【来源站】填入播放页的站点根地址";
        }
        Toast.makeText(this, "已添加 " + added + " 条，共 " + urls.size() + " 条" + tail + diagTail,
                Toast.LENGTH_LONG).show();
    }

    /** 列表加一张卡片：网址行 / 状态独占行 / 按钮行。状态独占一行，不再被按钮挤成竖排。 */
    private void addRow(int index, String status) {
        if (emptyHint != null && emptyHint.getParent() != null) {
            ((ViewGroup) emptyHint.getParent()).removeView(emptyHint);
        }

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(dp(8));
        bg.setColor(0xFFF7F9FC);
        bg.setStroke(1, 0xFFE3E8EF);
        card.setBackground(bg);
        card.setPadding(dp(10), dp(8), dp(10), dp(8));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardLp.setMargins(0, 0, 0, dp(8));
        card.setLayoutParams(cardLp);

        // 第一行：序号 + 网址（单行省略）
        TextView label = new TextView(this);
        label.setText((index + 1) + ". " + urlSummary(urls.get(index)));
        label.setTextSize(14);
        label.setTextColor(0xFF222222);
        label.setMaxLines(1);
        label.setEllipsize(android.text.TextUtils.TruncateAt.END);
        card.addView(label, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // 第二行：状态独占整行、左对齐、横向显示（最多两行）
        TextView st = new TextView(this);
        st.setText(status);
        st.setTextSize(13);
        st.setTextColor(0xFF2E7D32);
        st.setMaxLines(2);
        st.setEllipsize(android.text.TextUtils.TruncateAt.END);
        st.setPadding(0, dp(4), 0, dp(4));
        card.addView(st, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // 第三行：操作按钮，右对齐
        LinearLayout btnLine = new LinearLayout(this);
        btnLine.setOrientation(LinearLayout.HORIZONTAL);
        btnLine.setGravity(Gravity.END);
        Button action = smallButton("暂停", 0xFF1976D2, 0xFFFFFFFF);
        Button del = smallButton("删除", 0xFFFDECEC, 0xFFC62828);
        btnLine.addView(action, btnLp(0));
        btnLine.addView(del, btnLp(dp(6)));
        card.addView(btnLine, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        listBox.addView(card);

        while (rowStatusViews.size() <= index) {
            rowStatusViews.add(null); rowActionViews.add(null);
            rowDeleteViews.add(null);
        }
        rowStatusViews.set(index, st);
        rowActionViews.set(index, action);
        rowDeleteViews.set(index, del);

        final int idx = index;
        del.setOnClickListener(v -> removeRow(idx));
        action.setOnClickListener(v -> togglePause(idx));
    }

    /** 列表卡片里的小号圆角按钮。 */
    private Button smallButton(String text, int bg, int fg) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(11);
        b.setTextColor(fg);
        b.setAllCaps(false);
        b.setMinimumHeight(0);
        b.setMinimumWidth(0);
        GradientDrawable gd = new GradientDrawable();
        gd.setCornerRadius(dp(6));
        gd.setColor(bg);
        b.setBackground(gd);
        b.setPadding(dp(9), dp(3), dp(9), dp(3));
        return b;
    }

    /** 卡片内按钮的布局参数（左边距可指定）。 */
    private LinearLayout.LayoutParams btnLp(int leftMargin) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(leftMargin, 0, 0, 0);
        return lp;
    }

    /** 行内暂停/继续：下载中暂停，暂停后继续（续传）。 */
    private void togglePause(int index) {
        if (index < 0 || index >= urls.size()) return;
        if (!running) {
            Toast.makeText(this, "请先点「全部下载」", Toast.LENGTH_SHORT).show();
            return;
        }
        Intent it = new Intent(this, DownloadService.class);
        if (paused[index]) {
            it.setAction(DownloadService.ACTION_RESUME);
            paused[index] = false;
            setRowStatus(index, "排队中…（续传）");
        } else {
            it.setAction(DownloadService.ACTION_PAUSE);
            paused[index] = true;
            setRowStatus(index, "已暂停（续传中）");
        }
        it.putExtra(DownloadService.EXTRA_INDEX, index);
        startService(it);
        refreshRowAction(index);
    }

    private void refreshRowAction(int index) {
        if (index < 0 || index >= rowActionViews.size()) return;
        Button b = rowActionViews.get(index);
        if (b != null) b.setText(paused[index] ? "继续" : "暂停");
    }

    private void removeRow(int index) {
        if (running) {
            Toast.makeText(this, "下载中请用行内「暂停/继续」停止后再删除", Toast.LENGTH_SHORT).show();
            return;
        }
        if (index < 0 || index >= urls.size()) return;
        urls.remove(index);
        if (index < rowStatusViews.size()) rowStatusViews.remove(index);
        if (index < rowActionViews.size()) rowActionViews.remove(index);
        if (index < rowDeleteViews.size()) rowDeleteViews.remove(index);
        rebuildList();
        Toast.makeText(this, "已删除，共 " + urls.size() + " 条", Toast.LENGTH_SHORT).show();
    }

    private void rebuildList() {
        listBox.removeAllViews();
        rowStatusViews.clear();
        rowActionViews.clear();
        rowDeleteViews.clear();
        if (urls.isEmpty()) {
            listBox.addView(emptyHint);
            return;
        }
        for (int i = 0; i < urls.size(); i++) addRow(i, "待下载");
    }

    private static String urlSummary(String url) {
        if (url.length() <= 46) return url;
        return url.substring(0, 20) + "…" + url.substring(url.length() - 22);
    }

    private void setRowStatus(int index, String status) {
        if (index < 0 || index >= rowStatusViews.size()) return;
        TextView tv = rowStatusViews.get(index);
        if (tv != null && !TextUtils.isEmpty(status)) {
            tv.setText(status.length() > 72 ? status.substring(0, 72) + "…" : status);
            if (status.startsWith("失败")) tv.setTextColor(0xFFC62828);
            else if (status.startsWith("完成")) tv.setTextColor(0xFF2E7D32);
            else tv.setTextColor(0xFF666666);
        }
    }

    private int countFinished() {
        int n = 0;
        for (int i = 0; i < rowStatusViews.size(); i++) {
            TextView tv = rowStatusViews.get(i);
            if (tv == null) continue;
            String s = tv.getText().toString();
            if (s.startsWith("完成") || s.startsWith("失败") || s.startsWith("已取消") || s.startsWith("已暂停")) n++;
        }
        return n;
    }

    private void clearList() {
        if (running) {
            Toast.makeText(this, "下载中不能清空", Toast.LENGTH_SHORT).show();
            return;
        }
        urls.clear();
        rowStatusViews.clear();
        rowActionViews.clear();
        rowDeleteViews.clear();
        rebuildList();
        progressBar.setProgress(0);
        statusText.setText("就绪");
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .remove(KEY_BATCH_URLS).remove(KEY_BATCH_DONE).remove(KEY_BATCH_SUMMARY).apply();
        Toast.makeText(this, "已清空", Toast.LENGTH_SHORT).show();
    }

    private void startDownload() {
        if (running) {
            Toast.makeText(this, "正在下载中，请稍候", Toast.LENGTH_SHORT).show();
            return;
        }
        if (urls.isEmpty()) {
            Toast.makeText(this, "请先添加至少一个网址", Toast.LENGTH_SHORT).show();
            return;
        }
        // v4.9：首次下载时提示加电池白名单（锁屏/切后台不被冻结），用长按"后台保活设置"可直达
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.M) {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName())) {
                Toast.makeText(this, "提示：点「后台保活设置」加白名单，锁屏后下载更稳定", Toast.LENGTH_LONG).show();
            }
        }
        SharedPreferences.Editor ce = getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit();
        for (int i = 0; i < 256; i++) {
            ce.remove(KEY_TASK_STATUS + i).remove(KEY_TASK_RC + i);
            paused[i] = false;
        }
        ce.apply();

        running = true;
        setRunningUI(true);
        statusText.setText("开始下载，共 " + urls.size() + " 个…");
        progressBar.setMax(urls.size());
        progressBar.setProgress(0);
        for (int i = 0; i < urls.size(); i++) setRowStatus(i, "排队中…");

        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        Intent it = new Intent(this, DownloadService.class);
        it.setAction(DownloadService.ACTION_START);
        it.putStringArrayListExtra(DownloadService.EXTRA_URLS, new ArrayList<>(urls));
        it.putExtra(DownloadService.EXTRA_TREE_URI, treeUriStr);
        it.putExtra(DownloadService.EXTRA_FORMAT, format);
        it.putExtra(DownloadService.EXTRA_SPEED, speed);
        it.putExtra(DownloadService.EXTRA_PARALLEL, SpeedKit.parallelVideos(sp.getInt(KEY_PARALLEL, SpeedKit.PARALLEL_TWO)));
        it.putExtra(DownloadService.EXTRA_UA, sp.getString(KEY_UA, ""));
        it.putExtra(DownloadService.EXTRA_REFERER, sp.getString(KEY_REFERER, ""));
        it.putExtra(DownloadService.EXTRA_COOKIE, sp.getString(KEY_COOKIE, ""));
        it.putExtra(DownloadService.EXTRA_ORIGIN, sp.getString(KEY_ORIGIN, ""));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(it);
        else startService(it);
    }

    private void setRunningUI(boolean isRunning) {
        urlInput.setEnabled(!isRunning);
        addButton.setEnabled(!isRunning);
        downloadButton.setEnabled(!isRunning);
        clearButton.setEnabled(!isRunning);
        pickDirButton.setEnabled(!isRunning);
        resetDirButton.setEnabled(!isRunning);
        formatGroup.setEnabled(!isRunning);
        formatMp4.setEnabled(!isRunning);
        formatTs.setEnabled(!isRunning);
        speedSpinner.setEnabled(!isRunning);
        parallelSpinner.setEnabled(!isRunning);
        for (int i = 0; i < rowDeleteViews.size(); i++) {
            if (rowDeleteViews.get(i) != null) rowDeleteViews.get(i).setEnabled(!isRunning);
        }
        refreshAllRowActions();
    }

    private void refreshAllRowActions() {
        for (int i = 0; i < rowActionViews.size(); i++) {
            Button b = rowActionViews.get(i);
            if (b != null) b.setEnabled(running);
        }
    }

    private void restoreFormat() {
        format = FormatKit.normalize(getSharedPreferences(PREF_NAME, MODE_PRIVATE).getString(KEY_FORMAT, FormatKit.MP4));
        if (FormatKit.TS.equals(format)) formatTs.setChecked(true); else formatMp4.setChecked(true);
    }

    private void restoreSpeed() {
        speed = SpeedKit.normalize(getSharedPreferences(PREF_NAME, MODE_PRIVATE).getString(KEY_SPEED, SpeedKit.FAST));
        if (SpeedKit.STANDARD.equals(speed)) speedSpinner.setSelection(0);
        else if (SpeedKit.TURBO.equals(speed)) speedSpinner.setSelection(2);
        else if (SpeedKit.INSANE.equals(speed)) speedSpinner.setSelection(3);
        else if (SpeedKit.ULTRA.equals(speed)) speedSpinner.setSelection(4);
        else speedSpinner.setSelection(1);
    }

    private void restoreParallel() {
        int pv = SpeedKit.parallelVideos(getSharedPreferences(PREF_NAME, MODE_PRIVATE)
                .getInt(KEY_PARALLEL, SpeedKit.PARALLEL_TWO));
        parallelSpinner.setSelection(pv == SpeedKit.PARALLEL_ONE ? 0 : (pv == SpeedKit.PARALLEL_FOUR ? 2 : 1));
    }

    private void refreshSaveLocationLabel() {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        treeUriStr = sp.getString(KEY_TREE_URI, null);
        String name = sp.getString(KEY_TREE_NAME, null);
        if (TextUtils.isEmpty(treeUriStr)) {
            saveLocationName = "手机「下载」目录";
            saveLocationText.setText("保存位置：" + saveLocationName + "（默认）");
        } else {
            saveLocationName = TextUtils.isEmpty(name) ? "已选文件夹" : name;
            saveLocationText.setText("保存位置：" + saveLocationName);
        }
    }

    private void openFolderPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(intent, REQ_PICK_DIR);
        } catch (Exception e) {
            Toast.makeText(this, "打不开文件夹选择器，请确认手机装有文件管理应用", Toast.LENGTH_LONG).show();
        }
    }

    private void resetFolder() {
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit().remove(KEY_TREE_URI).remove(KEY_TREE_NAME).apply();
        treeUriStr = null;
        refreshSaveLocationLabel();
        Toast.makeText(this, "已恢复默认：" + saveLocationName, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        // v6.6：网页抓址页挑中的视频地址回填到输入框
        if (requestCode == CaptureActivity.requestCode() && resultCode == RESULT_OK && data != null) {
            String u = data.getStringExtra(CaptureActivity.EXTRA_RESULT_URL);
            if (!TextUtils.isEmpty(u)) {
                // v6.7：同步可见浏览器会话的 Cookie / Referer 到下载引擎，
                // 避免「抓到地址但仍 403」——WebView 与 HttpURLConnection 默认不共享 Cookie。
                SharedPreferences.Editor ed = getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit();
                String ck = data.getStringExtra(CaptureActivity.EXTRA_RESULT_COOKIE);
                String ref = data.getStringExtra(CaptureActivity.EXTRA_RESULT_REFERER);
                String og = data.getStringExtra(CaptureActivity.EXTRA_RESULT_ORIGIN);
                boolean synced = false;
                if (!TextUtils.isEmpty(ck)) { ed.putString(KEY_COOKIE, ck); synced = true; }
                if (!TextUtils.isEmpty(ref)) ed.putString(KEY_REFERER, ref);
                if (!TextUtils.isEmpty(og)) ed.putString(KEY_ORIGIN, og);
                ed.apply();
                refreshHeaderSummary();
                urlInput.setText(u);
                boolean auto = data.getBooleanExtra(CaptureActivity.EXTRA_AUTO_START, false);
                if (auto) {
                    statusText.setText(synced ? "已同步浏览器会话 Cookie，正在开始下载…"
                                              : "已回填地址，正在开始下载…");
                    addUrls();
                    startDownload();
                } else {
                    statusText.setText(synced ? "已回填地址并同步浏览器会话 Cookie，点「添加」→「全部下载」"
                                              : "已回填抓到的视频地址，点「添加」→「全部下载」即可");
                    Toast.makeText(this, "已回填抓到的视频地址", Toast.LENGTH_LONG).show();
                }
            }
            return;
        }
        if (requestCode != REQ_PICK_DIR || resultCode != RESULT_OK || data == null) return;
        Uri treeUri = data.getData();
        if (treeUri == null) return;
        try {
            getContentResolver().takePersistableUriPermission(treeUri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        } catch (Exception e) {
            Toast.makeText(this, "无法记住这个文件夹，换个位置试试", Toast.LENGTH_LONG).show();
            return;
        }
        String name = displayNameOf(treeUri);
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .putString(KEY_TREE_URI, treeUri.toString()).putString(KEY_TREE_NAME, name).apply();
        refreshSaveLocationLabel();
        Toast.makeText(this, "保存位置已设为：" + name, Toast.LENGTH_SHORT).show();
    }

    private String displayNameOf(Uri treeUri) {
        try {
            String docId = DocumentsContract.getTreeDocumentId(treeUri);
            if (!TextUtils.isEmpty(docId)) {
                int colon = docId.indexOf(':');
                String tail = colon >= 0 ? docId.substring(colon + 1) : docId;
                if (!TextUtils.isEmpty(tail)) {
                    int slash = tail.lastIndexOf('/');
                    return slash >= 0 ? tail.substring(slash + 1) : tail;
                }
            }
        } catch (Exception ignored) { }
        String last = treeUri.getLastPathSegment();
        return TextUtils.isEmpty(last) ? "已选文件夹" : last;
    }

    /** 高级：自定义 Cookie / Referer / UA 对话框（代码搭 UI，零依赖）。 */
    private void openHeaderDialog() {
        if (running) {
            Toast.makeText(this, "下载中不能改请求头", Toast.LENGTH_SHORT).show();
            return;
        }
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int p = dp(4);
        box.setPadding(p, p, p, p);

        box.addView(label("Cookie（需要登录的视频填，留空即可）"));
        final EditText cookie = new EditText(this);
        cookie.setHint("例如 PHPSESSID=xxx; token=yyy");
        cookie.setText(sp.getString(KEY_COOKIE, ""));
        box.addView(cookie);

        box.addView(label("Referer（防盗链来源，留空自动用页面地址）"));
        final EditText referer = new EditText(this);
        referer.setHint("例如 https://www.site.com/");
        referer.setText(sp.getString(KEY_REFERER, ""));
        box.addView(referer);

        box.addView(label("Origin（跨站防盗链，如 https://站点.com:51222）"));
        final EditText origin = new EditText(this);
        origin.setHint("留空则不发送 Origin 头");
        origin.setText(sp.getString(KEY_ORIGIN, ""));
        box.addView(origin);

        box.addView(label("User-Agent（留空用内置移动端 UA）"));
        final EditText ua = new EditText(this);
        ua.setHint("留空即可");
        ua.setText(sp.getString(KEY_UA, ""));
        box.addView(ua);

        new android.app.AlertDialog.Builder(this)
                .setTitle("高级：自定义请求头")
                .setView(box)
                .setPositiveButton("保存", (d, w) -> {
                    sp.edit().putString(KEY_COOKIE, cookie.getText().toString().trim())
                            .putString(KEY_REFERER, referer.getText().toString().trim())
                            .putString(KEY_UA, ua.getText().toString().trim())
                            .putString(KEY_ORIGIN, origin.getText().toString().trim()).apply();
                    refreshHeaderSummary();
                    Toast.makeText(this, "请求头已保存", Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    /**
     * v7.1：来源站一键填写。用户只需粘一个站点根地址（猫抓 initiator / requestHeaders.origin 里那个），
     * APP 自动拆成 Origin 与 Referer 两个头，并写进日志供下次核对。
     */
    private void openOriginDialog() {
        if (running) {
            Toast.makeText(this, "下载中不能改请求头", Toast.LENGTH_SHORT).show();
            return;
        }
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        String cur = sp.getString(KEY_ORIGIN, "");
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int p = dp(4);
        box.setPadding(p, p, p, p);
        box.addView(label("粘贴猫抓 initiator / requestHeaders.origin 里的站点根地址"));
        box.addView(label("（形如 https://站点.com:51222 ，就是发起播放的那个页面域名）"));
        final EditText et = new EditText(this);
        et.setHint("https://站点.com:51222");
        et.setText(cur);
        et.setSingleLine(true);
        box.addView(et);
        TextView tip = new TextView(this);
        tip.setText("会自动写入：Origin = 该地址，Referer = 该地址 + \"/\"\n"
                + "也可点「从剪贴板识别」自动抓取猫抓片段里的来源站。");
        tip.setTextSize(12);
        tip.setTextColor(0xFF777777);
        box.addView(tip);
        new android.app.AlertDialog.Builder(this)
                .setTitle("来源站（跨站防盗链）")
                .setView(box)
                .setNeutralButton("从剪贴板识别", (d, w) -> {
                    String clip = readClipboardText();
                    String site = CatLinkKit.catSourceRootFrom(clip);
                    if (site == null) {
                        Toast.makeText(this,
                                "剪贴板里没有猫抓的来源信息。请先复制猫抓那条含 initiator / requestHeaders 的扩展链接，"
                                        + "或直接手填播放页的站点根地址（形如 https://站点.com:51222）",
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    acceptSiteRoot(site);
                })
                .setPositiveButton("保存", (d, w) -> {
                    String site = CatLinkKit.originOf(et.getText().toString().trim());
                    if (site == null) {
                        Toast.makeText(this, "请填完整的 https:// 站点地址", Toast.LENGTH_LONG).show();
                        return;
                    }
                    acceptSiteRoot(site);
                })
                .setNegativeButton("取消", null)
                .show();
    }

    /**
     * v7.2 防呆：若用户填的来源站和列表/输入框里的播放链接同域，说明填成了 CDN 自己，
     * 这跟没填一样过不了跨站校验。此时明确拒绝并给出正确方向，不再悄悄保存。
     */
    private void acceptSiteRoot(String site) {
        String sample = null;
        if (!urls.isEmpty()) sample = urls.get(0);
        if (TextUtils.isEmpty(sample)) sample = urlInput.getText().toString();
        String mediaSite = CatLinkKit.originOf(sample);
        if (CatLinkKit.sameSite(site, mediaSite)) {
            Toast.makeText(this,
                    "⚠ 这填的是播放列表自己的 CDN 域名（" + site + "），跨站校验不会通过。\n"
                            + "应填发起播放的那个页面域名，例如猫抓 initiator / requestHeaders.origin 里的 "
                            + "https://站点.com:51222",
                    Toast.LENGTH_LONG).show();
            return;
        }
        saveSiteRoot(site);
    }

    private void saveSiteRoot(String site) {
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .putString(KEY_ORIGIN, site)
                .putString(KEY_REFERER, site + "/").apply();
        refreshHeaderSummary();
        Toast.makeText(this, "已填 Origin=" + site + "\nReferer=" + site + "/", Toast.LENGTH_LONG).show();
    }

    /** 读系统剪贴板纯文本，失败返回空串（不申请额外权限）。 */
    private String readClipboardText() {
        try {
            android.content.ClipboardManager cm =
                    (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            if (cm == null || cm.getPrimaryClip() == null || cm.getPrimaryClip().getItemCount() == 0) return "";
            CharSequence cs = cm.getPrimaryClip().getItemAt(0).getText();
            return cs == null ? "" : cs.toString();
        } catch (Throwable e) { return ""; }
    }

    private TextView label(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextSize(13);
        tv.setTextColor(0xFF444444);
        tv.setPadding(0, dp(8), 0, dp(2));
        return tv;
    }

    private void clearHeaders() {
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .remove(KEY_COOKIE).remove(KEY_REFERER).remove(KEY_UA).remove(KEY_ORIGIN).apply();
        refreshHeaderSummary();
        Toast.makeText(this, "已清空请求头（长按可清空）", Toast.LENGTH_SHORT).show();
    }

    private void refreshHeaderSummary() {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        boolean has = !TextUtils.isEmpty(sp.getString(KEY_COOKIE, ""))
                || !TextUtils.isEmpty(sp.getString(KEY_REFERER, ""))
                || !TextUtils.isEmpty(sp.getString(KEY_UA, ""))
                || !TextUtils.isEmpty(sp.getString(KEY_ORIGIN, ""));
        headerSummaryText.setText(has ? "请求头：已自定义（长按「高级」清空）" : "请求头：默认（点「高级」可填 Cookie/Referer/Origin/UA）");
    }

    /** 导出错误日志：把 cache 目录下的失败日志通过系统分享面板发送。 */
    private void exportLogs() {
        File[] logs = LogKit.allLogs(getCacheDir());
        if (logs == null || logs.length == 0) {
            Toast.makeText(this, "没有可导出的错误日志（只有失败的任务才会留日志）", Toast.LENGTH_LONG).show();
            return;
        }
        String text = LogKit.dump(logs) + headerSnapshot();
        Intent it = new Intent(Intent.ACTION_SEND);
        it.setType("text/plain");
        it.putExtra(Intent.EXTRA_SUBJECT, "一键视频下载 错误日志");
        it.putExtra(Intent.EXTRA_TEXT, text);
        try {
            startActivity(Intent.createChooser(it, "导出错误日志"));
        } catch (Exception e) {
            Toast.makeText(this, "没有可分享的应用", Toast.LENGTH_SHORT).show();
        }
    }

    /** v7.0：导出日志末尾附上当前请求头配置，便于一眼判断 403 是不是没带来源头。 */
    private String headerSnapshot() {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        String ref = sp.getString(KEY_REFERER, "");
        String og = sp.getString(KEY_ORIGIN, "");
        String ck = sp.getString(KEY_COOKIE, "");
        String ua = sp.getString(KEY_UA, "");
        return "\n==== 当前请求头配置（APP 版本 7.6）====\n"
                + "Referer: " + (TextUtils.isEmpty(ref) ? "(空，默认退回页面地址)" : ref) + "\n"
                + "Origin : " + (TextUtils.isEmpty(og) ? "(空，不发 Origin)" : og) + "\n"
                + "Cookie : " + (TextUtils.isEmpty(ck) ? "(空，自动收集)" : "已填 " + ck.length() + " 字符") + "\n"
                + "UA     : " + (TextUtils.isEmpty(ua) ? "(内置)" : ua) + "\n"
                + "提示：跨站 HLS 被 403 且 Origin 为空时，点主界面【来源站】填入猫抓 initiator / requestHeaders.origin 的站点根地址即可。\n";
    }

    private void requestPermissionsIfNeeded() {
        List<String> need = new ArrayList<>();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            need.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.P
                && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            need.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
        }
        if (!need.isEmpty()) requestPermissions(need.toArray(new String[0]), REQ_PERMISSIONS);
    }

    private void restoreBatchIfNeeded() {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        String saved = sp.getString(KEY_BATCH_URLS, "");
        if (TextUtils.isEmpty(saved)) return;
        List<String> batch = new ArrayList<>();
        for (String u : saved.split(Pattern.quote(SEP))) if (!TextUtils.isEmpty(u)) batch.add(u);
        if (batch.isEmpty()) return;
        if (urls.isEmpty()) { urls.addAll(batch); rebuildList(); }

        boolean anyDone = false;
        for (int i = 0; i < urls.size(); i++) {
            String st = sp.getString(KEY_TASK_STATUS + i, null);
            if (!TextUtils.isEmpty(st)) {
                setRowStatus(i, st);
                if (st.startsWith("已暂停")) paused[i] = true;
                anyDone = true;
            }
        }
        if (anyDone) {
            int fin = countFinished();
            progressBar.setMax(Math.max(urls.size(), 1));
            progressBar.setProgress(fin);
        }
        boolean batchDone = sp.getBoolean(KEY_BATCH_DONE, false);
        boolean batchActive = sp.getBoolean(KEY_BATCH_ACTIVE, false);
        if (batchDone) {
            running = false;
            setRunningUI(false);
            statusText.setText(sp.getString(KEY_BATCH_SUMMARY, "全部完成"));
        } else if (batchActive || anyDone || running) {
            running = true;
            setRunningUI(true);
            // v4.9：进程被杀后服务也已死——必须真正拉起服务续传，而不是只把 UI 变成"进行中"的假进度。
            // 若服务仍在运行（只是 Activity 重建）则不重复启动；否则从快照恢复未完成任务。
            if (!isDownloadServiceRunning() && android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
                Intent it = new Intent(this, DownloadService.class);
                it.setAction(DownloadService.ACTION_RESTORE);
                startForegroundService(it);
                statusText.setText("正在恢复中断的下载，已完成段自动续传…");
            } else if (!isDownloadServiceRunning()) {
                Intent it = new Intent(this, DownloadService.class);
                it.setAction(DownloadService.ACTION_RESTORE);
                startService(it);
                statusText.setText("正在恢复中断的下载，已完成段自动续传…");
            } else {
                statusText.setText("下载进行中，共 " + urls.size() + " 个…");
            }
        }
    }

    /** v4.9：一键引导用户把本应用加入电池优化白名单，减少国产 ROM（荣耀/MagicOS）冻结后台。 */
    private void openBatteryWhitelistSettings() {
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.M) {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null && pm.isIgnoringBatteryOptimizations(getPackageName())) {
                Toast.makeText(this, "本应用已在电池优化白名单中，后台下载不会被冻结", Toast.LENGTH_SHORT).show();
                return;
            }
            try {
                // 优先直接弹授权框（需 REQUEST_IGNORE_BATTERY_OPTIMIZATIONS 权限，Manifest 已声明）
                Intent intent = new Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
                intent.setData(android.net.Uri.parse("package:" + getPackageName()));
                startActivity(intent);
                return;
            } catch (Exception ignored) { }
        }
        // 退回应用详情页（用户手动找"电池/后台"设置）
        try {
            Intent intent = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            intent.setData(android.net.Uri.parse("package:" + getPackageName()));
            startActivity(intent);
        } catch (Exception e) {
            Toast.makeText(this, "请在系统设置中把本应用加入电池优化白名单，避免后台下载被冻结", Toast.LENGTH_LONG).show();
        }
    }

    /** v4.9：判断下载服务是否仍在运行（进程被系统杀死后返回 false）。 */
    private boolean isDownloadServiceRunning() {
        android.app.ActivityManager am =
                (android.app.ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
        if (am == null) return false;
        for (android.app.ActivityManager.RunningServiceInfo info : am.getRunningServices(Integer.MAX_VALUE)) {
            if (DownloadService.class.getName().equals(info.service.getClassName())) return true;
        }
        return false;
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(DownloadService.ACTION_PROGRESS);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU)
            registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(receiver, filter);
        restoreBatchIfNeeded();
    }

    @Override
    protected void onStop() {
        try { unregisterReceiver(receiver); } catch (Exception ignored) { }
        super.onStop();
    }

    private int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density);
    }
}
