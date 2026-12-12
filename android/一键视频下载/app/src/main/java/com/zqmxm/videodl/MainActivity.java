package com.zqmxm.videodl;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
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
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/**
 * 一键视频下载的主页面（支持多条链接同时下载）。
 *
 * <p>用法：粘贴网址 → 点「添加」，可反复添加多条 → 点「全部下载」→ 等着即可。
 * 多个视频并发下载，各自存进你选的文件夹（默认手机「下载」目录）。
 * 界面全部用代码搭，不写布局 XML、不引第三方库，保证仓库 CI 一定能编过。</p>
 */
public class MainActivity extends Activity {
    private static final int REQ_PERMISSIONS = 2001;
    private static final int REQ_PICK_DIR = 2002;

    private static final String PREF_NAME = "videodl_prefs";
    private static final String KEY_TREE_URI = "save_tree_uri";
    private static final String KEY_TREE_NAME = "save_tree_name";
    // 与 DownloadService 保持一致的批次状态键
    private static final String KEY_BATCH_URLS = "batch_urls";
    private static final String KEY_BATCH_DONE = "batch_done";
    private static final String KEY_BATCH_SUMMARY = "batch_summary";
    private static final String KEY_TASK_STATUS = "task_status_";
    private static final String KEY_TASK_RC = "task_rc_";
    private static final String SEP = "\n<<<>>>\n";

    private EditText urlInput;
    private Button addButton;
    private Button downloadButton;
    private Button cancelButton;
    private Button clearButton;
    private Button pickDirButton;
    private Button resetDirButton;
    private TextView saveLocationText;
    private TextView statusText;
    private ProgressBar progressBar;
    private LinearLayout listBox;
    private TextView emptyHint;

    private final List<String> urls = new ArrayList<>();
    private final List<TextView> rowStatusViews = new ArrayList<>();
    private boolean running = false;

