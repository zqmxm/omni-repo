package com.zqmxm.videodl;

import java.io.UnsupportedEncodingException;
import java.net.URLDecoder;
import java.util.ArrayList;
import java.util.List;

/**
 * v6.9：把「猫抓 cat-catch 扩展」给出的信息直接变成 APP 能用的下载地址 + 请求头。
 *
 * <p>猫抓在播放页抓到 m3u8 后，常给出一条形如
 * {@code chrome-extension://<id>/m3u8.html?url=<编码后的播放列表>&title=...&requestHeaders={"origin":..,"referer":..}}
 * 的内部页面地址。它不是视频地址，直接粘进 APP 必然失败；但里面恰好带着
 * 站点防盗链校验所需的 origin / referer，以及真实播放列表地址。</p>
 *
 * <p>本类只做解析与拼装，不发起任何网络请求、不绕过任何访问控制：
 * 用到的都是用户自己浏览器里已经产生的公开请求头。纯 Java，便于本地自检。</p>
 */
public final class CatLinkKit {
    private CatLinkKit() {}

    /** 一条解析结果。 */
    public static final class Info {
        /** 真实可下载的播放列表地址（已 URL 解码）。 */
        public final String url;
        /** 扩展页给出的 origin，可能为 null。 */
        public final String origin;
        /** 扩展页给出的 referer，可能为 null。 */
        public final String referer;
        /** 发起页（initiator），可能为 null。 */
        public final String initiator;
        /** 建议文件名，可能为 null。 */
        public final String filename;
        /** 视频标题，可能为 null。 */
        public final String title;

        Info(String url, String origin, String referer, String initiator,
             String filename, String title) {
            this.url = url;
            this.origin = origin;
            this.referer = referer;
            this.initiator = initiator;
            this.filename = filename;
            this.title = title;
        }

        /** 是否解析出了可用地址。 */
        public boolean valid() { return url != null && url.startsWith("http"); }

        /** 最合适的来源头：优先 requestHeaders.origin，退回 initiator，再退回从 url 推的 origin。 */
        public String bestOrigin() {
            if (origin != null && !origin.isEmpty()) return origin;
            if (initiator != null && !initiator.isEmpty()) return initiator;
            return originOf(url);
        }

        public String bestReferer() {
            if (referer != null && !referer.isEmpty()) return referer;
            String o = bestOrigin();
            return o == null ? null : o + "/";
        }
    }

    /** 是否为猫抓扩展的内部页面地址。 */
    public static boolean isExtensionPage(String s) {
        return s != null && (s.startsWith("chrome-extension://") || s.startsWith("moz-extension://"))
                && s.contains("/m3u8.html");
    }

    /**
     * v6.9：是否为 HLS 的加密密钥地址（如 {@code ..._key?cdnId=6}）。
     * 它不是视频，粘进 APP 会失败；下载引擎解析到 EXT-X-KEY 时会自动去取。
     */
    public static boolean isKeyUrl(String url) {
        if (url == null) return false;
        String path = url.toLowerCase(java.util.Locale.US);
        int q = path.indexOf('?');
        if (q > 0) path = path.substring(0, q);
        return path.endsWith("_key") || path.contains("/key/") || path.endsWith(".key");
    }

    /**
     * v7.0：从带时效签名的地址里找出 10 位秒级时间戳（如 /1797348600/）。
     * 这类地址常见于视频 CDN 的 HLS 播放列表，过期后补什么请求头都会 403。
     * 找不到返回 -1。只做字符串解析，不发起任何请求。
     */
    public static long signedAt(String url) {
        if (url == null) return -1;
        long nowSec = System.currentTimeMillis() / 1000L;
        for (String part : url.split("[/=?&]")) {
            if (part.length() != 10) continue;
            long v = -1;
            try { v = Long.parseLong(part); } catch (NumberFormatException ignored) { continue; }
            // 只认「现在前后一年内」的秒级时间戳，避免把 ID / 端口号误判成时间
            if (v > nowSec - 365L * 86400L && v < nowSec + 365L * 86400L) return v;
        }
        return -1;
    }

