package com.zqmxm.videodl;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * 轻量日志：把每个视频下载过程写到 cache 目录的独立日志文件，失败时可一键导出排查（纯 Java）。
 *
 * <p>只记录关键节点（找到地址、段数、重试、失败原因、格式回退），不记每段字节，
 * 避免日志文件过大拖慢下载。写日志失败绝不影响主流程。</p>
 */
public final class LogKit {
    private LogKit() {}

    /** 每个视频一个日志文件：download_<指纹>.log。 */
    public static File logFile(File cacheRoot, String fingerprint) {
        String safe = fingerprint == null ? "default" : fingerprint.replaceAll("[^a-zA-Z0-9_]", "");
        return new File(cacheRoot, "download_" + (safe.isEmpty() ? "default" : safe) + ".log");
    }

    /** 追加一行带时间戳的日志；失败静默忽略。 */
    public static void append(File cacheRoot, String fingerprint, String line) {
        try {
            File dir = logFile(cacheRoot, fingerprint).getParentFile();
            if (dir != null && !dir.exists()) dir.mkdirs();
            String stamp = new SimpleDateFormat("MM-dd HH:mm:ss", Locale.CHINA).format(new Date());
            try (BufferedWriter w = new BufferedWriter(new FileWriter(logFile(cacheRoot, fingerprint), true))) {
                w.write(stamp + "  " + line);
                w.newLine();
            }
        } catch (Throwable ignored) { }
    }

    /** 收集所有日志文件（按修改时间倒序），供导出面板展示。 */
    public static File[] allLogs(File cacheRoot) {
        File[] files = cacheRoot == null ? null : cacheRoot.listFiles((d, name) ->
                name != null && name.startsWith("download_") && name.endsWith(".log"));
        if (files == null) return new File[0];
        java.util.Arrays.sort(files, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
        return files;
    }

    /** 合并多份日志为一段文本，单份上限 200KB 防过大。 */
    public static String dump(File[] files) {
        StringBuilder sb = new StringBuilder("一键视频下载 · 错误日志\n========================\n");
        for (File f : files) {
            sb.append("\n---- ").append(f.getName()).append(" ----\n");
            java.io.InputStream in = null;
            try {
                long skip = Math.max(0, f.length() - 200 * 1024); // 只读末尾 200KB
                in = new java.io.FileInputStream(f);
                if (skip > 0) in.skip(skip);
                java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) != -1) bos.write(buf, 0, n);
                sb.append(new String(bos.toByteArray(), "UTF-8"));
            } catch (Exception e) {
                sb.append("(读取失败: ").append(e.getMessage()).append(")\n");
            } finally {
                if (in != null) try { in.close(); } catch (Exception ignored) { }
            }
        }
        return sb.toString();
    }
}
