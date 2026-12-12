package com.zqmxm.videodl;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * 极简 HTTP 客户端：只用 JDK 自带的 HttpURLConnection，零第三方依赖。
 * 自动跟随重定向，带超时、UA、Referer。
 */
public final class Http {
    private Http() {}

    private static final String UA =
            "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36";
    private static final int TIMEOUT = (int) TimeUnit.SECONDS.toMillis(20);

    /** 网络抖动时的重试次数（不含首次），退避上限 8 秒。 */
    private static final int MAX_RETRIES = 5;
    private static final long RETRY_BASE_MS = 500;
    private static final long RETRY_MAX_MS = 8000;

    /** 下载网页/文本（最多 maxBytes 字节，防超大页面）。 */
    public static String getText(String url, String referer, int maxBytes) throws IOException {
        byte[] data = getBytesWithRetry(url, referer, maxBytes, null);
        return new String(data, StandardCharsets.UTF_8);
    }

    /** 下载字节到内存（最多 maxBytes 字节）。 */
    public static byte[] getBytes(String url, String referer, int maxBytes) throws IOException {
        return getBytes(url, referer, maxBytes, null);
    }

    /** 下载字节到内存，支持中途取消（并发分段下载用）。 */
    public static byte[] getBytes(String url, String referer, int maxBytes, CancelToken token)
            throws IOException {
        HttpURLConnection conn = null;
        try {
            conn = open(url, referer);
            int code = conn.getResponseCode();
            if (code >= 400) throw new IOException("HTTP " + code + " : " + url);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            InputStream in = conn.getInputStream();
            byte[] buf = new byte[16384];
            int n;
            int total = 0;
            while ((n = in.read(buf)) != -1) {
                if (token != null && token.cancelled) {
                    in.close();
                    throw new CanceledException("用户取消");
                }
                total += n;
                if (maxBytes > 0 && total > maxBytes) {
                    in.close();
                    throw new IOException("内容超过上限 " + maxBytes + " 字节，已中止");
                }
                bos.write(buf, 0, n);
            }
            in.close();
            return bos.toByteArray();
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /**
     * 带重试的字节下载：网络类异常（连接重置/超时/读失败）自动重试，指数退避 + 随机抖动。
     * 用户取消、HTTP 4xx 等永久性错误不重试。分段下载一律走这里，扛住移动网络抖动。
     */
    public static byte[] getBytesWithRetry(String url, String referer, int maxBytes, CancelToken token)
            throws IOException {
        IOException last = null;
        for (int attempt = 0; attempt <= MAX_RETRIES; attempt++) {
            if (token != null && token.cancelled) throw new CanceledException("用户取消");
            try {
                return getBytes(url, referer, maxBytes, token);
            } catch (CanceledException ce) {
                throw ce; // 取消：立即结束，不重试
            } catch (IOException e) {
                last = e;
                if (!isRetryable(e) || attempt == MAX_RETRIES) throw e;
                long delay = backoffMs(attempt);
                if (token != null) {
                    // 逐级 sleep，期间可响应取消
                    long remain = delay;
                    while (remain > 0) {
                        if (token.cancelled) throw new CanceledException("用户取消");
                        long step = Math.min(remain, 200);
                        try { Thread.sleep(step); } catch (InterruptedException ie) {
                            Thread.currentThread().interrupt();
                            throw new CanceledException("用户取消");
                        }
                        remain -= step;
                    }
                } else {
                    try { Thread.sleep(delay); } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        throw new IOException("重试等待被中断", ie);
                    }
                }
            }
        }
        throw last;
    }

    /** 网络类/服务端临时错误才重试；HTTP 4xx（除 408/429）等永久错误直接放弃。 */
    private static boolean isRetryable(IOException e) {
        String msg = e.getMessage();
        if (msg != null) {
            if (msg.startsWith("HTTP 4")) {
                // 408 请求超时、429 限流属临时错误，可重试
                return msg.startsWith("HTTP 408") || msg.startsWith("HTTP 429");
            }
            if (msg.startsWith("HTTP 5")) return true;
            if (msg.contains("超过上限")) return false;
        }
        return true; // SocketException(Connection reset)、超时、UnknownHost 等网络抖动均可重试
    }

    /** 指数退避 + 随机抖动：500ms, 1s, 2s, 4s, 8s，加±20%抖动避免惊群。 */
    public static long backoffMs(int attempt) {
        long base = RETRY_BASE_MS;
        for (int i = 0; i < attempt && base < RETRY_MAX_MS; i++) base = Math.min(base * 2, RETRY_MAX_MS);
        double factor = 0.8 + Math.random() * 0.4;
        return (long) (base * factor);
    }

    /** 流式下载到输出流，返回写入字节数；支持外部取消。 */
    public static long downloadTo(String url, String referer, OutputStream out, CancelToken token)
            throws IOException {
        HttpURLConnection conn = null;
        try {
            conn = open(url, referer);
            int code = conn.getResponseCode();
            if (code >= 400) throw new IOException("HTTP " + code + " : " + url);
            InputStream in = conn.getInputStream();
            byte[] buf = new byte[16384];
            long written = 0;
            int n;
            while ((n = in.read(buf)) != -1) {
                if (token != null && token.cancelled) {
                    in.close();
                    throw new CanceledException("用户取消");
                }
                out.write(buf, 0, n);
                written += n;
            }
            in.close();
            return written;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static HttpURLConnection open(String url, String referer) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setInstanceFollowRedirects(true);
        conn.setConnectTimeout(TIMEOUT);
        conn.setReadTimeout(TIMEOUT);
        conn.setRequestProperty("User-Agent", UA);
        if (referer != null && !referer.isEmpty()) conn.setRequestProperty("Referer", referer);
        conn.setRequestProperty("Accept", "*/*");
        return conn;
    }

    /** 取消标记，线程间共享。 */
    public static final class CancelToken {
        public volatile boolean cancelled = false;
    }

    /** 取消异常。 */
    public static final class CanceledException extends IOException {
        public CanceledException(String msg) { super(msg); }
    }
}
