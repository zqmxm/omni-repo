package com.zqmxm.videodl;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.IBinder;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.text.TextUtils;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 前台批量下载服务：一次接收多条网址，多个视频并发下载，进度显示在通知栏。
 * 每个视频各自解析、下载、合并、保存，互不干扰；全部结束后汇总成功/失败。
 * 完成状态写入 SharedPreferences，界面回到前台可恢复（避免后台错过广播）。
 */
public class DownloadService extends Service {
    public static final String ACTION_START = "com.zqmxm.videodl.START";
    public static final String ACTION_CANCEL = "com.zqmxm.videodl.CANCEL";
    public static final String ACTION_PROGRESS = "com.zqmxm.videodl.PROGRESS";

    public static final String EXTRA_URLS = "urls";
    public static final String EXTRA_TREE_URI = "treeUri";
    public static final String EXTRA_INDEX = "index";
    public static final String EXTRA_STATUS = "status";
    public static final String EXTRA_DONE = "done";
    public static final String EXTRA_TOTAL = "total";
    public static final String EXTRA_RESULT = "result";
    public static final String EXTRA_ERROR = "error";
    public static final String EXTRA_FINISHED = "finished";
    public static final String EXTRA_BATCH_DONE = "batchDone";
    public static final String EXTRA_BATCH_SUMMARY = "batchSummary";
    public static final String EXTRA_BATCH_COUNT = "batchCount";

    /** 同时下载的视频个数。每个视频内部还有 8 路分段并发，故这里取 2 较稳妥。 */
    private static final int MAX_PARALLEL_VIDEOS = 2;

    private static final String PREF_NAME = "videodl_prefs";
    private static final String KEY_BATCH_URLS = "batch_urls";
    private static final String KEY_BATCH_DONE = "batch_done";
    private static final String KEY_BATCH_SUMMARY = "batch_summary";
    private static final String KEY_TASK_STATUS = "task_status_";
    private static final String KEY_TASK_RC = "task_rc_"; // 0=成功 1=失败 2=取消
    private static final String SEP = "\n<<<>>>\n";

    private static final String CHANNEL_ID = "videodl_progress";
    private static final int NOTIFY_ID = 1001;