    /** 当前选中的文件夹 Uri 字符串；null 表示用默认「下载」目录。 */
    private String treeUriStr;
    private String saveLocationName = "手机「下载」目录";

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
                // 批次级消息（开始 / 全部完成）
                if (!TextUtils.isEmpty(status)) statusText.setText(status);
                if (batchDone) {
                    running = false;
                    setRunningUI(false);
                    if (!TextUtils.isEmpty(status)) {
                        Toast.makeText(MainActivity.this, status, Toast.LENGTH_LONG).show();
                    }
                }
                return;
            }

            // 任务级消息：更新对应行的状态
            setRowStatus(index, status);
            if (finished) {
                // 进度条显示整体完成度：已结束的任务数 / 总数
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
        tip.setText("粘贴网址 → 点「添加」，可加多条；最后点「全部下载」。多个视频会同时下载，中间不用管。");
        tip.setTextSize(13);
        tip.setTextColor(0xFF666666);
        tip.setPadding(0, dp(8), 0, dp(8));
        root.addView(tip);

        // 输入 + 添加按钮
        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        urlInput = new EditText(this);
        urlInput.setHint("粘贴视频网址或 m3u8 地址");
        urlInput.setTextSize(14);
        urlInput.setSingleLine(true);
        addButton = new Button(this);
        addButton.setText("添加");
        inputRow.addView(urlInput, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        inputRow.addView(addButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(inputRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        addButton.setOnClickListener(v -> addUrl());

        // 保存位置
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

        // 链接列表（可滚动）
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

        // 操作按钮
        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        downloadButton = new Button(this);
        downloadButton.setText("全部下载");
        cancelButton = new Button(this);
        cancelButton.setText("取消全部");
        clearButton = new Button(this);
        clearButton.setText("清空");
        btnRow.addView(downloadButton, 0);
        btnRow.addView(cancelButton, 1);
        btnRow.addView(clearButton, 2);
        root.addView(btnRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        downloadButton.setOnClickListener(v -> startDownload());
        cancelButton.setOnClickListener(v -> {
            Intent it = new Intent(this, DownloadService.class);
            it.setAction(DownloadService.ACTION_CANCEL);
            startService(it);
            statusText.setText("正在取消…");
        });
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
        requestPermissionsIfNeeded();
    }

    /** 添加一个网址到下载列表。 */
    private void addUrl() {
        if (running) {
            Toast.makeText(this, "正在下载中，不能添加", Toast.LENGTH_SHORT).show();
            return;
        }
        String url = urlInput.getText().toString().trim();
        if (TextUtils.isEmpty(url)) {
            Toast.makeText(this, "请先粘贴网址", Toast.LENGTH_SHORT).show();
            return;
        }
        if (!UrlKit.isValidHttpUrl(url)) {
            Toast.makeText(this, "网址格式不对，应以 http:// 或 https:// 开头", Toast.LENGTH_LONG).show();
            return;
        }
        urls.add(url);
        urlInput.setText("");
        addRow(urls.size() - 1, "待下载");
        Toast.makeText(this, "已添加，共 " + urls.size() + " 条", Toast.LENGTH_SHORT).show();
    }

    /** 在列表里加一行：序号 + 网址摘要 + 状态 + 删除按钮。 */
    private void addRow(int index, String status) {
        if (emptyHint != null && emptyHint.getParent() != null) {
            ((ViewGroup) emptyHint.getParent()).removeView(emptyHint);
        }
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dp(6), 0, dp(6));

        TextView label = new TextView(this);
        String show = urlSummary(urls.get(index));
        label.setText((index + 1) + ". " + show);
        label.setTextSize(13);
        label.setTextColor(0xFF222222);
        label.setMaxLines(1);
        label.setEllipsize(android.text.TextUtils.TruncateAt.END);

        TextView st = new TextView(this);
        st.setText(status);
        st.setTextSize(12);
        st.setTextColor(0xFF2E7D32);
        st.setGravity(Gravity.END);

        Button del = new Button(this);
        del.setText("删除");
        del.setTextSize(12);

        label.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        st.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        del.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        row.addView(label);
        row.addView(st);
        row.addView(del);
        listBox.addView(row);

        // 用列索引记录状态 TextView 和删除按钮
        while (rowStatusViews.size() <= index) rowStatusViews.add(null);
        rowStatusViews.set(index, st);

        final int idx = index;
        del.setOnClickListener(v -> removeRow(idx));
    }

    private void removeRow(int index) {
        if (running) {
            Toast.makeText(this, "下载中不能删除", Toast.LENGTH_SHORT).show();
            return;
        }
        if (index < 0 || index >= urls.size()) return;
        urls.remove(index);
        rowStatusViews.remove(index);
        rebuildList();
        Toast.makeText(this, "已删除，共 " + urls.size() + " 条", Toast.LENGTH_SHORT).show();
    }

    /** 重建整个列表（删除后用，保证序号连续）。 */
    private void rebuildList() {
        listBox.removeAllViews();
        if (urls.isEmpty()) {
            listBox.addView(emptyHint);
            return;
        }
        for (int i = 0; i < urls.size(); i++) {
            addRow(i, "待下载");
        }
    }

    private static String urlSummary(String url) {
        if (url.length() <= 46) return url;
        return url.substring(0, 20) + "…" + url.substring(url.length() - 22);
    }

    private void setRowStatus(int index, String status) {
        if (index < 0 || index >= rowStatusViews.size()) return;
        TextView tv = rowStatusViews.get(index);
        if (tv != null && !TextUtils.isEmpty(status)) {
            tv.setText(status.length() > 34 ? status.substring(0, 34) + "…" : status);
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
            if (s.startsWith("完成") || s.startsWith("失败") || s.startsWith("已取消")) n++;
        }
        return n;
    }

    /** 清空列表。 */
    private void clearList() {
        if (running) {
            Toast.makeText(this, "下载中不能清空", Toast.LENGTH_SHORT).show();
            return;
        }
        urls.clear();
        rowStatusViews.clear();
        rebuildList();
        progressBar.setProgress(0);
        statusText.setText("就绪");
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .remove(KEY_BATCH_URLS).remove(KEY_BATCH_DONE)
                .remove(KEY_BATCH_SUMMARY).apply();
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
        // 清理上一批的任务状态，避免恢复时串到新批次
        SharedPreferences.Editor ce = getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit();
        for (int i = 0; i < 50; i++) {
            ce.remove(KEY_TASK_STATUS + i).remove(KEY_TASK_RC + i);
        }
        ce.apply();

        running = true;
        setRunningUI(true);
        statusText.setText("开始下载，共 " + urls.size() + " 个…");
        progressBar.setMax(urls.size());
        progressBar.setProgress(0);
        for (int i = 0; i < urls.size(); i++) {
            setRowStatus(i, "排队中…");
        }

        Intent it = new Intent(this, DownloadService.class);
        it.setAction(DownloadService.ACTION_START);
        it.putStringArrayListExtra(DownloadService.EXTRA_URLS, new ArrayList<>(urls));
        it.putExtra(DownloadService.EXTRA_TREE_URI, treeUriStr);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(it);
        } else {
            startService(it);
        }
    }

    private void setRunningUI(boolean isRunning) {
        urlInput.setEnabled(!isRunning);
        addButton.setEnabled(!isRunning);
        downloadButton.setEnabled(!isRunning);
        cancelButton.setEnabled(isRunning);
        clearButton.setEnabled(!isRunning);
        pickDirButton.setEnabled(!isRunning);
        resetDirButton.setEnabled(!isRunning);
        for (int i = 0; i < listBox.getChildCount(); i++) {
            android.view.View child = listBox.getChildAt(i);
            if (child instanceof LinearLayout && ((LinearLayout) child).getChildCount() == 3) {
                ((LinearLayout) child).getChildAt(2).setEnabled(!isRunning); // 删除按钮
            }
        }
    }

    /** 刷新保存位置显示。 */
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
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(intent, REQ_PICK_DIR);
        } catch (Exception e) {
            Toast.makeText(this, "打不开文件夹选择器，请确认手机装有文件管理应用", Toast.LENGTH_LONG).show();
        }
    }

    private void resetFolder() {
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .remove(KEY_TREE_URI).remove(KEY_TREE_NAME).apply();
        treeUriStr = null;
        refreshSaveLocationLabel();
        Toast.makeText(this, "已恢复默认：" + saveLocationName, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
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
                .putString(KEY_TREE_URI, treeUri.toString())
                .putString(KEY_TREE_NAME, name).apply();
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

    private void requestPermissionsIfNeeded() {
        List<String> need = new ArrayList<>();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            need.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.P
                && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED) {
            need.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
        }
        if (!need.isEmpty()) {
            requestPermissions(need.toArray(new String[0]), REQ_PERMISSIONS);
        }
    }

    /** 回到前台：恢复批次状态（列表、每行结果、整体完成状态），解决后台错过广播。 */
    private void restoreBatchIfNeeded() {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        String saved = sp.getString(KEY_BATCH_URLS, "");
        if (TextUtils.isEmpty(saved)) return;

        List<String> batch = new ArrayList<>();
        for (String u : saved.split(Pattern.quote(SEP))) {
            if (!TextUtils.isEmpty(u)) batch.add(u);
        }
        if (batch.isEmpty()) return;

        // 若当前列表为空，用持久化的批次填充（进程被杀后重建）
        if (urls.isEmpty()) {
            urls.addAll(batch);
            rebuildList();
        }

        boolean anyDone = false;
        for (int i = 0; i < urls.size(); i++) {
            String st = sp.getString(KEY_TASK_STATUS + i, null);
            if (!TextUtils.isEmpty(st)) {
                setRowStatus(i, st);
                anyDone = true;
            }
        }
        if (anyDone) {
            int fin = countFinished();
            progressBar.setMax(Math.max(urls.size(), 1));
            progressBar.setProgress(fin);
        }

        boolean batchDone = sp.getBoolean(KEY_BATCH_DONE, false);
        if (batchDone) {
            running = false;
            setRunningUI(false);
            String summary = sp.getString(KEY_BATCH_SUMMARY, "全部完成");
            statusText.setText(summary);
        } else if (anyDone || running) {
            // 批次还在进行：界面回到“下载中”状态（服务仍在跑）
            running = true;
            setRunningUI(true);
            statusText.setText("下载进行中，共 " + urls.size() + " 个…");
        }
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(DownloadService.ACTION_PROGRESS);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(receiver, filter);
        }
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
