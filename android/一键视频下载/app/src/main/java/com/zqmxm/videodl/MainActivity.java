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

/**
 * 一键视频下载的主页面。
 *
 * <p>用法：把网址粘进来 → 点「一键下载」→ 等着即可，视频自动存进你选的文件夹
 * （默认手机「下载」目录）。界面全部用代码搭，不写布局 XML、不引第三方库，
 * 保证仓库 CI 一定能编过。</p>
 */
public class MainActivity extends Activity {
    private static final int REQ_PERMISSIONS = 2001;
    private static final int REQ_PICK_DIR = 2002;

    private static final String PREF_NAME = "videodl_prefs";
    private static final String KEY_TREE_URI = "save_tree_uri";
    private static final String KEY_TREE_NAME = "save_tree_name";

    private EditText urlInput;
    private Button downloadButton;
    private Button cancelButton;
    private Button pickDirButton;
    private Button resetDirButton;
    private TextView saveLocationText;
    private TextView statusText;
    private ProgressBar progressBar;
    private TextView logText;
    private boolean running = false;
    /** 已经处理过的完成事件时间，用于去重（避免前台广播和后台恢复各弹一次提示）。 */
    private long handledFinishTime = 0;

    /** 当前选中的文件夹 Uri 字符串；null 表示用默认「下载」目录。 */
    private String treeUriStr;
    /** 当前保存位置的显示名，用于完成提示。 */
    private String saveLocationName = "手机「下载」目录";

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (!DownloadService.ACTION_PROGRESS.equals(intent.getAction())) return;
            String status = intent.getStringExtra(DownloadService.EXTRA_STATUS);
            int done = intent.getIntExtra(DownloadService.EXTRA_DONE, 0);
            int total = intent.getIntExtra(DownloadService.EXTRA_TOTAL, 0);
            boolean finished = intent.getBooleanExtra(DownloadService.EXTRA_FINISHED, false);
            String result = intent.getStringExtra(DownloadService.EXTRA_RESULT);
            String error = intent.getStringExtra(DownloadService.EXTRA_ERROR);