    private final ExecutorService pool = Executors.newFixedThreadPool(MAX_PARALLEL_VIDEOS);
    private final Map<Integer, VideoDownloader.CancelTokenHolder> cancels = new ConcurrentHashMap<>();
    private final AtomicInteger finishedCount = new AtomicInteger(0);
    private volatile int batchTotal = 0;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) return START_STICKY;
        String action = intent.getAction();

        if (ACTION_CANCEL.equals(action)) {
            for (VideoDownloader.CancelTokenHolder h : cancels.values()) h.cancel();
            updateNotification("正在取消全部…", 0, 0);
            return START_STICKY;
        }

        if (!ACTION_START.equals(action)) return START_STICKY;
        ArrayList<String> urls = intent.getStringArrayListExtra(EXTRA_URLS);
        if (urls == null || urls.isEmpty()) return START_STICKY;
        String treeUri = intent.getStringExtra(EXTRA_TREE_URI);

        createChannel();
        startForeground(NOTIFY_ID, buildNotification("准备下载 " + urls.size() + " 个视频…", 0, 0));
        beginBatch(urls);

        batchTotal = urls.size();
        finishedCount.set(0);
        // 广播批次开始，界面据此进入“全部下载中”状态并显示每行“排队中”
        broadcast(-1, "开始批量下载，共 " + urls.size() + " 个", 0, 0, false, null, null, false, urls.size());

        for (int i = 0; i < urls.size(); i++) {
            final int idx = i;
            final String url = urls.get(i);
            pool.execute(() -> runOne(idx, url, treeUri));
        }
        return START_STICKY;
    }

    private void runOne(int index, String url, String treeUriStr) {
        String finalStatus = "下载结束";
        int rc = 1; // 0 成功 1 失败 2 取消
        File cache = new File(getCacheDir(), "download_" + index + ".ts");
        try {
            if (cache.exists()) cache.delete();

            VideoDownloader downloader = new VideoDownloader();
            cancels.put(index, downloader.cancelToken());

            String result = downloader.download(url, url, cache, new VideoDownloader.Listener() {
                @Override public void onStatus(String text) {
                    broadcast(index, "第" + (index + 1) + "个：" + text, 0, 0, false, null, null, false, batchTotal);
                }
                @Override public void onProgress(int done, int total, long bytes) {
                    String text = "第" + (index + 1) + "个 · " + done + "/" + total + " 段 · " + (bytes / 1024 / 1024) + " MB";
                    broadcast(index, text, done, total, false, null, null, false, batchTotal);
                }
                @Override public void onDone(String path, long bytes) { }
            });

            String saved = saveVideo(cache, treeUriStr, index);
            String where = TextUtils.isEmpty(treeUriStr) ? "「下载」目录" : "你选的文件夹";
            finalStatus = "完成 · " + (cache.length() / 1024 / 1024) + " MB · " + where;
            rc = 0;
            broadcast(index, finalStatus, 1, 1, true, saved, null, false, batchTotal);
        } catch (Throwable e) {
            String msg = e.getMessage() == null ? e.toString() : e.getMessage();
            if (msg.contains("cancel") || msg.contains("取消") || msg.contains("Canceled")) {
                finalStatus = "已取消";
                rc = 2;
            } else {
                finalStatus = "失败：" + msg;
                rc = 1;
            }
            broadcast(index, finalStatus, 0, 0, true, null, finalStatus, false, batchTotal);
        } finally {
            cancels.remove(index);
            persistTask(index, finalStatus, rc);
            int done = finishedCount.incrementAndGet();
            updateNotification("已完成 " + done + "/" + batchTotal + " 个", done, batchTotal);
            if (done >= batchTotal) {
                finishBatch();
            }
        }
    }

    /** 生成带时间戳和序号的文件名，避免多任务互相覆盖。 */
    private static String newFileName(int index) {
        return "一键视频下载_" + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.CHINA).format(new Date())
                + "_" + (index + 1) + ".ts";
    }

    /** 优先写进用户选的文件夹（SAF tree Uri）；写不进则回退到公共「下载」目录。 */
    private String saveVideo(File source, String treeUriStr, int index) throws Exception {
        String name = newFileName(index);
        if (!TextUtils.isEmpty(treeUriStr)) {
            try {
                Uri treeUri = Uri.parse(treeUriStr);
                Uri docUri = DocumentsContract.createDocument(getContentResolver(), treeUri, "video/mp2t", name);
                if (docUri == null) throw new IllegalStateException("无法在所选文件夹创建文件");
                try (InputStream in = new java.io.FileInputStream(source);
                     OutputStream out = getContentResolver().openOutputStream(docUri)) {
                    copy(in, out);
                }
                return docUri.toString();
            } catch (Exception e) {
                broadcast(index, "所选文件夹写不进，已改存「下载」目录", 0, 0, false, null, null, false, batchTotal);
                return saveToDownloads(source, name);
            }
        }
        return saveToDownloads(source, name);
    }

    private String saveToDownloads(File source, String name) throws Exception {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ContentValues values = new ContentValues();
            values.put(MediaStore.Downloads.DISPLAY_NAME, name);
            values.put(MediaStore.Downloads.MIME_TYPE, "video/mp2t");
            values.put(MediaStore.Downloads.IS_PENDING, 1);
            Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            if (uri == null) throw new IllegalStateException("无法创建下载文件");
            try (InputStream in = new java.io.FileInputStream(source);
                 OutputStream out = getContentResolver().openOutputStream(uri)) {
                copy(in, out);
            }
            values.clear();
            values.put(MediaStore.Downloads.IS_PENDING, 0);
            getContentResolver().update(uri, values, null, null);
            return uri.toString();
        } else {
            File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
            if (!dir.exists()) dir.mkdirs();
            File dest = new File(dir, name);
            try (InputStream in = new java.io.FileInputStream(source);
                 OutputStream out = new FileOutputStream(dest)) {
                copy(in, out);
            }
            return dest.getAbsolutePath();
        }
    }

    private static void copy(InputStream in, OutputStream out) throws Exception {
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
    }

    // ---------- 批次状态持久化（进程被杀/界面在后台也能恢复）----------

    private void beginBatch(List<String> urls) {
        SharedPreferences.Editor e = getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit();
        StringBuilder sb = new StringBuilder();
        for (String u : urls) sb.append(u).append(SEP);
        e.putString(KEY_BATCH_URLS, sb.toString())
                .putBoolean(KEY_BATCH_DONE, false)
                .putString(KEY_BATCH_SUMMARY, "")
                .apply();
    }

    private void persistTask(int index, String status, int rc) {
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .putString(KEY_TASK_STATUS + index, status)
                .putInt(KEY_TASK_RC + index, rc)
                .apply();
    }

    private void finishBatch() {
        int ok = 0, fail = 0, cancel = 0;
        for (int i = 0; i < batchTotal; i++) {
            int rc = getSharedPreferences(PREF_NAME, MODE_PRIVATE).getInt(KEY_TASK_RC + i, 1);
            if (rc == 0) ok++; else if (rc == 2) cancel++; else fail++;
        }
        String summary = "全部完成：成功 " + ok + " · 失败 " + fail + (cancel > 0 ? " · 取消 " + cancel : "");
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .putBoolean(KEY_BATCH_DONE, true)
                .putString(KEY_BATCH_SUMMARY, summary)
                .apply();
        updateNotification(summary, 0, 0);
        broadcast(-1, summary, 0, 0, true, null, null, true, batchTotal);
    }

    private void broadcast(int index, String status, int done, int total,
                           boolean finished, String result, String error,
                           boolean batchDone, int batchCount) {
        Intent it = new Intent(ACTION_PROGRESS);
        it.setPackage(getPackageName());
        it.putExtra(EXTRA_INDEX, index);
        it.putExtra(EXTRA_STATUS, status);
        it.putExtra(EXTRA_DONE, done);
        it.putExtra(EXTRA_TOTAL, total);
        it.putExtra(EXTRA_FINISHED, finished);
        it.putExtra(EXTRA_RESULT, result);
        it.putExtra(EXTRA_ERROR, error);
        it.putExtra(EXTRA_BATCH_DONE, batchDone);
        it.putExtra(EXTRA_BATCH_COUNT, batchCount);
        sendBroadcast(it);
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "下载进度", NotificationManager.IMPORTANCE_LOW);
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private Notification buildNotification(String text, int done, int total) {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            b = new Notification.Builder(this, CHANNEL_ID);
        } else {
            b = new Notification.Builder(this);
        }
        b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("一键视频下载")
                .setContentText(text)
                .setOngoing(true);
        if (total > 0) b.setProgress(total, done, false);
        return b.build();
    }

    private void updateNotification(String text, int done, int total) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(NOTIFY_ID, buildNotification(text, done, total));
    }

    @Override
    public void onDestroy() {
        pool.shutdownNow();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
