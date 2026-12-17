package com.zqmxm.videodl;

import java.util.Locale;

/**
 * 下载速度与剩余时间估算（纯 Java，便于本地自检）。
 *
 * <p>用「滑动时间窗」统计最近若干秒的字节增量，避免总平均值被起始慢段拉低；
 * 剩余时间 = 剩余字节 / 当前速度，速度未知时返回 -1 让调用方显示「计算中」。</p>
 */
public final class SpeedMeter {
    private static final long WINDOW_MS = 3000; // 统计窗口 3 秒
    private final long[] times = new long[64];
    private final long[] bytes = new long[64];
    private int head = 0;
    private int size = 0;
    private long firstBytes = -1;

    /** 重新开始统计（新任务/断点续传起点）。 */
    public void reset(long startBytes) {
        head = 0;
        size = 0;
        firstBytes = startBytes;
    }

    /** 记录一次进度采样（nowMs 由调用方给，便于自检注入）。 */
    public void sample(long nowMs, long totalBytes) {
        if (firstBytes < 0) firstBytes = totalBytes;
        times[head] = nowMs;
        bytes[head] = totalBytes;
        head = (head + 1) % times.length;
        if (size < times.length) size++;
    }

    /** 当前速度（字节/秒）；样本不足或时间太短返回 -1。 */
    public long speed() {
        if (size < 2) return -1;
        int oldest = (head - size + times.length) % times.length;
        int newest = (head - 1 + times.length) % times.length;
        long dt = times[newest] - times[oldest];
        long db = bytes[newest] - bytes[oldest];
        if (dt <= 0 || db < 0) return -1;
        return (long) (db * 1000.0 / dt);
    }

    /** 按当前速度估算剩余秒数；速度未知返回 -1。 */
    public long etaSeconds(long remainingBytes) {
        long sp = speed();
        if (sp <= 0 || remainingBytes <= 0) return -1;
        return (long) Math.ceil(remainingBytes / (double) sp);
    }

    /** 字节/秒 转人类可读文本。 */
    public static String human(long bytesPerSec) {
        if (bytesPerSec < 0) return "计算中";
        if (bytesPerSec < 1024) return bytesPerSec + " B/s";
        if (bytesPerSec < 1024 * 1024) return (bytesPerSec / 1024) + " KB/s";
        return String.format(Locale.US, "%.1f MB/s", bytesPerSec / 1024.0 / 1024.0);
    }

    /** 秒数转人类可读文本。 */
    public static String humanEta(long seconds) {
        if (seconds < 0) return "剩余时间计算中";
        if (seconds < 60) return "剩余约 " + seconds + " 秒";
        if (seconds < 3600) return "剩余约 " + (seconds / 60) + " 分 " + (seconds % 60) + " 秒";
        return String.format(Locale.US, "剩余约 %.1f 小时", seconds / 3600.0);
    }
}