            if (!TextUtils.isEmpty(status)) appendLog(status);
            if (total > 0) {
                progressBar.setMax(total);
                progressBar.setProgress(done);
            }
            if (finished) {
                // 广播到达：同步去重时间戳，避免随后 onStart 恢复时重复弹提示
                android.content.SharedPreferences sp =
                        getSharedPreferences(DownloadService.STATE_PREFS, MODE_PRIVATE);
                handledFinishTime = sp.getLong(DownloadService.KEY_FINISH_TIME, handledFinishTime);
                applyFinish(error, result, saveLocationName);
            }
        }
    };

    /** 把界面切换到"下载结束"状态；广播和后台恢复都走这里。 */
    private void applyFinish(String error, String result, String location) {
        running = false;
        setRunningUI(false);
        if (error != null) {
            statusText.setText("失败：" + error);
            appendLog("失败：" + error);
            Toast.makeText(this, "下载失败：" + error, Toast.LENGTH_LONG).show();
        } else if (result != null) {
            statusText.setText("完成，视频已存到：" + location);
            appendLog("完成：已保存到" + location);
            Toast.makeText(this, "完成，已保存到：" + location, Toast.LENGTH_LONG).show();
        }
    }

    /**
     * 从持久化记录恢复完成状态。
     * 场景：下载完成时 APP 在后台，接收器已注销、广播丢失；回到前台时靠这里把界面纠正过来。
     */
    private void restoreFinishIfNeeded() {
        android.content.SharedPreferences sp =
                getSharedPreferences(DownloadService.STATE_PREFS, MODE_PRIVATE);
        long finishTime = sp.getLong(DownloadService.KEY_FINISH_TIME, 0);
        if (finishTime == 0 || finishTime <= handledFinishTime) return;
        handledFinishTime = finishTime;
        boolean ok = sp.getBoolean(DownloadService.KEY_FINISH_OK, false);
        String result = sp.getString(DownloadService.KEY_FINISH_RESULT, null);
        String error = sp.getString(DownloadService.KEY_FINISH_ERROR, null);
        String location = sp.getString(DownloadService.KEY_FINISH_RESULT_LOCATION, saveLocationName);
        if (ok) {
            applyFinish(null, result != null ? result : "ok", location);
        } else {
            applyFinish(error != null ? error : "下载失败", null, location);
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("一键视频下载");

        int pad = dp(20);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFFF5F5F5);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("一键视频下载");
        title.setTextSize(22);
        title.setTextColor(0xFF222222);
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, 0, 0, dp(10));
        root.addView(title);

        TextView tip = new TextView(this);
        tip.setText("粘贴网址（视频网页或 .m3u8 地址），点一键下载。\n"
                + "自动抓取视频 → 下载全部分段 → 合成完整视频 → 存到你选的文件夹，全程不用管。");
        tip.setTextSize(14);
        tip.setTextColor(0xFF555555);
        tip.setPadding(0, 0, 0, dp(12));
        root.addView(tip);

        urlInput = new EditText(this);
        urlInput.setHint("在这里粘贴网址…");
        urlInput.setSingleLine(true);
        urlInput.setTextSize(15);
        urlInput.setBackgroundColor(0xFFFFFFFF);
        urlInput.setPadding(dp(12), dp(12), dp(12), dp(12));
        root.addView(urlInput, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // ---- 保存位置：默认手机「下载」目录，可自己选文件夹 ----
        saveLocationText = new TextView(this);
        saveLocationText.setTextSize(14);
        saveLocationText.setTextColor(0xFF0B6B3A);
        saveLocationText.setPadding(0, dp(10), 0, 0);
        root.addView(saveLocationText, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout saveButtons = new LinearLayout(this);
        saveButtons.setOrientation(LinearLayout.HORIZONTAL);

        pickDirButton = new Button(this);
        pickDirButton.setText("选择保存文件夹");
        pickDirButton.setOnClickListener(v -> openFolderPicker());
        saveButtons.addView(pickDirButton, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        resetDirButton = new Button(this);
        resetDirButton.setText("恢复默认");
        resetDirButton.setOnClickListener(v -> resetFolder());
        saveButtons.addView(resetDirButton, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(saveButtons, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout buttons = new LinearLayout(this);
        buttons.setOrientation(LinearLayout.HORIZONTAL);
        buttons.setPadding(0, dp(6), 0, dp(12));

        downloadButton = new Button(this);
        downloadButton.setText("一键下载");
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        downloadButton.setOnClickListener(v -> startDownload());
        buttons.addView(downloadButton, bp);

        cancelButton = new Button(this);
        cancelButton.setText("取消");
        cancelButton.setEnabled(false);
        buttons.addView(cancelButton, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        cancelButton.setOnClickListener(v -> {
            Intent it = new Intent(this, DownloadService.class);
            it.setAction(DownloadService.ACTION_CANCEL);
            startService(it);
            appendLog("已发送取消指令");
        });
        root.addView(buttons, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progressBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        statusText = new TextView(this);
        statusText.setText("就绪");
        statusText.setTextSize(15);
        statusText.setTextColor(0xFF333333);
        statusText.setPadding(0, dp(12), 0, dp(6));
        root.addView(statusText);

        logText = new TextView(this);
        logText.setTextSize(13);
        logText.setTextColor(0xFF666666);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(logText, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);
        refreshSaveLocationLabel();
        requestPermissionsIfNeeded();
    }

    /** 从 SharedPreferences 读出上次选的文件夹并更新界面。 */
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

    /** 打开系统文件夹选择器（SAF），选中的授权会长期记住，重启 APP 依然有效。 */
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

    /** 恢复成默认的公共「下载」目录。 */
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

    /** 从 tree Uri 里取出文件夹名，例如 "primary:Movies/剧集" -> "剧集"。 */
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

    private void startDownload() {
        String url = urlInput.getText().toString().trim();
        if (TextUtils.isEmpty(url)) {
            Toast.makeText(this, "请先粘贴网址", Toast.LENGTH_SHORT).show();
            return;
        }
        if (!UrlKit.isValidHttpUrl(url)) {
            Toast.makeText(this, "网址格式不对，应以 http:// 或 https:// 开头", Toast.LENGTH_LONG).show();
            return;
        }
        if (running) {
            Toast.makeText(this, "正在下载中，请稍候", Toast.LENGTH_SHORT).show();
            return;
        }

        running = true;
        setRunningUI(true);
        statusText.setText("开始下载…");
        logText.setText("");
        // 开始新任务：把去重时间推到当前，避免旧的完成记录在新任务途中被误恢复
        handledFinishTime = Math.max(handledFinishTime,
                getSharedPreferences(DownloadService.STATE_PREFS, MODE_PRIVATE)
                        .getLong(DownloadService.KEY_FINISH_TIME, 0));

        Intent it = new Intent(this, DownloadService.class);
        it.setAction(DownloadService.ACTION_START);
        it.putExtra(DownloadService.EXTRA_URL, url);
        it.putExtra(DownloadService.EXTRA_TREE_URI, treeUriStr);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(it);
        } else {
            startService(it);
        }
    }

    private void setRunningUI(boolean isRunning) {
        downloadButton.setEnabled(!isRunning);
        cancelButton.setEnabled(isRunning);
        urlInput.setEnabled(!isRunning);
        pickDirButton.setEnabled(!isRunning);
        resetDirButton.setEnabled(!isRunning);
    }

    private void appendLog(String line) {
        if (logText == null) return;
        String cur = logText.getText().toString();
        String next = cur.isEmpty() ? line : cur + "\n" + line;
        logText.setText(next);
    }

    private void requestPermissionsIfNeeded() {
        java.util.List<String> need = new java.util.ArrayList<>();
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

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(DownloadService.ACTION_PROGRESS);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(receiver, filter);
        }
        // 回到前台：先看有没有错过（后台完成时广播丢失）的结束事件
        restoreFinishIfNeeded();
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
