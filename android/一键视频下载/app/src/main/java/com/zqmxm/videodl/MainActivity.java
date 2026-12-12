package com.zqmxm.videodl;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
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
 * <p>用法：把网址粘进来 → 点「一键下载」→ 等着即可，视频自动存进手机「下载」目录。
 * 界面全部用代码搭，不写布局 XML、不引第三方库，保证仓库 CI 一定能编过。</p>
 */
public class MainActivity extends Activity {
    private static final int REQ_PERMISSIONS = 2001;

    private EditText urlInput;
    private Button downloadButton;
    private Button cancelButton;
    private TextView statusText;
    private ProgressBar progressBar;
    private TextView logText;
    private boolean running = false;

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
                running = false;
                setRunningUI(false);
                if (error != null) {
                    statusText.setText("失败：" + error);
                    Toast.makeText(MainActivity.this, "下载失败：" + error, Toast.LENGTH_LONG).show();
                } else if (result != null) {
                    statusText.setText("完成，视频已存到手机「下载」目录");
                    Toast.makeText(MainActivity.this, "完成，已保存到「下载」目录", Toast.LENGTH_LONG).show();
                }
            }
        }
    };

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
                + "自动抓取视频 → 下载全部分段 → 合成完整视频 → 存进「下载」目录，全程不用管。");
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

        LinearLayout buttons = new LinearLayout(this);
        buttons.setOrientation(LinearLayout.HORIZONTAL);
        buttons.setPadding(0, dp(12), 0, dp(12));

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
        requestPermissionsIfNeeded();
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

        Intent it = new Intent(this, DownloadService.class);
        it.setAction(DownloadService.ACTION_START);
        it.putExtra(DownloadService.EXTRA_URL, url);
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
