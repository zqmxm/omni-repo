package com.zqmxm.videodl;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SNIHostName;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * 极简 HTTP 客户端：只用 JDK 自带的 HttpURLConnection，零第三方依赖。
 * 自动跟随重定向，带超时、UA、Referer；可选自定义 Cookie / Referer / UA（见 {@link RequestKit}）。
 */
public final class Http {
    private Http() {}

    private static final int TIMEOUT = (int) TimeUnit.SECONDS.toMillis(20);

    /** 网络抖动时的重试次数（不含首次）。次数太多在限流时会越等越久，故收敛到 3 次。 */
    private static final int MAX_RETRIES = 3;
    private static final long RETRY_BASE_MS = 400;
    private static final long RETRY_MAX_MS = 3000;

    /** 读缓冲区：64KB，减少系统调用次数（原来 16KB 偏小）。 */
    private static final int BUF_SIZE = 64 * 1024;

    // ---------- 旧签名（默认请求头）全部保留，兼容已有调用与自检 ----------

    public static String getText(String url, String referer, int maxBytes) throws IOException {
        return getText(url, referer, maxBytes, RequestKit.defaults());
    }

    public static byte[] getBytes(String url, String referer, int maxBytes) throws IOException {
        return getBytes(url, referer, maxBytes, null, RequestKit.defaults());
    }

    public static byte[] getBytes(String url, String referer, int maxBytes, CancelToken token)
            throws IOException {
        return getBytes(url, referer, maxBytes, token, RequestKit.defaults());
    }

    public static byte[] getBytesWithRetry(String url, String referer, int maxBytes, CancelToken token)
            throws IOException {
        return getBytesWithRetry(url, referer, maxBytes, token, RequestKit.defaults());
    }

    public static long downloadTo(String url, String referer, java.io.OutputStream out, CancelToken token)
            throws IOException {
        return downloadTo(url, referer, out, token, RequestKit.defaults());
    }

    // ---------- 带自定义请求头的新重载 ----------

    /**
     * v6.1：只跟随 302/301 拿到最终地址，不下载正文。
     * 短视频 APP 分享出来的是 v.douyin.com 之类短链，静态抓页拿到的只会是跳转响应；
     * 展开后才有 /share/video/{aweme_id}/ 这类可解析的真实视频页。
     * 请求头、UA、Cookie 自动应答、公共 DNS 兜底与正常抓页完全一致。
     */
    public static String resolveFinalUrl(String url, String referer, RequestKit req, CancelToken token)
            throws IOException {
        String current = url;
        for (int i = 0; i < 6; i++) {
            HttpURLConnection conn = null;
            try {
                conn = open(current, referer, req);
                conn.setInstanceFollowRedirects(false); // 手动逐跳，才能拿到每一跳的 Location
                if (token != null) token.attachConnection(conn);
                int code = conn.getResponseCode();
                IdentityKit.cookies().harvest(current, conn);
                String loc = conn.getHeaderField("Location");
                if (code >= 300 && code < 400 && loc != null && !loc.trim().isEmpty()) {
                    String next = UrlKit.resolve(current, loc.trim());
                    if (next.equals(current)) return current;
                    current = next;
                    continue;
                }
                return current;
            } finally {
                if (token != null) token.detachConnection();
                if (conn != null) conn.disconnect();
            }
        }
        return current;
    }

    /** 下载网页/文本（最多 maxBytes 字节，防超大页面）。 */
    public static String getText(String url, String referer, int maxBytes, RequestKit req) throws IOException {
        return getText(url, referer, maxBytes, req, null);
    }

    /** v3.4：带取消令牌的文本下载——解析阶段也能响应取消/暂停，不再卡死。 */
    public static String getText(String url, String referer, int maxBytes, RequestKit req, CancelToken token)
            throws IOException {
        byte[] data = getBytesWithRetry(url, referer, maxBytes, token, req);
        return new String(data, StandardCharsets.UTF_8);
    }

