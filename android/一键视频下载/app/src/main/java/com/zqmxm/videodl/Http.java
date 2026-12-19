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

    /** 下载网页/文本（最多 maxBytes 字节，防超大页面）。 */
    public static String getText(String url, String referer, int maxBytes) throws IOException {
        byte[] data = getBytes(url, referer, maxBytes);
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
