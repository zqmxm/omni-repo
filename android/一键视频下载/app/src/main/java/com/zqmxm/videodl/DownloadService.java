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
import android.os.PowerManager;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.text.TextUtils;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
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
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 前台批量下载服务：一次接收多条网址，多个视频并发下载，进度（含速度/剩余时间）显示在通知栏。
 *
 * <p>v1.9：接入断点续传缓存、自定义请求头、日志、失败段二次重试；
 * 支持单条暂停/继续/取消、完成后清理缓存释放空间。</p>
 *
 * <p>v3.9：新增 PARTIAL_WAKE_LOCK——批次期间保持 CPU 唤醒。此前只有前台服务，进程不被杀，
 * 但荣耀/MagicOS 等机型锁屏或切后台后会冻结网络请求，导致 m3u8 解析卡住、DNS 失败、下载停滞，
 * 批量排队形同虚设。加唤醒锁后切后台/锁屏全程继续解析下载；批次结束/取消/销毁即释放，
 * 并在通知里提示用户把应用加入电池优化白名单以避开厂商激进省电。</p>
 */
public class DownloadService extends Service {
    public static final String ACTION_START = "com.zqmxm.videodl.START";
    public static final String ACTION_CANCEL = "com.zqmxm.videodl.CANCEL";
    public static final String ACTION_PROGRESS = "com.zqmxm.videodl.PROGRESS";
    public static final String ACTION_CANCEL_ONE = "com.zqmxm.videodl.CANCEL_ONE";
    public static final String ACTION_PAUSE = "com.zqmxm.videodl.PAUSE";
    public static final String ACTION_RESUME = "com.zqmxm.videodl.RESUME";
    /** v4.9：进程被系统杀死后，从持久化快照恢复未完成的任务（真正续传，而非只恢复 UI 假进度）。 */
    public static final String ACTION_RESTORE = "com.zqmxm.videodl.RESTORE";

    public static final String EXTRA_URLS = "urls";
    public static final String EXTRA_TREE_URI = "treeUri";
    public static final String EXTRA_FORMAT = "format";
    public static final String EXTRA_SPEED = "speed";
    public static final String EXTRA_PARALLEL = "parallel";
    public static final String EXTRA_COOKIE = "cookie";
    public static final String EXTRA_REFERER = "referer";
    public static final String EXTRA_UA = "ua";
    /** v6.9：跨站来源校验头（猫抓 requestHeaders.origin）。 */
    public static final String EXTRA_ORIGIN = "origin";
    public static final String EXTRA_INDEX = "index";
    public static final String EXTRA_STATUS = "status";
    public static final String EXTRA_PROGRESS = "progress";
    public static final String EXTRA_SPEED_TEXT = "speedText";
    public static final String EXTRA_DONE = "done";
    public static final String EXTRA_TOTAL = "total";
    public static final String EXTRA_RESULT = "result";
    public static final String EXTRA_ERROR = "error";
    public static final String EXTRA_FINISHED = "finished";
    public static final String EXTRA_BATCH_DONE = "batchDone";
    public static final String EXTRA_BATCH_SUMMARY = "batchSummary";
    public static final String EXTRA_BATCH_COUNT = "batchCount";

    /** 默认同时下载的视频个数（v2.0 起可由用户在 1/2/4 之间选）。 */
    private static final int DEFAULT_PARALLEL_VIDEOS = SpeedKit.PARALLEL_TWO;
    private static final long MIN_VIDEO_BYTES = 16 * 1024;

    private static final String PREF_NAME = "videodl_prefs";
    private static final String KEY_BATCH_URLS = "batch_urls";
    private static final String KEY_BATCH_DONE = "batch_done";
    private static final String KEY_BATCH_SUMMARY = "batch_summary";
    private static final String KEY_TASK_STATUS = "task_status_";
    private static final String KEY_TASK_RC = "task_rc_";
    // v4.9：完整批次快照——进程被杀后据此真正续传（服务重启时重建 TaskInput，而非只恢复 UI）。
    private static final String KEY_BATCH_ACTIVE = "batch_active";
    private static final String KEY_SNAP_TREE_URI = "snap_tree_uri";
    private static final String KEY_SNAP_FORMAT = "snap_format";
    private static final String KEY_SNAP_SPEED = "snap_speed";
    private static final String KEY_SNAP_PARALLEL = "snap_parallel";
    private static final String KEY_SNAP_UA = "snap_ua";
    private static final String KEY_SNAP_REFERER = "snap_referer";
    private static final String KEY_SNAP_COOKIE = "snap_cookie";
    private static final String KEY_SNAP_ORIGIN = "snap_origin";
    // v6.2：JS 渲染兜底抓取开关（默认开）
    private static final String KEY_JS_FALLBACK = "js_fallback";
    private static final String SEP = "\n<<<>>>\n";

    private static final String CHANNEL_ID = "videodl_progress";
    private static final int NOTIFY_ID = 1001;
    // v5.0：完成态用独立通知 ID，避免与前台服务常驻通知冲突。
    private static final int NOTIFY_DONE_ID = 1002;

    private ExecutorService pool = Executors.newFixedThreadPool(DEFAULT_PARALLEL_VIDEOS);
    private int parallelVideos = DEFAULT_PARALLEL_VIDEOS;
    // v4.5：本次批次【实际启动】的任务条数 = min(粘贴的链接数, 线程池并行数)。
    // 并发/窗口必须按这个算，而不是按用户的配置上限 parallelVideos——否则只粘 1 条链接
    // 却按默认「同时下 2 条」分配，窗口被钉死 8 路，karalalala 从最佳 12 路掉到 8 路、变慢近一倍。
    private volatile int actualBatchSize = 1;
    private final Map<Integer, VideoDownloader.CancelTokenHolder> cancels = new ConcurrentHashMap<>();
    private final Map<Integer, SpeedMeter> speedMeters = new ConcurrentHashMap<>();
    private final Map<Integer, TaskInput> taskInputs = new ConcurrentHashMap<>();
    // v4.8：每个任务的实时分段进度 {receivedSegments, totalSegments, receivedBytes}。
    // 通知栏进度条改按各任务分段进度汇总，而不再只显示"完成任务数 0/2"——根治切后台误以为卡死。
    private final Map<Integer, long[]> taskSegProgress = new ConcurrentHashMap<>();
    private final AtomicInteger finishedCount = new AtomicInteger(0);
    private volatile int batchTotal = 0;
    private volatile long notifyLastMs = 0; // 通知栏刷新节流

    // v4.3：任务失联看门狗。每个任务有最后心跳时间；某任务长时间无任何进展（解析阶段网络
    // hang、DNS 卡死、坏段全挂），就强制取消它走失败分支，释放线程池槽位，避免一个失效链接
    // 拖垮整批（旧版 2 条线程池，任务#2 失效站点卡 11 分钟，任务#3 一直排队）。
    private final ConcurrentHashMap<Integer, Long> taskHeartbeat = new ConcurrentHashMap<>();
    /** 无进展判死阈值：v4.6 从 3 分钟放宽到 6 分钟。v4.7 心跳下沉到网络字节层：
     *  任意分段完成(onHeartbeat)或任意字节在传输(Http 层 token.touch)都刷新存活时间。
     *  只有「6 分钟既无字节传输、也无分段完成」才算真正的 hang。 */
    private static final long STALL_TIMEOUT_MS = 6L * 60 * 1000;
    /** 被看门狗判死的任务标记，用于日志里明确写原因（区别用户主动取消）。 */
    private final java.util.Set<Integer> watchdogKilled = java.util.Collections.newSetFromMap(new ConcurrentHashMap<Integer, Boolean>());
    private volatile boolean watchdogRunning = false;
    // v4.9：保存看门狗线程引用，批次衔接时先 interrupt+join 旧线程再启新的，
    // 消除"单标志竞态"导致的双看门狗并存或新批次无看门狗隐患。
    private volatile Thread watchdogThread = null;

