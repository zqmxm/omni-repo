package com.zqmxm.videodl;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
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
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 前台下载服务：粘贴网址后即使切到后台也继续下载，进度显示在通知栏。
 * 下载完成后把完整视频存进用户选的文件夹（没选则存手机「下载」目录），并发广播通知界面。
 */
public class DownloadService extends Service {
    public static final String ACTION_START = "com.zqmxm.videodl.START";
    public static final String ACTION_CANCEL = "com.zqmxm.videodl.CANCEL";
    public static final String ACTION_PROGRESS = "com.zqmxm.videodl.PROGRESS";
    public static final String EXTRA_URL = "url";
    /** 用户选择的保存文件夹（SAF tree Uri 字符串）；为空则用默认下载目录。 */
    public static final String EXTRA_TREE_URI = "treeUri";
    public static final String EXTRA_STATUS = "status";
    public static final String EXTRA_DONE = "done";
    public static final String EXTRA_TOTAL = "total";
    public static final String EXTRA_RESULT = "result";
    public static final String EXTRA_ERROR = "error";
    public static final String EXTRA_FINISHED = "finished";
    public static final String EXTRA_FINISH_TIME = "finishTime";

    // 完成状态持久化：服务在后台完成时写这里，界面回前台主动读取，避免错过广播卡在"下载中"
    public static final String STATE_PREFS = "videodl_state";
    public static final String KEY_FINISH_TIME = "finish_time";
    public static final String KEY_FINISH_OK = "finish_ok";
    public static final String KEY_FINISH_RESULT = "finish_result";
    public static final String KEY_FINISH_ERROR = "finish_error";
    public static final String KEY_FINISH_RESULT_LOCATION = "finish_location";

    private static final String CHANNEL_ID = "videodl_progress";
    private static final int NOTIFY_ID = 1001;

    private final ExecutorService pool = Executors.newSingleThreadExecutor();
    private volatile VideoDownloader.CancelTokenHolder currentCancel;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) return START_STICKY;
        String action = intent.getAction();
        if (ACTION_CANCEL.equals(action)) {
            if (currentCancel != null) currentCancel.cancel();
            updateNotification("正在取消…", 0, 0);
            return START_STICKY;
        }
        String url = intent.getStringExtra(EXTRA_URL);
        if (url == null || url.trim().isEmpty()) return START_STICKY;
        String treeUri = intent.getStringExtra(EXTRA_TREE_URI);

        createChannel();
        Notification note = buildNotification("准备下载…", 0, 0);
        startForeground(NOTIFY_ID, note);

        pool.execute(() -> runDownload(url.trim(), treeUri));
        return START_STICKY;
    }

    private void runDownload(String url, String treeUriStr) {
        try {
            File cache = new File(getCacheDir(), "download.ts");
            if (cache.exists()) cache.delete();

            VideoDownloader downloader = new VideoDownloader();
            currentCancel = downloader.cancelToken();

            String result = downloader.download(url, url, cache, new VideoDownloader.Listener() {
                @Override public void onStatus(String text) {
                    updateNotification(text, 0, 0);
                    broadcast(text, 0, 0, false, null, null);
                }
                @Override public void onProgress(int done, int total, long bytes) {
                    String text = "下载中 " + done + "/" + total + " 段 · " + (bytes / 1024 / 1024) + " MB";
                    updateNotification(text, done, total);
                    broadcast(text, done, total, false, null, null);
                }
                @Override public void onDone(String path, long bytes) { }
            });

            // 合并完成 → 存到用户选的文件夹（或默认下载目录）
            String saved = saveVideo(cache, treeUriStr);
            String where = TextUtils.isEmpty(treeUriStr) ? "「下载」目录" : "你选的文件夹";
            String doneText = "完成：已保存到" + where + "（" + (cache.length() / 1024 / 1024) + " MB）";
            updateNotification(doneText, 0, 0);
            persistFinish(treeUriStr, saved, null);
            broadcast(doneText, 1, 1, true, saved, null);
        } catch (Throwable e) {
            String msg = e.getMessage() == null ? e.toString() : e.getMessage();
            if (msg.contains("cancel") || msg.contains("取消") || msg.contains("Canceled")) {
                msg = "已取消下载";
            }
            updateNotification(msg, 0, 0);
            persistFinish(null, null, msg);
            broadcast(msg, 0, 0, true, null, msg);
        }
    }

    /** 生成带时间戳的文件名，避免覆盖之前的视频。 */
    private static String newFileName() {
        return "一键视频下载_" + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.CHINA).format(new Date()) + ".ts";
    }

    /**
     * 优先写进用户选的文件夹（通过 SAF 的 tree Uri，无需存储权限）；
     * 若用户没选、或授权被撤销导致写失败，则回退到公共「下载」目录，不让下载白费。
     */
    private String saveVideo(File source, String treeUriStr) throws Exception {
        String name = newFileName();
        if (!TextUtils.isEmpty(treeUriStr)) {
            try {
                Uri treeUri = Uri.parse(treeUriStr);
                Uri docUri = DocumentsContract.createDocument(
                        getContentResolver(), treeUri, "video/mp2t", name);
                if (docUri == null) throw new IllegalStateException("无法在所选文件夹创建文件");
                try (InputStream in = new java.io.FileInputStream(source);
                     OutputStream out = getContentResolver().openOutputStream(docUri)) {
                    copy(in, out);
                }
                return docUri.toString();
            } catch (Exception e) {
                broadcast("所选文件夹暂时写不进去，已改存到「下载」目录", 0, 0, false, null, null);
                return saveToDownloads(source, name);
            }
        }
        return saveToDownloads(source, name);
    }

    /** 把下载好的 .ts 存进公共「下载」目录；Android 10+ 走 MediaStore。 */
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

    /**
     * 把完成结果持久化。界面在后台时收不到广播，回到前台靠这份记录恢复，
     * 避免"通知栏说完成、界面还在下载中"。同时记录保存位置名，供界面显示。
     */
    private void persistFinish(String treeUriStr, String result, String error) {
        String where = TextUtils.isEmpty(treeUriStr) ? "手机「下载」目录" : "你选的文件夹";
        getSharedPreferences(STATE_PREFS, MODE_PRIVATE).edit()
                .putLong(KEY_FINISH_TIME, System.currentTimeMillis())
                .putBoolean(KEY_FINISH_OK, error == null)
                .putString(KEY_FINISH_RESULT, result)
                .putString(KEY_FINISH_ERROR, error)
                .putString(KEY_FINISH_RESULT_LOCATION, where)
                .apply();
    }

    private void broadcast(String status, int done, int total, boolean finished, String result, String error) {
        Intent it = new Intent(ACTION_PROGRESS);
        it.setPackage(getPackageName());
        it.putExtra(EXTRA_STATUS, status);
        it.putExtra(EXTRA_DONE, done);
        it.putExtra(EXTRA_TOTAL, total);
        it.putExtra(EXTRA_FINISHED, finished);
        it.putExtra(EXTRA_RESULT, result);
        it.putExtra(EXTRA_ERROR, error);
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