    /** 下载字节到内存，支持中途取消（并发分段下载用）。 */
    public static byte[] getBytes(String url, String referer, int maxBytes, CancelToken token, RequestKit req)
            throws IOException {
        HttpURLConnection conn = null;
        boolean reuse = false;
        try {
            conn = open(url, referer, req);
            if (token != null) token.attachConnection(conn); // v3.4：取消时可强制断开阻塞中的连接
            int code = conn.getResponseCode();
            IdentityKit.cookies().harvest(url, conn); // v6.0：503/403 验证页下发的 cookie 也要收
            if (code >= 400) throw new IOException("HTTP " + code + " : " + url);
            int capacity = Math.min(Math.max(conn.getContentLength(), 0),
                    maxBytes > 0 ? maxBytes : 1024 * 1024);
            ByteArrayOutputStream bos = new ByteArrayOutputStream(capacity);
            InputStream in = conn.getInputStream();
            byte[] buf = new byte[BUF_SIZE];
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
                // v4.7：字节在流动即刷新存活时间。慢站单个分段可能下载数分钟，
                // 此期间没有任何分段"完成"，靠这里的 touch 保活，避免被看门狗误杀。
                if (token != null) token.touch();
            }
            in.close();
            reuse = true;
            return bos.toByteArray();
        } finally {
            if (token != null) token.detachConnection();
            if (conn != null && !reuse) conn.disconnect();
        }
    }

    /**
     * 带重试的字节下载：网络类异常（连接重置/超时/读失败）自动重试，指数退避 + 随机抖动。
     * 用户取消、HTTP 4xx 等永久性错误不重试。分段下载一律走这里，扛住移动网络抖动。
     */
    public static byte[] getBytesWithRetry(String url, String referer, int maxBytes,
                                           CancelToken token, RequestKit req) throws IOException {
        IOException last = null;
        for (int attempt = 0; attempt <= MAX_RETRIES; attempt++) {
            if (token != null && token.cancelled) throw new CanceledException("用户取消");
            try {
                return getBytes(url, referer, maxBytes, token, req);
            } catch (CanceledException ce) {
                throw ce;
            } catch (IOException e) {
                last = e;
                if (!isRetryable(e) || attempt == MAX_RETRIES) throw e;
                if (token != null) token.retries++;
                long delay = backoffMs(attempt);
                if (token != null) {
                    long remain = delay;
                    while (remain > 0) {
                        if (token.cancelled) throw new CanceledException("用户取消");
                        token.touch(); // v4.7：重试退避等待也在积极自救，保活，别被看门狗误杀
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
                return msg.startsWith("HTTP 408") || msg.startsWith("HTTP 429");
            }
            if (msg.startsWith("HTTP 5")) return true;
            if (msg.contains("超过上限")) return false;
        }
        return true;
    }

    /** 指数退避 + 随机抖动：400ms~3s，加±20%抖动避免惊群。 */
    public static long backoffMs(int attempt) {
        long base = RETRY_BASE_MS;
        for (int i = 0; i < attempt && base < RETRY_MAX_MS; i++) base = Math.min(base * 2, RETRY_MAX_MS);
        double factor = 0.8 + Math.random() * 0.4;
        return (long) (base * factor);
    }

    /**
     * 只探测响应头（用于识别 CDN 类型，如 Cloudflare），不读正文。
     * 失败静默返回 null，绝不因探测影响主下载流程。
     */
    public static String peekHeaders(String url, String referer, RequestKit req) {
        return peekHeaders(url, referer, req, null);
    }

    /** v3.4：带取消令牌的响应头探测，解析阶段取消/暂停可立即打断。 */
    public static String peekHeaders(String url, String referer, RequestKit req, CancelToken token) {
        HttpURLConnection conn = null;
        try {
            conn = open(url, referer, req);
            if (token != null) token.attachConnection(conn);
            IdentityKit.cookies().harvest(url, conn); // v6.0：探测响应也可能下发校验 cookie
            StringBuilder sb = new StringBuilder();
            for (java.util.Map.Entry<String, java.util.List<String>> e : conn.getHeaderFields().entrySet()) {
                if (e.getKey() != null) sb.append(e.getKey()).append(": ").append(e.getValue()).append('\n');
            }
            return sb.toString();
        } catch (Throwable ignored) {
            return null;
        } finally {
            if (token != null) token.detachConnection();
            if (conn != null) conn.disconnect();
        }
    }

    /** 流式下载到输出流，返回写入字节数；支持外部取消。 */
    public static long downloadTo(String url, String referer, java.io.OutputStream out,
                                  CancelToken token, RequestKit req) throws IOException {
        HttpURLConnection conn = null;
        try {
            conn = open(url, referer, req);
            int code = conn.getResponseCode();
            IdentityKit.cookies().harvest(url, conn); // v6.0：Cookie 自动应答
            if (code >= 400) throw new IOException("HTTP " + code + " : " + url);
            InputStream in = conn.getInputStream();
            byte[] buf = new byte[BUF_SIZE];
            long written = 0;
            int n;
            while ((n = in.read(buf)) != -1) {
                if (token != null && token.cancelled) {
                    in.close();
                    throw new CanceledException("用户取消");
                }
                out.write(buf, 0, n);
                written += n;
                if (token != null) token.touch(); // v4.7：字节流动保活
            }
            in.close();
            return written;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static HttpURLConnection open(String url, String pageUrl, RequestKit req) throws IOException {
        RequestKit r = req == null ? RequestKit.defaults() : req;
        URL u = new URL(url);
        String host = u.getHost();
        int port = u.getPort();
        boolean https = "https".equalsIgnoreCase(u.getProtocol());
        HttpURLConnection conn = null;

        // v6.0 公共 DNS 兜底（电脑版 v1.0.17 口径）：本机/运营商 DNS 解析不了域名时，
        // 用 UDP 查公共 DNS 拿 IPv4 直连；站点看到的 Host 头与 HTTPS SNI 仍是原域名，
        // 证书校验不受影响。系统 DNS 正常时完全走原路径，零额外开销。
        if (!DnsKit.isIpLiteral(host) && DnsKit.systemResolveCached(host) == null) {
            String ip = DnsKit.publicDns(host);
            if (ip != null) {
                if (https) {
                    HttpsURLConnection h = (HttpsURLConnection) u.openConnection();
                    // 自定义 SSLSocketFactory：TCP 连到公共 DNS 的 IP，TLS 握手/SNI 仍用原域名
                    h.setSSLSocketFactory(new DnsSslSocketFactory(ip, port > 0 ? port : 443, host, TIMEOUT));
                    conn = h;
                } else {
                    String file = u.getFile();
                    String ipUrl = u.getProtocol() + "://" + ip + (port > 0 ? ":" + port : "")
                            + (file == null ? "" : file);
                    conn = (HttpURLConnection) new URL(ipUrl).openConnection();
                    conn.setRequestProperty("Host", host + (port > 0 ? ":" + port : ""));
                }
            }
        }
        if (conn == null) conn = (HttpURLConnection) u.openConnection();
        configure(conn, url, pageUrl, r);
        return conn;
    }

    private static void configure(HttpURLConnection conn, String url, String pageUrl, RequestKit r) {
        conn.setInstanceFollowRedirects(true);
        conn.setConnectTimeout(TIMEOUT);
        conn.setReadTimeout(TIMEOUT);
        conn.setRequestProperty("User-Agent", r.userAgent());
        String referer = r.effectiveReferer(pageUrl);
        if (referer != null && !referer.isEmpty()) conn.setRequestProperty("Referer", referer);
        // v6.9：跨站 HLS 的来源校验。猫抓 requestHeaders 里带 origin 时，
        // 裸请求会因 CDN 校验来源被 403；只发用户浏览器本来就有的那个值。
        if (r.origin() != null && !r.origin().isEmpty()) conn.setRequestProperty("Origin", r.origin());
        // v6.0 Cookie 自动应答：用户填的 Cookie 优先，否则带上本域名已收集的 cookie。
        // 影视站 503 + Set-Cookie 的校验页，靠二次请求自动携带 cookie 即可通过（电脑版口径）。
        String cookie = r.cookie();
        if (cookie == null || cookie.trim().isEmpty()) cookie = IdentityKit.cookies().headerFor(url);
        if (cookie != null && !cookie.trim().isEmpty()) conn.setRequestProperty("Cookie", cookie);
        conn.setRequestProperty("Accept", "*/*");
        conn.setRequestProperty("Connection", "keep-alive");
    }

    /**
     * v6.0：把「连接目标 IP」与「TLS 身份域名」分离——电脑版 _FallbackHTTPSHandler 的做法。
     * URL 保持原域名，HttpsURLConnection 的证书校验与 Host 头都不变，只有底层 TCP 连到公共 DNS 的 IP；
     * SNI 显式设成原域名，避免 CDN 因 SNI=IP 返回默认证书导致握手失败。
     */
    private static final class DnsSslSocketFactory extends SSLSocketFactory {
        private final SSLSocketFactory delegate = (SSLSocketFactory) SSLSocketFactory.getDefault();
        private final String ip;
        private final String host;
        private final int port;
        private final int timeout;

        DnsSslSocketFactory(String ip, int port, String host, int timeout) {
            this.ip = ip; this.port = port; this.host = host; this.timeout = timeout;
        }

        private Socket raw() throws IOException {
            Socket s = new Socket();
            s.connect(new InetSocketAddress(ip, port), timeout);
            s.setSoTimeout(timeout);
            return s;
        }

        private Socket wrap(Socket raw) throws IOException {
            SSLSocket ssl = (SSLSocket) delegate.createSocket(raw, host, port, true);
            ssl.setSoTimeout(timeout);
            try {
                SSLParameters p = ssl.getSSLParameters();
                p.setServerNames(Collections.singletonList(new SNIHostName(host)));
                ssl.setSSLParameters(p);
            } catch (Throwable ignored) { }
            return ssl;
        }

        @Override public Socket createSocket() throws IOException { return wrap(raw()); }
        @Override public Socket createSocket(String h, int p) throws IOException { return wrap(raw()); }
        @Override public Socket createSocket(String h, int p, InetAddress lh, int lp) throws IOException { return wrap(raw()); }
        @Override public Socket createSocket(InetAddress h, int p) throws IOException { return wrap(raw()); }
        @Override public Socket createSocket(InetAddress h, int p, InetAddress lh, int lp) throws IOException { return wrap(raw()); }
        @Override public Socket createSocket(Socket s, String h, int p, boolean autoClose) throws IOException {
            return delegate.createSocket(s, h, p, autoClose);
        }
        @Override public String[] getDefaultCipherSuites() { return delegate.getDefaultCipherSuites(); }
        @Override public String[] getSupportedCipherSuites() { return delegate.getSupportedCipherSuites(); }
    }

    /** 直链下载进度回调（written=已写字节，total=预计总字节，未知为 0）。 */
    public interface Progress {
        void onProgress(long written, long total);
    }

    /**
     * v6.0：直链视频流式下载到文件，支持 HTTP Range 断点续传（电脑版 download_to_file 口径）。
     * 重跑时按已落盘字节发 Range；服务器忽略 Range 返回 200 就从头重写，避免拼出损坏文件；
     * 416 表示已下载完整。网络错误按既有退避重试，用户取消立即停止。
     */
    public static long downloadDirectToFile(String url, String referer, File target,
                                            CancelToken token, RequestKit req,
                                            Progress progress) throws IOException {
        if (token != null && token.cancelled) throw new CanceledException("用户取消");
        File parent = target.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        IOException last = null;
        for (int attempt = 0; attempt <= MAX_RETRIES; attempt++) {
            if (token != null && token.cancelled) throw new CanceledException("用户取消");
            if (attempt > 0) {
                long delay = backoffMs(attempt - 1);
                long remain = delay;
                while (remain > 0) {
                    if (token != null) {
                        if (token.cancelled) throw new CanceledException("用户取消");
                        token.touch();
                    }
                    long step = Math.min(remain, 200);
                    try { Thread.sleep(step); } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        throw new CanceledException("用户取消");
                    }
                    remain -= step;
                }
            }
            long offset = target.exists() ? target.length() : 0;
            HttpURLConnection conn = null;
            try {
                conn = open(url, referer, req);
                if (offset > 0) conn.setRequestProperty("Range", "bytes=" + offset + "-");
                if (token != null) token.attachConnection(conn);
                int code = conn.getResponseCode();
                IdentityKit.cookies().harvest(url, conn);
                int mode = rangeMode(code, offset);
                if (mode == 2) return offset; // 416：已下载完整
                if (mode < 0) throw new IOException("HTTP " + code + " : " + url);
                if (mode == 0) offset = 0;    // 服务器忽略 Range：从头重写
                String len = conn.getHeaderField("Content-Length");
                long total = 0;
                if (len != null && len.matches("\\d+")) total = offset + Long.parseLong(len);
                long written = offset;
                try (InputStream in = conn.getInputStream();
                     OutputStream out = new FileOutputStream(target, mode == 1)) {
                    byte[] buf = new byte[BUF_SIZE];
                    int n;
                    while ((n = in.read(buf)) != -1) {
                        if (token != null && token.cancelled) throw new CanceledException("用户取消");
                        out.write(buf, 0, n);
                        written += n;
                        if (token != null) token.touch();
                        if (progress != null) progress.onProgress(written, total);
                    }
                }
                return written;
            } catch (CanceledException ce) {
                throw ce;
            } catch (IOException e) {
                last = e;
                if (!isRetryable(e) || attempt == MAX_RETRIES) throw e;
                if (token != null) token.retries++;
            } finally {
                if (token != null) token.detachConnection();
                if (conn != null) conn.disconnect();
            }
        }
        throw last != null ? last : new IOException("直链下载失败：" + url);
    }

    /** 返回 0=从头写、1=追加、2=已完整、-1=错误；纯函数便于自检。 */
    public static int rangeMode(int status, long offset) {
        if (status == 416 && offset > 0) return 2;
        if (status >= 400) return -1;
        if (offset > 0 && status == 200) return 0; // 忽略 Range，不能追加
        return offset > 0 ? 1 : 0;
    }

    /** 取消标记与网络压力信号，线程间共享。 */
    public static final class CancelToken {
        public volatile boolean cancelled = false;
        /** 本批次累计发生的网络重试次数，供自适应并发窗口判断是否需要降速。 */
        public volatile int retries = 0;

        /** v4.7：网络层最后活动时间（毫秒）。只要还有字节在传输、或还在积极重试，就刷新此值。
         *  看门狗据此判断任务存活，避免"慢站/大段单个分段要下十几分钟但没有一段完成"被误判
         *  "N 分钟无进展"而误杀——这是 0797dq 下载 20 分钟仍被跳过的根因。 */
        public volatile long lastActivityMs = System.currentTimeMillis();

        /** v4.7：网络层有活动即刷新存活时间（每读到一段字节、每次重试等待都调用）。 */
        public void touch() { lastActivityMs = System.currentTimeMillis(); }

        /** v3.4：当前正在进行的连接。取消时强制断开，避免阻塞在 read 上等 20 秒超时。 */
        private volatile HttpURLConnection currentConn;

        void attachConnection(HttpURLConnection conn) {
            this.currentConn = conn;
            // 若取消发生在连接建立之前/期间，立即断开刚登记的连接
            if (cancelled) { try { conn.disconnect(); } catch (Throwable ignored) { } }
        }

        void detachConnection() { this.currentConn = null; }

        /** 置取消标记并立即断开当前连接，让阻塞的 read/getResponseCode 马上抛异常。 */
        public void cancel() {
            cancelled = true;
            HttpURLConnection c = currentConn;
            if (c != null) { try { c.disconnect(); } catch (Throwable ignored) { } }
        }
    }

    /** 取消异常。 */
    public static final class CanceledException extends IOException {
        public CanceledException(String msg) { super(msg); }
    }
}