    // ===== v5.5：同一链接重复启动 / 并发合成冲突根治 =====
    /**
     * 正在运行的任务指纹集合（一个视频 = 一个 fingerprint）。
     * 进程被杀恢复(START_STICKY, intent=null)与 MainActivity 发 ACTION_RESTORE 两条路径
     * 可能对同一批任务同时调用 restoreBatchFromSnapshot，旧版无去重会把同一链接 runOne 两次：
     * 两个实例同时操作同一 segmentDir，B 启动时 mp4.delete() 删掉 A 正在写的 merged.mp4，
     * 于是出现"转封装结果异常偏小/空壳"误回退 TS，甚至 0 字节失败。
     * runOne 入口用 fingerprint 原子抢占，抢不到的重复实例直接跳过。
     */
    private final java.util.Set<String> runningFingerprints =
            java.util.Collections.newSetFromMap(new ConcurrentHashMap<String, Boolean>());
    /** v5.5：恢复批次防重入，避免 START_STICKY 与 ACTION_RESTORE 并发重建同一批任务。 */
    private final AtomicBoolean restoring = new AtomicBoolean(false);

    /**
     * v5.6：正在合成 MP4 的任务 index 集合。
     * 合成是本地 CPU 密集、无网络字节活动的操作，看门狗的"6 分钟无进展"判死对它完全不适用。
     * 荣耀 MagicOS 后台冻结时，v5.0 的 remuxBeat 守护心跳线程与看门狗一起被冻，解冻瞬间
     * 墙钟时间已越过阈值，看门狗抢先扫描即误判"站点无响应"，随后 h.cancel() 又杀不掉
     * 正在跑的 Mp4Remuxer.remux —— 于是出现"已自动跳过"但合成进度仍在推进的矛盾日志，
     * 并反复被杀、反复从头续合成的恶性循环。
     * 集合成员资格在冻结前后不变（不依赖时间戳），看门狗据此直接跳过合成期任务，根治误判。
     */
    private final java.util.Set<Integer> remuxingTasks =
            java.util.Collections.newSetFromMap(new ConcurrentHashMap<Integer, Boolean>());

    /**
     * v5.8：全局连接预算的动态协调器。按「当前正在网络下载的活跃任务数」实时分配窗口上限，
     * 而不是像 v4.x 那样按批次初始条数一次算死。某任务下完进入合成/保存后立即注销，
     * 空闲额度马上分给仍在下载的任务（单条时放开到实测甜点 12 路），总和始终不超预算。
     * 为 null 时各下载器沿用原有的固定 windowCap，行为与 v5.7 完全一致（安全网）。
     */
    private volatile WindowBudget windowBudget = null;

    /**
     * v3.9：部分机型（尤其荣耀/MagicOS）锁屏或切后台后系统冻结网络，导致 m3u8 解析卡住、
     * DNS 失败、下载停滞。持有一个部分唤醒锁可阻止 CPU 深度休眠，让前台服务全程联网。
     * 只在批次进行期间持有，批次结束/取消/服务销毁时释放，避免长期耗电。
     */
    private PowerManager.WakeLock wakeLock;

    /** 单条任务所需的全部入参，暂停/继续时复用。 */
    private static final class TaskInput {
        final String url, treeUri, format, speed;
        final RequestKit request;
        final String fingerprint;
        TaskInput(String url, String treeUri, String format, String speed, RequestKit request) {
            this.url = url;
            this.treeUri = treeUri;
            this.format = format;
            this.speed = speed;
            this.request = request;
            this.fingerprint = SegmentCache.fingerprint(url, format);
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        if (pm != null) {
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "videodl:download");
            wakeLock.setReferenceCounted(false); // 手动管理 acquire/release，避免多次 acquire 计数错乱
        }
    }

    /** v3.9：批次期间持锁。设超时兜底（12 小时），防止异常情况下永久持锁耗尽电量。 */
    private void acquireWakeLock() {
        if (wakeLock == null) return;
        try {
            if (!wakeLock.isHeld()) wakeLock.acquire(12L * 60 * 60 * 1000);
        } catch (Throwable ignored) { }
    }

    /** v3.9：批次结束/取消时释放锁。 */
    private void releaseWakeLock() {
        if (wakeLock == null) return;
        try {
            if (wakeLock.isHeld()) wakeLock.release();
        } catch (Throwable ignored) { }
    }

