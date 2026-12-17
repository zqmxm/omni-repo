package com.zqmxm.videodl;

import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 四身份 UA 轮换 + Cookie 自动应答（纯 Java，便于本地自检）。
 *
 * <p>移植电脑版 v1.0.17：部分影视站对桌面 UA 返回「审核中」屏蔽页，只对手机 UA 返回真实页；
 * 还有站点首次请求返回 503 + Set-Cookie 下发校验 cookie，浏览器带 cookie 二次请求即通过。
 * 安卓版以前只有内置移动端 UA 且不存 cookie，于是停在屏蔽页/验证页，日志表现为"抓不到地址"。</p>
 *
 * <p>优先级：用户在「高级：请求头」里填的 UA / Cookie 永远排第一且不被覆盖；
 * 自动轮换与 cookie jar 只在用户留空时补位，保证老用户零感知。</p>
 */
public final class IdentityKit {
    private IdentityKit() {}

    public static final String UA_PC =
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36";
    public static final String UA_MOBILE =
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
            + "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1";
    public static final String UA_ANDROID =
            "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
            + "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36";
    public static final String UA_WECHAT =
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
            + "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.40";

    /** 抓网页时依次尝试的身份，口径与电脑版 PAGE_UAS 一致（桌面→各种手机）。 */
    public static final String[] PAGE_UAS = {UA_PC, UA_MOBILE, UA_ANDROID, UA_WECHAT};

    /**
     * 生成本次抓页的 UA 候选序列：用户自定义 UA 优先，其后补内置四身份（去重）。
     * 用户留空时第一项就是原有内置移动端 UA，老行为不变。
     */
    public static String[] identities(RequestKit req) {
        RequestKit r = req == null ? RequestKit.defaults() : req;
        List<String> out = new ArrayList<>();
        addDistinct(out, r.userAgent());
        for (String ua : PAGE_UAS) addDistinct(out, ua);
        return out.toArray(new String[0]);
    }

    private static void addDistinct(List<String> list, String s) {
        if (s == null || s.trim().isEmpty()) return;
        for (String x : list) if (x.equals(s)) return;
        list.add(s);
    }

    /** 全局 cookie jar：按域名隔离，不会把 A 站的 cookie 带给 B 站。 */
    private static final CookieJar JAR = new CookieJar();

    public static CookieJar cookies() { return JAR; }

    public static final class CookieJar {
        private final ConcurrentHashMap<String, Map<String, String>> byHost = new ConcurrentHashMap<>();

        /** 域名 key：去端口、小写。 */
        private static String key(String urlOrHost) {
            if (urlOrHost == null) return "";
            String h = urlOrHost;
            try {
                if (h.contains("://")) h = new URL(h).getHost();
            } catch (Exception ignored) { }
            int colon = h.lastIndexOf(':');
            if (colon > 0 && !h.contains("]")) h = h.substring(0, colon);
            return h.trim().toLowerCase(Locale.US);
        }

        /** 从响应头 Set-Cookie 收集 cookie；4xx/5xx 的验证页响应同样会调用（电脑版口径）。 */
        public void harvest(String url, HttpURLConnection conn) {
            if (conn == null) return;
            try {
                List<String> raw = null;
                // 不同 JDK/Android 实现会把头名规范化成 Set-Cookie / Set-cookie / set-cookie
                for (java.util.Map.Entry<String, List<String>> e : conn.getHeaderFields().entrySet()) {
                    if (e.getKey() != null && "set-cookie".equalsIgnoreCase(e.getKey())) {
                        raw = e.getValue();
                        break;
                    }
                }
                if (raw == null) return;
                String host = key(url);
                if (host.isEmpty()) return;
                Map<String, String> jar = byHost.computeIfAbsent(host, k -> new LinkedHashMap<>());
                synchronized (jar) {
                    for (String line : raw) {
                        if (line == null) continue;
                        String pair = line.split(";", 2)[0].trim();
                        int eq = pair.indexOf('=');
                        if (eq <= 0) continue;
                        String name = pair.substring(0, eq).trim();
                        String value = pair.substring(eq + 1).trim();
                        if (name.isEmpty() || name.indexOf(' ') >= 0) continue;
                        jar.put(name, value); // 同名后到覆盖（站点刷新校验 cookie 的常见行为）
                    }
                }
            } catch (Throwable ignored) { }
        }

        /** 拼出该 URL 应携带的 Cookie 头；没有则返回 null。 */
        public String headerFor(String url) {
            Map<String, String> jar = byHost.get(key(url));
            if (jar == null) return null;
            StringBuilder sb = new StringBuilder();
            synchronized (jar) {
                for (Map.Entry<String, String> e : jar.entrySet()) {
                    if (sb.length() > 0) sb.append("; ");
                    sb.append(e.getKey()).append('=').append(e.getValue());
                }
            }
            return sb.length() == 0 ? null : sb.toString();
        }

        /** 供自检/诊断读取。 */
        public String get(String host, String name) {
            Map<String, String> jar = byHost.get(key(host));
            if (jar == null) return null;
            synchronized (jar) { return jar.get(name); }
        }

        /** 供自检注入，也便于换批次时清理。 */
        public void put(String host, String name, String value) {
            Map<String, String> jar = byHost.computeIfAbsent(key(host), k -> new LinkedHashMap<>());
            synchronized (jar) { jar.put(name, value); }
        }

        public void clear() { byHost.clear(); }
    }
}