    /**
     * v7.1：从用户粘贴的「任意猫抓片段」里提取来源站根地址（scheme://host[:port]）。
     * 优先取 initiator= / "origin" 后面的那个；找不到再取第一个 URL 的根。
     * 只做字符串解析，不发起请求；调用方需自行确认文本确实来自猫抓，避免把播放列表域名误当来源站。
     */
    public static String siteRootFrom(String text) {
        if (text == null || text.isEmpty()) return null;
        String s;
        try { s = URLDecoder.decode(text, "UTF-8"); }
        catch (Exception e) { s = text; }
        java.util.regex.Pattern p = java.util.regex.Pattern.compile("https?://[^\\s\"'&<>\\\\,]+");
        for (String key : new String[]{"initiator=", "\"origin\""}) {
            int i = s.indexOf(key);
            if (i < 0) continue;
            java.util.regex.Matcher m = p.matcher(s.substring(i));
            if (m.find()) {
                String r = originOf(m.group());
                if (r != null) return r;
            }
        }
        java.util.regex.Matcher m = p.matcher(s);
        if (m.find()) return originOf(m.group());
        return null;
    }

    /** v7.1：这段文本是否带猫抓的来源信息，值得自动提取来源站。 */
    public static boolean hasCatSourceInfo(String text) {
        return text != null && (text.contains("chrome-extension://")
                || text.contains("initiator=") || text.contains("requestHeaders"));
    }

    /**
     * v7.2：只在文本确实带猫抓来源信息（initiator / requestHeaders / 扩展链接）时才提取来源站。
     * 剪贴板里只有 m3u8 播放列表时返回 null —— 否则会把 CDN 域名误当成发起站，
     * 填出「Origin = 播放列表自己」这种同域头，跨站校验依然 403。
     */
    public static String catSourceRootFrom(String text) {
        if (!hasCatSourceInfo(text)) return null;
        return siteRootFrom(text);
    }

    /** v7.2：比较两个根地址是否同站（忽略大小写与尾斜杠）。 */
    public static boolean sameSite(String a, String b) {
        if (a == null || b == null) return false;
        return a.replaceAll("/+$", "").equalsIgnoreCase(b.replaceAll("/+$", ""));
    }

    /** v7.0：生成可读的时效提示；无签名时返回 null。 */
    public static String signatureHint(String url) {
        long t = signedAt(url);
        if (t < 0) return null;
        long ageSec = System.currentTimeMillis() / 1000L - t;
        String when = new java.text.SimpleDateFormat("MM-dd HH:mm:ss", java.util.Locale.CHINA)
                .format(new java.util.Date(t * 1000L));
        String age = ageSec < 60 ? ageSec + " 秒"
                : ageSec < 3600 ? (ageSec / 60) + " 分钟" : (ageSec / 3600) + " 小时";
        String warn = ageSec > 20 * 60
                ? "，很可能已过期（补请求头也没用，请回浏览器重新点一次播放，抓一份新地址）"
                : ageSec > 5 * 60 ? "，时效偏长，建议重新抓一份新地址" : "，仍在新鲜期";
        return "地址签发于 " + when + "，已过 " + age + warn;
    }

    /** 取 URL 的 scheme://host[:port] 作为 origin。 */
    public static String originOf(String url) {
        if (url == null) return null;
        int scheme = url.indexOf("://");
        if (scheme < 0) return null;
        int start = scheme + 3;
        int slash = url.indexOf('/', start);
        if (slash < 0) slash = url.length();
        int q = url.indexOf('?', start);
        if (q > 0 && q < slash) slash = q;
        if (slash <= start) return null;
        return url.substring(0, slash);
    }