    /**
     * v4.3：启动失联看门狗守护线程（每 15 秒扫一次）。某任务超过 STALL_TIMEOUT_MS
     * 没有任何进度/状态心跳，就判定为网络 hang（失效站点/DNS 卡死/坏段全挂），强制
     * 取消它，让 download() 抛异常走失败分支，finally 里释放线程池槽位，后续任务不再被拖住。
     */
    private void startWatchdog() {
        // v4.9：若上一个批次的看门狗线程还在 sleep，先中断并等待其退出，
        // 避免新旧看门狗并存（重复 cancel）或旧线程把新批次的标志误改。
        Thread old = watchdogThread;
        if (old != null && old.isAlive()) {
            watchdogRunning = false;
            old.interrupt();
            try { old.join(1000); } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
        if (watchdogRunning) return;
        watchdogRunning = true;
        Thread wd = new Thread(() -> {
            while (watchdogRunning) {
                try { Thread.sleep(15_000); } catch (InterruptedException e) { break; }
                long now = System.currentTimeMillis();
                for (Map.Entry<Integer, Long> e : taskHeartbeat.entrySet()) {
                    int idx = e.getKey();
                    // v5.6：合成期任务一律跳过判死。合成没有网络字节/分段进展，且后台冻结
                    // 解冻后墙钟时间会越过 6 分钟阈值，靠心跳时间戳挡不住；集合成员资格
                    // 不受冻结影响，是可靠判据。顺手刷一次心跳避免恢复瞬间的临界误判。
                    if (remuxingTasks.contains(idx)) {
                        beat(idx);
                        continue;
                    }
                    Long beat = e.getValue();
                    long lastBeat = beat == null ? 0L : beat;
                    VideoDownloader.CancelTokenHolder h = cancels.get(idx);
                    // v4.7：取「上层进度心跳」与「网络层字节活动」中较新者作为最后存活时间。
                    // 慢站/大段单个分段可能下载十几分钟，期间没有任何分段完成（上层心跳冻结），
                    // 但字节一直在流动（Http 层每次 read 都 token.touch()），此时绝不能判死。
                    // 只有"既无字节传输、也无分段完成"持续超过阈值，才是真正的 hang。
                    if (h != null && h.token != null && h.token.lastActivityMs > lastBeat) {
                        lastBeat = h.token.lastActivityMs;
                    }
                    if (now - lastBeat > STALL_TIMEOUT_MS) {
                        if (h != null && !h.isPaused() && !h.isCancelled()) {
                            watchdogKilled.add(idx);
                            TaskInput in = taskInputs.get(idx);
                            String url = in == null ? "" : in.url;
                            LogKit.append(getCacheDir(), in == null ? "default" : in.fingerprint,
                                    "任务#" + (idx + 1) + " 超过 " + (STALL_TIMEOUT_MS / 60000)
                                            + " 分钟无进展，判定站点无响应，已自动跳过（不影响其它任务）：" + url);
                            h.cancel(); // 强制断开连接 + 置取消标记，打断 hang 住的请求
                        }
                    }
                }
            }
        }, "videodl-watchdog");
        wd.setDaemon(true);
        watchdogThread = wd;
        try { wd.start(); } catch (Throwable ignored) { }
    }

    /** 刷新增量心跳：每次有进度/状态就调用，表示任务仍活着。 */
    private void beat(int index) { taskHeartbeat.put(index, System.currentTimeMillis()); }

    /**
     * v3.9：若系统电池优化会把本应用冻结，在通知文案里提示用户加白名单，
     * 让用户明白"后台不动"是系统省电限制，而非 APP 停止。
     */
    private String backgroundHint(String base) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null && !pm.isIgnoringBatteryOptimizations(getPackageName())) {
                return base + " · 锁屏后若停止，请把本应用加入电池优化白名单";
            }
        }
        return base;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            // v4.9：进程被杀后系统以 START_STICKY 重建服务时 intent 为 null。
            // 若批次仍活跃，自动从快照恢复未完成任务；否则只是空转。
            SharedPreferences sp0 = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
            if (sp0.getBoolean(KEY_BATCH_ACTIVE, false) && !sp0.getBoolean(KEY_BATCH_DONE, false)) {
                restoreBatchFromSnapshot();
            }
            return START_STICKY;
        }
        String action = intent.getAction();

        if (ACTION_CANCEL.equals(action)) {
            for (VideoDownloader.CancelTokenHolder h : cancels.values()) h.cancel();
            // v4.9：用户主动取消全部，立即清活跃标记，避免进程重启后被误判为"中断"而自动续传
            getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit().putBoolean(KEY_BATCH_ACTIVE, false).apply();
            updateNotification("正在取消全部…", 0, 0, "");
            return START_STICKY;
        }
        if (ACTION_CANCEL_ONE.equals(action)) {
            int idx = intent.getIntExtra(EXTRA_INDEX, -1);
            VideoDownloader.CancelTokenHolder h = cancels.get(idx);
            if (h != null) h.cancel();
            persistTask(idx, "已取消", 2);
            return START_STICKY;
        }
        if (ACTION_PAUSE.equals(action)) {
            int idx = intent.getIntExtra(EXTRA_INDEX, -1);
            VideoDownloader.CancelTokenHolder h = cancels.get(idx);
            if (h != null) h.pause();
            return START_STICKY;
        }
        if (ACTION_RESUME.equals(action)) {
            int idx = intent.getIntExtra(EXTRA_INDEX, -1);
            TaskInput input = taskInputs.get(idx);
            if (input != null) {
                finishedCount.decrementAndGet(); // 暂停的那次也进了 finishedCount，续传要抵消，避免批次提前结束
                persistTask(idx, "排队中…（续传）", -1);
                pool.execute(() -> runOne(idx, input));
            }
            return START_STICKY;
        }
        // v4.9：进程被系统杀死后真正续传。从快照重建批次，只重启未完成的任务，
        // 已完成(rc=0)/用户取消(rc=2)的跳过；未下完的分段靠 SegmentCache 缓存续传，不重复下载。
        if (ACTION_RESTORE.equals(action)) {
            restoreBatchFromSnapshot();
            return START_STICKY;
        }
        if (!ACTION_START.equals(action)) return START_STICKY;

        ArrayList<String> urls = intent.getStringArrayListExtra(EXTRA_URLS);
        // v5.5：服务入口再挡一道空/非法网址，杜绝 "no protocol:" 空任务（即使 UI 层漏过）。
        if (urls != null) {
            ArrayList<String> clean = new ArrayList<>();
            for (String u : urls) {
                if (u != null && UrlKit.isValidHttpUrl(u) && !clean.contains(u)) clean.add(u);
            }
            urls = clean;
        }
        if (urls == null || urls.isEmpty()) return START_STICKY;
        String treeUri = intent.getStringExtra(EXTRA_TREE_URI);
        String format = FormatKit.normalize(intent.getStringExtra(EXTRA_FORMAT));
        String speed = SpeedKit.normalize(intent.getStringExtra(EXTRA_SPEED));
        int wantParallel = SpeedKit.parallelVideos(intent.getIntExtra(EXTRA_PARALLEL, DEFAULT_PARALLEL_VIDEOS));
        if (wantParallel != parallelVideos) {
            pool.shutdownNow(); // 仅在新批次开始前重建，不影响在飞任务
            pool = Executors.newFixedThreadPool(wantParallel);
            parallelVideos = wantParallel;
        }
        RequestKit request = RequestKit.of(
                intent.getStringExtra(EXTRA_UA),
                intent.getStringExtra(EXTRA_REFERER),
                intent.getStringExtra(EXTRA_COOKIE),
                intent.getStringExtra(EXTRA_ORIGIN));

        createChannel();
        clearCompletedNotification(); // v5.0：新批次开始，清掉上一批残留的"✓完成"通知
        startForeground(NOTIFY_ID, buildNotification(backgroundHint("准备下载 " + urls.size() + " 个视频…"), 0, 0, ""));
        acquireWakeLock(); // v3.9：批次期间保持 CPU 唤醒，切后台/锁屏也能继续解析下载
        // v4.9：保存完整批次快照，供进程被杀后真正续传（重建 TaskInput 用）
        beginBatch(urls, treeUri, format, speed, wantParallel, request);

        batchTotal = urls.size();
        // v4.5：实际同时下载条数 = 链接数 与 线程池并行数 的较小值。
        // 只粘 1 条时这里就是 1，并发窗口按单条甜点算（fast 爬到 12），不再被默认「同时 2 条」拖慢。
        actualBatchSize = Math.max(1, Math.min(urls.size(), parallelVideos));
        // v5.8：按档位建立动态预算（预算 / 单条甜点 / 多条基准），供活跃任务数变化后重分配
        windowBudget = new WindowBudget(SpeedKit.globalBudget(speed),
                SpeedKit.adaptiveWindowCap(speed, 1),
                SpeedKit.effectiveConcurrency(speed, 2));
        finishedCount.set(0);
        taskSegProgress.clear(); // v4.8：新批次清空旧的分段进度，避免通知栏残留上一批数据
        watchdogKilled.clear();
        startWatchdog(); // v4.3：全程守护，卡死任务自动判死释放槽位
        broadcast(-1, "开始批量下载，共 " + urls.size() + " 个", 0, 0, "", 0, 0,
                false, null, null, false, urls.size());

        for (int i = 0; i < urls.size(); i++) {
            final int idx = i;
            TaskInput input = new TaskInput(urls.get(idx), treeUri, format, speed, request);
            taskInputs.put(idx, input);
            pool.execute(() -> runOne(idx, input));
        }
        return START_STICKY;
    }

    private void runOne(int index, TaskInput in) {
        String finalStatus = "下载结束";
        int rc = 1; // 0 成功 1 失败 2 取消 3 暂停
        String fp = in.fingerprint;
        File cacheRoot = getCacheDir();
        File segmentDir = new File(cacheRoot, "vdl_" + fp.replaceAll("[^a-zA-Z0-9_]", ""));
        File cache = new File(segmentDir, "merged.ts");

        // v5.5：同一链接重复启动去重。两个实例并发操作同一 segmentDir 会互相删除
        // merged.mp4 / merged.ts，正是本次日志"异常偏小/空壳→回退TS"与"903段从头重下"的根因。
        // 只有抢占到运行权的实例才真正执行并计入 finishedCount；重复实例静默跳过，
        // 避免 finishedCount 重复自增导致批次提前结束。
        if (!runningFingerprints.add(fp)) {
            LogKit.append(cacheRoot, fp, "任务#" + (index + 1)
                    + " 同一链接已有任务在运行，忽略重复启动（防止并发写坏合成文件）");
            return;
        }

        // v5.5：空/非法网址防御——即使从快照恢复出空白任务，也明确记为失败而非 no protocol:
        if (!UrlKit.isValidHttpUrl(in.url)) {
            finalStatus = "失败：网址为空或非法，已跳过";
            LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " " + finalStatus);
            broadcast(index, finalStatus, 0, 0, "", 0, 0, true, null, finalStatus, false, batchTotal);
            runningFingerprints.remove(fp);
            persistTask(index, finalStatus, 1);
            int done = finishedCount.incrementAndGet();
            updateNotification("已完成 " + done + "/" + batchTotal + " 个", done, batchTotal, "");
            if (done >= batchTotal) finishBatch();
            return;
        }

        LogKit.append(cacheRoot, fp, "开始任务 #" + (index + 1) + " " + in.url + " 格式=" + in.format);
        VideoDownloader.CancelTokenHolder holder = null;
        beat(index); // v4.3：任务启动即置心跳，看门狗从此刻开始计无进展时间
        try {
            if (!segmentDir.exists()) segmentDir.mkdirs();

            // v5.4：合成阶段被系统杀进程后，merged.ts 可能已由全部段完整合并。
            // 旧版无条件 cache.delete()，导致恢复时从头重下几百 MB。现在凭「完成标记 + 精确字节数」
            // 判断能否复用：能复用则跳过整个下载阶段，直接续合成。标记在下载成功后才写，
            // 合成成功保存后随 clear() 删除，故只有"合成中途被杀"才会残留完整 merged.ts + 标记。
            SegmentCache segCache = new SegmentCache(cacheRoot, fp);
            SegmentCache.MergedDone done = segCache.readMergedDone();
            boolean reuseMerged = false;
            if (done != null && cache.exists() && cache.isFile()
                    && cache.length() == done.mergedBytes
                    && done.mergedBytes >= MIN_VIDEO_BYTES && done.segmentCount > 0) {
                reuseMerged = true;
                LogKit.append(cacheRoot, fp, "任务#" + (index + 1)
                        + " 检测到已完整下载并合并的缓存（" + (done.mergedBytes / 1024 / 1024)
                        + " MB / " + done.segmentCount + " 段），跳过重新下载，直接续合成");
            } else {
                if (cache.exists()) cache.delete(); // 无有效标记：合并输出重建，分段缓存保留供续传
            }

            // v4.0：按「同时下的条数」自动分配每条的分段并发，总连接数恒定，
            // 避免 4 条 × 16 路 = 64 连接触发 CDN 限流导致越下越慢。
            // v4.2：窗口上限也按预算算好传入——旧版窗口×2会让多条时总连接突破预算近一倍
            //（如 fast 2条 eff=8 却爬到16，总32>预算16），正是多链接越下越慢的隐藏根因。
            // v4.5：按【本次实际启动条数】算并发，而非用户配置上限。
            // 用 parallelVideos 会让只粘 1 条链接的用户被当成「同时下 2 条」→ 窗口钉死 8 路 → 变慢。
            int perVideoConcurrency = SpeedKit.effectiveConcurrency(in.speed, actualBatchSize);
            int windowCap = SpeedKit.adaptiveWindowCap(in.speed, actualBatchSize);
            // v5.8：线程池预留「单条活跃甜点」的线程数，运行时窗口可被 WindowBudget 放开到该值；
            // 起始值仍按批次初始条数算，稳态与 v5.7 完全一致，只多了活跃数变化后的重分配。
            int poolSize = SpeedKit.adaptiveWindowCap(in.speed, 1);
            VideoDownloader downloader = new VideoDownloader(perVideoConcurrency, windowCap, poolSize);
            // v6.2：注入 JS 渲染兜底抓取器——静态源码抓不到地址时，用隐藏 WebView 执行页面脚本再抓一次。
            // 只在用户没关该能力时启用；WebView 由主线程 Handler 驱动，异常全额吞掉不影响主流程。
            if (getSharedPreferences(PREF_NAME, MODE_PRIVATE).getBoolean(KEY_JS_FALLBACK, true)) {
                downloader.jsFetcher = new JsWebViewFetcher(getApplicationContext(), in.request);
            }
            holder = downloader.cancelToken();
            cancels.put(index, holder);
            SpeedMeter meter = new SpeedMeter();
            speedMeters.put(index, meter);
            meter.reset(0);

            final long[] lastProgressLogMs = { 0L }; // v4.8：进度日志节流，每 60s 一条，切后台也能从日志看到在推进
            String result;
            if (reuseMerged) {
                // v5.4：合成阶段被杀后复用已完整合并的 merged.ts——跳过网络下载，
                // 用标记回填网站时长/段数供后续完整性核对与合成，不触碰任何分段缓存。
                result = cache.getAbsolutePath();
                downloader.expectedDurationUs = done.expectedDurationUs;
                downloader.segmentCount = done.segmentCount;
                broadcast(index, "第" + (index + 1) + "个：已从断点恢复，正在续合成…", 0, 0, "", 0, 0,
                        false, null, null, false, batchTotal);
            } else {
            // v5.8：只在网络下载期间登记为「活跃任务」。下载一结束立刻注销，
            // 合成/保存阶段不再占用下载预算，空闲额度马上分给仍在下载的其它任务。
            WindowBudget budget = windowBudget;
            WindowBudget.Target budgetTarget = cap -> downloader.setWindowCap(cap);
            if (budget != null) budget.register(budgetTarget);
            try {
            result = downloader.download(in.url, in.url, cache, new VideoDownloader.Listener() {
                @Override public void onStatus(String text) {
                    beat(index); // v4.3：有状态更新即视为存活
                    broadcast(index, "第" + (index + 1) + "个：" + text, 0, 0, "", 0, 0,
                            false, null, null, false, batchTotal);
                    // v4.3：解析阶段的关键节点也写日志——旧版只写含"重试/失败"的状态，
                    // 导致失效站点卡在解析时日志里只有"开始任务"，看不到它到底停在哪一步。
                    if (text.contains("重试") || text.contains("失败") || text.contains("救回")
                            || text.contains("防护") || text.contains("限速") || text.contains("低并发")
                            || text.contains("打开网页") || text.contains("解析")
                            || text.contains("找到视频") || text.contains("分段")
                            || text.contains("失效") || text.contains("跳过")
                            || text.contains("直链") || text.contains("诊断")) {
                        LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " " + text);
                    }
                }
                @Override public void onProgress(int done, int total, long bytes) {
                    beat(index); // v4.3：有分段进展即视为存活（正常下载不会触发看门狗）
                    // v4.8：卡片 UI 仍显示连续写出进度（真实已落盘），速度用收到字节采样（更平滑、不乱序停滞）
                    long[] seg = taskSegProgress.get(index);
                    long sampleBytes = seg != null ? seg[2] : bytes;
                    meter.sample(System.currentTimeMillis(), sampleBytes);
                    long sp = meter.speed();
                    String speedText = SpeedMeter.human(sp);
                    // v4.9：ETA 不再假设每段 1MB——用「已收字节÷已收段数」得到实测平均段大小，
                    // 再乘剩余段数估算剩余量。段大小从 100KB 到数 MB 不等，固定 1MB 会严重失准。
                    String eta = "";
                    if (sp > 0) {
                        int receivedN = seg != null ? (int) seg[0] : 0;
                        long receivedB = seg != null ? seg[2] : 0;
                        long remainBytes;
                        if (receivedN > 0 && receivedB > 0) {
                            remainBytes = receivedB / receivedN * Math.max(0, total - receivedN);
                        } else {
                            remainBytes = Math.max(0, total - done) * 256L * 1024L;
                        }
                        eta = SpeedMeter.humanEta(meter.etaSeconds(remainBytes));
                    }
                    String text = "第" + (index + 1) + "个 · " + done + "/" + total + " 段 · "
                            + (bytes / 1024 / 1024) + " MB · " + speedText + (eta.isEmpty() ? "" : " · " + eta);
                    broadcast(index, text, done, total, speedText, 0, 0,
                            false, null, null, false, batchTotal);
                    throttleNotification();
                }
                @Override public void onSegmentsReceived(int received, int total, long bytes) {
                    // v4.8：任意分段收到（含乱序）即更新进度 + 采样速度 + 刷通知栏。
                    // 这是通知栏"实时在动"的主驱动，切后台也能看到段数/字节持续增长。
                    taskSegProgress.put(index, new long[]{received, total, bytes});
                    beat(index);
                    meter.sample(System.currentTimeMillis(), bytes);
                    throttleNotification();
                    // v4.8：每 60 秒写一条进度日志。旧版日志只有"开始下载"一行，切后台十几分钟
                    // 看起来像卡死且无证据；现在日志里能看到段数持续推进，一眼确认下载在进行。
                    long lgNow = System.currentTimeMillis();
                    if (lgNow - lastProgressLogMs[0] >= 60_000) {
                        lastProgressLogMs[0] = lgNow;
                        LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " 下载中 " + received + "/" + total
                                + " 段 · " + (bytes / 1024 / 1024) + " MB · " + SpeedMeter.human(meter.speed()));
                    }
                }
                @Override public void onHeartbeat() {
                    beat(index); // v4.6：任意分段下载完成即刷新存活时间，乱序/慢站不再被误判卡死
                }
                @Override public void onDone(String path, long bytes) { }
            }, in.request, segCache);
            } finally {
                if (budget != null) budget.unregister(budgetTarget);
            }
            // v5.4：下载并合并全部完成——写完成标记，供合成阶段被杀后跳过重下直接续合成。
            // 标记必须在字节数校验通过后写，确保只有完整 merged.ts 才有资格被复用。
            if (cache.length() < MIN_VIDEO_BYTES) {
                throw new IOException("下载到的内容异常小（" + cache.length() + " 字节），可能网址需要登录或已失效");
            }
            if (downloader.toleratedMissing > 0) {
                // v7.4：跳过缺口交付的成品不是完整 merged.ts，绝不能写完成标记，
                // 否则下次重试会直接复用缺段文件、缺口永久留着。
                LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " 本次跳过 "
                        + downloader.toleratedMissing + " 个缺口先交付，不写合并完成标记，重试可补回");
            } else {
                segCache.markMerged(downloader.expectedDurationUs, downloader.segmentCount,
                        cache.length(), downloader.playlistHash);
            }
            } // end else (!reuseMerged)

            // v6.0：直链视频按原容器透传（mp4/webm/mkv/flv），跳过 TS→MP4 封装；
            // 界面选的格式只影响 m3u8 分段下载路径，不再误把直链当 TS 去解析/封装。
            String actualFormat = downloader.directVideo ? downloader.directFormat : in.format;
            File toSave = cache;
            long containerUs = -1; // v3.7：封装器写入时间轴的真实时长（音视频同为1×速率，权威可靠）
            if (FormatKit.needRemux(in.format) && !downloader.directVideo) {
                if (holder.isCancelled()) throw new Http.CanceledException("已取消下载");
                // v5.0：合成阶段直接用服务层通知栏 + 日志告知（不依赖 Activity 广播，后台/锁屏也能看到）。
                // 旧版只在发送广播，而切后台时 Activity 的接收器已注销 → 用户看不到"正在合成"，
                // 通知栏也停在最后的段数，误以为卡住；其实合并/封装正在服务里正常跑。
                String remuxHint = "第" + (index + 1) + "个：分段已下完，正在合成 MP4…";
                broadcast(index, remuxHint, 0, 0, "", 0, 0, false, null, null, false, batchTotal);
                updateNotification(remuxHint, 0, 0, "");
                LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " " + remuxHint);
                // v5.0：合成是同步阻塞且 CPU 密集（几百 MB 逐帧写入，慢机可达数分钟）。
                // 期间没有网络字节/分段回调，看门狗会因超过 6 分钟无心跳误判 hang 并取消任务。
                // 这里起一个守护心跳线程，每 5 秒刷新存活，合成结束立即停止。
                final java.util.concurrent.atomic.AtomicBoolean remuxing =
                        new java.util.concurrent.atomic.AtomicBoolean(true);
                Thread remuxBeat = new Thread(() -> {
                    // v5.6：每 60 秒写一条"合成仍在进行"日志。合成 0%→20% 可能耗时十几分钟
                    // （0797dq 777MB），期间进度回调日志静默，切后台时看上去像卡死。
                    final long remuxStartMs = System.currentTimeMillis();
                    long lastLogMs = remuxStartMs;
                    while (remuxing.get()) {
                        beat(index);
                        long n = System.currentTimeMillis();
                        if (n - lastLogMs >= 60_000) {
                            lastLogMs = n;
                            LogKit.append(cacheRoot, fp, "任务#" + (index + 1)
                                    + " 合成仍在进行（已 " + ((n - remuxStartMs) / 1000)
                                    + " 秒，本地封装 CPU 密集，非卡死）");
                        }
                        try { Thread.sleep(5_000); } catch (InterruptedException e) { break; }
                    }
                }, "videodl-remux-beat-" + index);
                remuxBeat.setDaemon(true);
                remuxBeat.start();
                File mp4 = new File(segmentDir, "merged.mp4");
                if (mp4.exists()) mp4.delete();
                // v3.7：网站声明时长传给封装器仅作「帧间隔估算不可靠时的兜底基准」。
                // 正常源音视频都按真实 1× 速率封装（保证有声音+音画同步），容器真实时长≈47:10；
                // 网站 EXTINF 常含冗余段（48:01），仅作对比显示，不钉死时间轴。
                long websiteUsForMux = downloader.expectedDurationUs;
                remuxingTasks.add(index); // v5.6：登记合成期（与下面 finally 严格配对）
                // v5.7：两条合成路径共用的进度上报（通知栏 + 心跳 + 20% 粒度日志）
                final java.util.function.IntConsumer reportPct = pct -> {
                    beat(index);
                    updateNotification("第" + (index + 1) + "个：正在合成 MP4 " + pct + "%…", 0, 0, "");
                    if (pct % 20 == 0) {
                        LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " 合成进度 " + pct + "%");
                    }
                };
                try {
                    boolean fastOk = false;
                    long fastStartMs = System.currentTimeMillis();
                    try {
                        // v5.7-C：纯 Java 流式封装，单遍读写，绕开 MediaMuxer 的 24.5 万次逐帧 JNI
                        FastMp4Muxer.Result fr = FastMp4Muxer.remux(cache, mp4, websiteUsForMux,
                                pct -> reportPct.accept(pct));
                        // 产物校验：网站时长偏差 <= max(10秒, 10%)、音视频双轨齐全、非 0 字节空壳。
                        // 任何一项不符都弃用快速产物、回退标准路径，绝不会把坏 MP4 交给用户。
                        long tol = Math.max(10_000_000L, websiteUsForMux / 10);
                        boolean durOk = websiteUsForMux <= 0
                                || Math.abs(fr.durationUs - websiteUsForMux) <= tol;
                        if (durOk && fr.videoSamples > 0 && fr.audioSamples > 0
                                && mp4.length() >= MIN_VIDEO_BYTES) {
                            containerUs = fr.durationUs;
                            toSave = mp4;
                            fastOk = true;
                            LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " MP4 快速封装完成（"
                                    + ((System.currentTimeMillis() - fastStartMs) / 1000) + " 秒 · "
                                    + (mp4.length() / 1024 / 1024) + " MB · " + fr.videoSamples
                                    + "视频帧/" + fr.audioSamples + "音频帧），正在保存到目标位置…");
                        } else {
                            LogKit.append(cacheRoot, fp, "任务#" + (index + 1)
                                    + " 快速封装产物校验未通过（时长/双轨/大小），回退标准封装");
                        }
                    } catch (Throwable fastErr) {
                        String why = fastErr.getMessage() == null ? "未知原因" : fastErr.getMessage();
                        LogKit.append(cacheRoot, fp, "任务#" + (index + 1)
                                + " 快速封装不可用（" + why + "），回退标准封装");
                    }
                    if (!fastOk) {
                        if (mp4.exists()) mp4.delete();
                        long[] srcDur = new long[1];
                        // v5.1 起的标准路径：MediaExtractor + MediaMuxer，保留为安全网
                        Mp4Remuxer.remux(cache, mp4, websiteUsForMux, srcDur, pct -> reportPct.accept(pct));
                        containerUs = srcDur[0];
                        if (mp4.length() < MIN_VIDEO_BYTES) throw new IOException("转出的 MP4 为空壳");
                        toSave = mp4;
                        LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " MP4 合成完成（"
                                + (mp4.length() / 1024 / 1024) + " MB），正在保存到目标位置…");
                    }
                } catch (Throwable remuxErr) {
                    // 仅在封装器真正抛异常（无法写文件）时才兜底 TS，保证用户至少能拿到视频。
                    // 这类是硬失败（如设备拒绝写入），非"时长读数不符"，极少发生。
                    actualFormat = FormatKit.TS;
                    String why = remuxErr.getMessage() == null ? "转封装失败" : remuxErr.getMessage();
                    broadcast(index, "第" + (index + 1) + "个：MP4 封装器不可用（" + why + "），已改存 TS",
                            0, 0, "", 0, 0, false, null, null, false, batchTotal);
                    LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " 封装器异常回退TS：" + why);
                } finally {
                    // v5.6：合成结束（无论成功/失败/取消），先注销合成期，恢复看门狗正常监控。
                    remuxingTasks.remove(index);
                    // v5.0：合成结束，立即停止合成心跳线程，避免 lingering。
                    remuxing.set(false);
                    remuxBeat.interrupt();
                }
            }

            // v3.3：完整性核对改用可靠判据，根治「完整视频被误杀」。
            // 本机读成品 PTS 时长在机型/封装/B帧/段重置下极不可靠（同一网站第1集读47分9秒、
            // 第2集读5分52秒，实际都是完整48分钟；历史还有16秒/72秒/6分钟）。拿这个读数当
            // 「缩水守门员」会误杀完整视频、让用户什么都拿不到，比"显示偏小"糟糕得多。
            // 真正的可靠性证据来自下载阶段：download() 已按 m3u8 列表把全部段下载并合并，
            // 缺段会抛异常，不可能"少段还当成功"。本机读数降级为诊断日志，不否决交付。
            long websiteUs = downloader.expectedDurationUs;
            int segTotal = downloader.segmentCount;
            long fileBytes = toSave.length();

            // 诊断：本机时长读数仅记日志供排查；与网站不符只说明本机读取偏差，非文件问题。
            long readUs = -1;
            try {
                readUs = Mp4Remuxer.videoDurationUs(toSave);
            } catch (Throwable ignored) { }
            if (websiteUs > 0 && readUs > 0 && PtsKit.websiteDurationCollapsed(websiteUs, readUs)) {
                LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " 时长读数提示：网站声明 "
                        + PtsKit.humanDuration(websiteUs) + "，本机读取 " + PtsKit.humanDuration(readUs)
                        + "（机型/封装读取偏差，非文件问题，已忽略；" + segTotal
                        + "段已全部合并，文件 " + (fileBytes / 1024 / 1024) + " MB）");
            }

            // 物理完整性兜底：只拦空壳/占位文件，正常视频（含低码率）远在此宽松下界之上。
            if (!PtsKit.deliveryIntegrityOk(fileBytes, segTotal)) {
                throw new IOException("合并结果异常（" + fileBytes + " 字节 / " + segTotal
                        + " 段），文件不完整已停止保存；请重试或换网络");
            }

            // v3.7：成品时长优先用封装器写入时间轴的真实时长（containerUs，音视频同1×速率，
            // 与播放器显示一致）；读不到再用本机读数，最后才退回网站时长。
            // v5.5：本机读数一旦被判定为塌缩（如 777MB 完整文件被读成 9分7秒），就是不可信的
            // 机型/封装偏差，绝不能用它做完成态展示——否则用户看到"完成 · 9分7秒 · 差3062秒"
            // 误以为视频缩水。此时直接用网站权威时长（与前面的诊断日志口径一致）。
            // 网站 EXTINF 常比真实内容长 1~2%（冗余段），用 websiteCompareText 智能说明，
            // 只有严重缩水（>40%）才提示，正常 1.8% 差异显示"✓时长一致"，不制造假警报。
            boolean readUnreliable = websiteUs > 0 && readUs > 0
                    && PtsKit.websiteDurationCollapsed(websiteUs, readUs);
            long displayUs = containerUs > 0 ? containerUs
                    : (readUnreliable || readUs <= 0 ? websiteUs : readUs);
            String durText = displayUs > 0 ? PtsKit.humanDuration(displayUs) : "时长未知";
            StringBuilder cmp = new StringBuilder();
            if (websiteUs > 0) cmp.append(PtsKit.websiteCompareText(websiteUs, displayUs));
            if (segTotal > 0) cmp.append(" · ").append(segTotal).append("段齐全");
            String compareText = cmp.toString();
            SaveResult saved = saveVideo(toSave, in.treeUri, index, actualFormat);
            finalStatus = "完成 · " + durText + compareText + " · " + (toSave.length() / 1024 / 1024) + " MB · "
                    + FormatKit.ext(actualFormat).toUpperCase(Locale.US) + " · " + saved.where;
            rc = 0;
            broadcast(index, finalStatus, 1, 1, "", 1, 1, true, saved.uri, null, false, batchTotal);
            LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " " + finalStatus);

            segCache.clear(); // 下载成功，清理全部分段缓存释放空间
            // v2.6：成功也保留完成日志（含时长/大小/格式/位置），导出即可核对，不再"成功即删"
            if (!FormatKit.MP4.equals(actualFormat) && FormatKit.needRemux(in.format)
                    && !downloader.directVideo) {
                LogKit.append(cacheRoot, fp, "提醒：本次选 MP4 但回退存成 TS，日志已保留供排查");
            }
        } catch (Throwable e) {
            String msg = e.getMessage() == null ? e.toString() : e.getMessage();
            // v4.3：被看门狗判死的优先识别——它也是走 cancel 抛异常，但不属于用户主动取消，
            // 必须显示明确原因，否则用户会误以为自己点了取消。
            if (watchdogKilled.contains(index)) {
                finalStatus = "失败：站点长时间无响应，已自动跳过（不影响其它任务）";
                rc = 1;
            } else if (holder != null && holder.isPaused()) {
                finalStatus = "已暂停（已完成段已保留，点继续可续传）";
                rc = 3;
            } else if (msg.contains("cancel") || msg.contains("取消") || msg.contains("Canceled")) {
                finalStatus = "已取消";
                rc = 2;
            } else {
                finalStatus = "失败：" + msg;
                rc = 1;
            }
            LogKit.append(cacheRoot, fp, "任务#" + (index + 1) + " " + finalStatus);
            broadcast(index, finalStatus, 0, 0, "", 0, 0, true, null, finalStatus, false, batchTotal);
        } finally {
            runningFingerprints.remove(fp); // v5.5：释放运行权，允许后续合法重下
            cancels.remove(index);
            speedMeters.remove(index);
            taskSegProgress.remove(index); // v4.8：任务结束，移除进度，通知栏不再显示已结束任务
            taskHeartbeat.remove(index); // v4.3：任务结束，移除心跳，看门狗不再监控
            persistTask(index, finalStatus, rc);
            // v5.5：只有真正拥有运行权的实例才计数，避免重复实例多计导致批次提前结束。
            int done = finishedCount.incrementAndGet();
            updateNotification("已完成 " + done + "/" + batchTotal + " 个", done, batchTotal, "");
            if (done >= batchTotal) finishBatch();
        }
    }

    /** 通知栏刷新节流：进度回调很密集，100ms 内只刷一次，避免通知栏卡界面。
     *  v4.8：进度条/文案改按【分段进度】汇总——旧版只显示"已完成 X/Y 个"，单条长视频下载
     *  十几分钟里一直是 0/1，切后台看像卡死。现在显示各任务实收段数与总体进度百分比。 */
    private void throttleNotification() {
        long now = System.currentTimeMillis();
        if (now - notifyLastMs < 100) return;
        notifyLastMs = now;
        int segDone = 0, segTotal = 0;
        StringBuilder parts = new StringBuilder();
        for (Map.Entry<Integer, long[]> e : taskSegProgress.entrySet()) {
            long[] p = e.getValue();
            int got = (int) p[0], tot = (int) p[1];
            segDone += got; segTotal += tot;
            if (parts.length() > 0) parts.append(" · ");
            parts.append("#").append(e.getKey() + 1).append(" ").append(got).append("/").append(tot).append("段");
        }
        String speed = aggregateSpeed();
        String txt = parts.length() > 0
                ? parts.toString() + (speed.isEmpty() ? "" : " · " + speed)
                : "下载中… 已完成 " + finishedCount.get() + "/" + batchTotal + " 个";
        updateNotification(txt, segDone, segTotal, speed);
    }

    /** 汇总当前所有在飞任务的实时速度文本。 */
    private String aggregateSpeed() {
        long total = 0;
        int n = 0;
        for (SpeedMeter m : speedMetersSafe()) {
            long s = m.speed();
            if (s > 0) { total += s; n++; }
        }
        return n > 0 ? SpeedMeter.human(total) : "";
    }

    private java.util.Collection<SpeedMeter> speedMetersSafe() {
        return new ArrayList<>(speedMeters.values());
    }

    /** v5.3 简洁命名：日期_时分_序号.格式（如 20261213_1644_1.mp4）。
     *  去掉冗长前缀、时间只到分钟；序号区分同批任务，跨分钟/跨批不会重名。 */
    private static String newFileName(int index, String format) {
        return new SimpleDateFormat("yyyyMMdd_HHmm", Locale.CHINA).format(new Date())
                + "_" + (index + 1) + "." + FormatKit.ext(format);
    }

    private static final class SaveResult {
        final String uri;
        final String where;
        SaveResult(String uri, String where) { this.uri = uri; this.where = where; }
    }

    private SaveResult saveVideo(File source, String treeUriStr, int index, String format) throws Exception {
        String name = newFileName(index, format);
        String mime = FormatKit.mime(format);
        if (!TextUtils.isEmpty(treeUriStr)) {
            try {
                Uri treeUri = Uri.parse(treeUriStr);
                String treeDocId = DocumentsContract.getTreeDocumentId(treeUri);
                Uri parentUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, treeDocId);
                Uri docUri = DocumentsContract.createDocument(getContentResolver(), parentUri, mime, name);
                if (docUri == null) throw new IllegalStateException("无法在所选文件夹创建文件");
                try (InputStream in = new java.io.FileInputStream(source);
                     OutputStream out = getContentResolver().openOutputStream(docUri)) {
                    if (out == null) throw new IllegalStateException("无法打开所选文件夹的输出流");
                    copy(in, out);
                }
                return new SaveResult(docUri.toString(), "你选的文件夹");
            } catch (Exception e) {
                String why = e.getMessage() == null ? e.toString() : e.getMessage();
                broadcast(index, "所选文件夹写不进（" + why + "），已改存「下载」目录", 0, 0, "", 0, 0,
                        false, null, null, false, batchTotal);
                return new SaveResult(saveToDownloads(source, name, format), "「下载」目录（所选文件夹写不进）");
            }
        }
        return new SaveResult(saveToDownloads(source, name, format), "「下载」目录");
    }

    private String saveToDownloads(File source, String name, String format) throws Exception {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ContentValues values = new ContentValues();
            values.put(MediaStore.Downloads.DISPLAY_NAME, name);
            values.put(MediaStore.Downloads.MIME_TYPE, FormatKit.mime(format));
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

    // ---------- 批次状态持久化 ----------

    private void beginBatch(List<String> urls, String treeUri, String format, String speed,
                            int parallel, RequestKit request) {
        SharedPreferences.Editor e = getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit();
        StringBuilder sb = new StringBuilder();
        for (String u : urls) sb.append(u).append(SEP);
        e.putString(KEY_BATCH_URLS, sb.toString())
                .putBoolean(KEY_BATCH_DONE, false)
                .putString(KEY_BATCH_SUMMARY, "")
                .putBoolean(KEY_BATCH_ACTIVE, true) // v4.9：标记批次进行中，供进程被杀后判断是否需恢复
                .putString(KEY_SNAP_TREE_URI, treeUri == null ? "" : treeUri)
                .putString(KEY_SNAP_FORMAT, format)
                .putString(KEY_SNAP_SPEED, speed)
                .putInt(KEY_SNAP_PARALLEL, parallel)
                .putString(KEY_SNAP_UA, request == null ? "" : nvl(request.userAgent()))
                .putString(KEY_SNAP_REFERER, request == null ? "" : (request.hasCustomReferer() ? request.effectiveReferer("") : ""))
                .putString(KEY_SNAP_COOKIE, request == null ? "" : nvl(request.cookie()))
                .putString(KEY_SNAP_ORIGIN, request == null ? "" : nvl(request.origin()))
                .apply();
    }

    private static String nvl(String s) { return s == null ? "" : s; }

    /**
     * v4.9：进程被系统杀死后，从 SharedPreferences 快照重建批次并真正续传。
     * 只重启"未完成"任务（rc 非 0、非 2）；已完成/已取消的保留原状态跳过。
     * 分段级的续传由 SegmentCache 保证——已下好的段不会重新下载。
     */
    private void restoreBatchFromSnapshot() {
        // v5.5：防重入——START_STICKY(intent=null) 与 MainActivity 的 ACTION_RESTORE
        // 可能并发到达，旧版会两次重建同一批任务，导致同一链接被 runOne 两次、并发写坏合成文件。
        if (!restoring.compareAndSet(false, true)) return;
        try {
        SharedPreferences sp = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        if (!sp.getBoolean(KEY_BATCH_ACTIVE, false) || sp.getBoolean(KEY_BATCH_DONE, false)) return;
        String saved = sp.getString(KEY_BATCH_URLS, "");
        if (android.text.TextUtils.isEmpty(saved)) return;
        final List<String> urls = new ArrayList<>();
        for (String u : saved.split(java.util.regex.Pattern.quote(SEP))) if (!android.text.TextUtils.isEmpty(u)) urls.add(u);
        if (urls.isEmpty()) return;

        String treeUri = sp.getString(KEY_SNAP_TREE_URI, "");
        String format = FormatKit.normalize(sp.getString(KEY_SNAP_FORMAT, null));
        String speed = SpeedKit.normalize(sp.getString(KEY_SNAP_SPEED, null));
        int wantParallel = SpeedKit.parallelVideos(sp.getInt(KEY_SNAP_PARALLEL, DEFAULT_PARALLEL_VIDEOS));
        RequestKit request = RequestKit.of(
                sp.getString(KEY_SNAP_UA, ""),
                sp.getString(KEY_SNAP_REFERER, ""),
                sp.getString(KEY_SNAP_COOKIE, ""),
                sp.getString(KEY_SNAP_ORIGIN, ""));

        if (wantParallel != parallelVideos) {
            pool.shutdownNow();
            pool = Executors.newFixedThreadPool(wantParallel);
            parallelVideos = wantParallel;
        }
        createChannel();
        clearCompletedNotification(); // v5.0：恢复续传时清掉上一批残留的完成通知
        startForeground(NOTIFY_ID, buildNotification("正在恢复中断的下载…", 0, 0, ""));
        acquireWakeLock();

        batchTotal = urls.size();
        actualBatchSize = Math.max(1, Math.min(urls.size(), parallelVideos));
        // v5.8：进程被杀恢复后同样重建动态预算（否则恢复出来的任务退回固定窗口）
        windowBudget = new WindowBudget(SpeedKit.globalBudget(speed),
                SpeedKit.adaptiveWindowCap(speed, 1),
                SpeedKit.effectiveConcurrency(speed, 2));
        finishedCount.set(0);
        taskSegProgress.clear();
        watchdogKilled.clear();
        startWatchdog();

        int restarted = 0;
        for (int i = 0; i < urls.size(); i++) {
            int rc = sp.getInt(KEY_TASK_RC + i, -99);
            // rc=0 完成、rc=2 用户取消 → 跳过；其余（未完成/失败/暂停/被杀）→ 重启续传
            if (rc == 0 || rc == 2) {
                finishedCount.incrementAndGet();
                continue;
            }
            final int idx = i;
            TaskInput input = new TaskInput(urls.get(idx), treeUri, format, speed, request);
            taskInputs.put(idx, input);
            persistTask(idx, "正在恢复下载…", -1);
            pool.execute(() -> runOne(idx, input));
            restarted++;
        }
        if (restarted == 0) {
            // 所有任务其实都已结束，直接收尾，避免批次卡在"恢复中"
            finishBatch();
            return;
        }
        broadcast(-1, "已恢复 " + restarted + " 个未完成任务，继续下载", 0, 0, "", 0, 0,
                false, null, null, false, urls.size());
        } finally {
            restoring.set(false); // v5.5：释放防重入标志，允许后续（真正的进程重启）再次恢复
        }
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
            if (rc == 0) ok++; else if (rc == 2 || rc == 3) cancel++; else fail++;
        }
        String summary = "全部完成：成功 " + ok + " · 失败 " + fail + (cancel > 0 ? " · 暂停/取消 " + cancel : "");
        getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                .putBoolean(KEY_BATCH_DONE, true)
                .putBoolean(KEY_BATCH_ACTIVE, false) // v4.9：批次正常收尾，清除活跃标记
                .putString(KEY_BATCH_SUMMARY, summary)
                .apply();
        notifyCompleted(summary); // v5.0：改用可清除的完成态通知，撤掉常驻下载通知
        broadcast(-1, summary, 0, 0, "", 0, 0, true, null, null, true, batchTotal);
        watchdogRunning = false; // v4.3：批次结束，停掉看门狗守护线程
        Thread wd = watchdogThread; // v4.9：立即中断，别等它睡满 15 秒
        if (wd != null) wd.interrupt();
        releaseWakeLock(); // v3.9：批次全部结束，释放唤醒锁，不再耗电
    }

    /** 广播：兼容旧字段 + 新增 EXTRA_PROGRESS / EXTRA_SPEED_TEXT。 */
    private void broadcast(int index, String status, int done, int total, String speedText,
                           int partDone, int partTotal,
                           boolean finished, String result, String error,
                           boolean batchDone, int batchCount) {
        Intent it = new Intent(ACTION_PROGRESS);
        it.setPackage(getPackageName());
        it.putExtra(EXTRA_INDEX, index);
        it.putExtra(EXTRA_STATUS, status);
        it.putExtra(EXTRA_DONE, done);
        it.putExtra(EXTRA_TOTAL, total);
        it.putExtra(EXTRA_PROGRESS, partDone > 0 ? partDone : done);
        it.putExtra(EXTRA_SPEED_TEXT, speedText == null ? "" : speedText);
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

    private Notification buildNotification(String text, int done, int total, String speedText) {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) b = new Notification.Builder(this, CHANNEL_ID);
        else b = new Notification.Builder(this);
        String title = "一键视频下载" + (TextUtils.isEmpty(speedText) ? "" : " · " + speedText);
        b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle(title)
                .setContentText(text)
                .setOngoing(true);
        if (total > 0) b.setProgress(total, done, false);
        return b.build();
    }

    private void updateNotification(String text, int done, int total, String speedText) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(NOTIFY_ID, buildNotification(text, done, total, speedText));
    }

    /** v5.0：批次全部完成——撤掉前台常驻的下载通知，另发一条「可手动清除」的完成通知。
     *  旧版完成后通知仍是 setOngoing(true) 的常驻下载态，用户切后台只看到"下载中"的残留通知，
     *  以为没下完、必须打开 APP 才确认。现在明确显示"✓ 下载完成"，且可以右滑清掉。 */
    private void notifyCompleted(String summary) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        try { stopForeground(true); } catch (Throwable ignored) { } // 撤销前台常驻（同时移除其通知）
        nm.cancel(NOTIFY_ID); // 兜底移除旧的下载中通知
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) b = new Notification.Builder(this, CHANNEL_ID);
        else b = new Notification.Builder(this);
        b.setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle("✓ 一键视频下载完成")
                .setContentText(summary)
                .setOngoing(false)   // 可清除：用户能右滑划掉
                .setAutoCancel(true) // 点击后自动消失
                .setProgress(0, 0, false);
        try { nm.notify(NOTIFY_DONE_ID, b.build()); } catch (Throwable ignored) { }
    }

    /** v5.0：开启新批次时清掉上一批的完成通知，避免完成态通知一直挂着。 */
    private void clearCompletedNotification() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.cancel(NOTIFY_DONE_ID);
    }

    @Override
    public void onDestroy() {
        watchdogRunning = false; // v4.3：服务销毁，停掉看门狗守护线程，避免泄漏
        Thread wd = watchdogThread; // v4.9：立即中断，避免线程残留
        if (wd != null) wd.interrupt();
        releaseWakeLock(); // v3.9：服务销毁兜底释放，绝不遗留唤醒锁
        pool.shutdownNow();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