    /** 解析一条猫抓扩展链接；不是扩展页时返回 null。 */
    public static Info parse(String raw) {
        if (!isExtensionPage(raw)) return null;
        String q = raw.substring(raw.indexOf('?') + 1);
        String url = decode(param(q, "url"));
        String initiator = decode(param(q, "initiator"));
        String filename = decode(param(q, "filename"));
        String title = decode(param(q, "title"));
        String headersJson = decode(param(q, "requestHeaders"));
        String origin = jsonString(headersJson, "origin");
        String referer = jsonString(headersJson, "referer");
        if (origin == null || origin.isEmpty()) origin = originOf(initiator);
        return new Info(url, origin, referer, emptyToNull(initiator),
                emptyToNull(filename), emptyToNull(title));
    }

    /**
     * 把用户输入里可能混着的猫抓扩展链接，全部替换成真实播放列表地址。
     * 同时返回合并后的来源头（用于自动写进「高级：请求头」）。
     */
    public static final class Batch {
        public final String text;
        public final String origin;
        public final String referer;
        public final int converted;
        Batch(String text, String origin, String referer, int converted) {
            this.text = text; this.origin = origin; this.referer = referer; this.converted = converted;
        }
    }

    /** 逐行处理：扩展链接换成真实 url，其余原样保留；顺带收集 origin/referer。 */
    public static Batch normalize(String text) {
        if (text == null || text.isEmpty()) return new Batch("", null, null, 0);
        StringBuilder sb = new StringBuilder();
        String origin = null, referer = null;
        int n = 0;
        for (String line : text.split("\\r?\\n")) {
            String t = line.trim();
            Info info = parse(t);
            if (info != null && info.valid()) {
                sb.append(info.url);
                if (info.origin != null) origin = info.origin;
                if (info.referer != null) referer = info.referer;
                if (info.initiator != null && origin == null) origin = info.initiator;
                n++;
            } else if (isExtensionPage(t)) {
                // 扩展页但没解出 url：整行丢弃并提示，避免把无效串加进队列
                n++;
            } else {
                sb.append(t);
            }
            sb.append('\n');
        }
        return new Batch(sb.toString(), origin, referer, n);
    }

    /** 从一段文本里挑出所有可下载的真实地址（含变体播放列表），供诊断用。 */
    public static List<String> mediaUrls(String text) {
        List<String> out = new ArrayList<>();
        if (text == null) return out;
        for (String line : text.split("\\r?\\n")) {
            String t = line.trim();
            Info info = parse(t);
            String u = info != null ? info.url : t;
            if (u != null && u.startsWith("http")
                    && (UrlKit.isM3u8(u) || UrlKit.isDirectVideo(u))) out.add(u);
        }
        return out;
    }

    private static String param(String query, String key) {
        if (query == null) return null;
        for (String part : query.split("&")) {
            int eq = part.indexOf('=');
            if (eq < 0) continue;
            if (part.substring(0, eq).equals(key)) {
                return eq + 1 <= part.length() ? part.substring(eq + 1) : "";
            }
        }
        return null;
    }

    private static String jsonString(String json, String key) {
        if (json == null) return null;
        String needle = "\"" + key + "\"";
        int i = json.indexOf(needle);
        if (i < 0) return null;
        int colon = json.indexOf(':', i + needle.length());
        if (colon < 0) return null;
        int q1 = json.indexOf('"', colon + 1);
        if (q1 < 0) return null;
        int q2 = json.indexOf('"', q1 + 1);
        if (q2 < 0) return null;
        return json.substring(q1 + 1, q2).replace("\\/", "/");
    }

    private static String decode(String s) {
        if (s == null) return null;
        try { return URLDecoder.decode(s, "UTF-8"); }
        catch (UnsupportedEncodingException e) { return s; }
        catch (IllegalArgumentException e) { return s; }
    }

    private static String emptyToNull(String s) {
        return s == null || s.isEmpty() ? null : s;
    }
}
