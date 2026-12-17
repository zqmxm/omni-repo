package com.zqmxm.videodl;

import java.net.URI;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 网址工具：相对地址补全 + 从网页源码里找出 m3u8 / mp4 地址。
 *
 * <p>纯 Java 实现，不依赖 Android，便于本地自检。</p>
 *
 * <p>v6.0 移植电脑版 v1.0.17 urlkit.py 的站点适配：iframe/video 标签、base64/atob 藏地址、
 * 统一反转义、抓址失败诊断；修掉 m3u8 查询参数里带 .mp4 被误判成直链的问题。</p>
 */
public final class UrlKit {
    private UrlKit() {}

    /** 带引号/转义的 http(s) 直链（含 m3u8 或常见视频后缀）。 */
    private static final Pattern DIRECT_RE = Pattern.compile(
            "(?i)https?://[^\\s\"'<>,;\\)]+(?:\\.m3u8|\\.mp4|\\.webm|\\.mkv|\\.flv)[^\\s\"'<>,;\\)]*");
    private static final Pattern PROTO_REL_RE = Pattern.compile(
            "(?i)(?<!:)//[^\\s\"'<>,;\\)]+(?:\\.m3u8|\\.mp4|\\.webm|\\.mkv|\\.flv)[^\\s\"'<>,;\\)]*");
    private static final Pattern PLAYER_RE = Pattern.compile(
            "(?i)[\"']?(?:play_?url|video_?url|m3u8_?url|url|link)[\"']?\\s*[:=]\\s*[\"'](https?://[^\"']+)[\"']");
    private static final Pattern QUOTED_M3U8_RE = Pattern.compile("(?i)[\"']([^\"']*\\.m3u8[^\\\"']*)[\"']");
    /** v6.0：很多站把播放器放在独立 iframe / video 标签里（相对路径常见）。 */
    private static final Pattern IFRAME_RE = Pattern.compile(
            "(?i)<iframe[^>]+src\\s*=\\s*[\"']([^\"']+)[\"']");
    private static final Pattern VIDEO_SRC_RE = Pattern.compile(
            "(?i)<video[^>]*?(?:src|data-src|data-url)\\s*=\\s*[\"']([^\"']+)[\"']", Pattern.DOTALL);
    private static final Pattern SOURCE_SRC_RE = Pattern.compile(
            "(?i)<source[^>]*?(?:src|data-src)\\s*=\\s*[\"']([^\"']+)[\"']", Pattern.DOTALL);
    /** v6.0：JS 里 atob("...") 或一长串 base64 字符串藏 m3u8。 */
    private static final Pattern ATOB_RE = Pattern.compile(
            "(?i)atob\\s*\\(\\s*[\"']([A-Za-z0-9+/=]{16,})[\"']\\s*\\)");
    private static final Pattern B64_STR_RE = Pattern.compile("[\"']([A-Za-z0-9+/]{40,}={0,2})[\"']");

    /** 把 m3u8 里常见的相对地址补全成绝对地址。 */
    public static String resolve(String base, String ref) {
        if (ref == null || ref.trim().isEmpty()) return base;
        ref = ref.trim();
        try {
            // 已经带协议（http/https）的直接用
            if (ref.matches("(?i)^https?://.*")) return ref;
            // 协议相对地址 //host/path
            if (ref.startsWith("//")) {
                String scheme = new URL(base).getProtocol();
                return scheme + ":" + ref;
            }
            return new URL(new URL(base), ref).toString();
        } catch (Exception e) {
            // base 或 ref 异常时做一次保守兜底
            if (ref.startsWith("/") && base.matches("(?i)^https?://.*")) {
                try {
                    URL u = new URL(base);
                    return u.getProtocol() + "://" + u.getHost() + ref;
                } catch (Exception ignored) { }
            }
            return ref;
        }
    }

    /**
     * 判断一个地址是不是 m3u8 播放列表。
     *
     * <p>v6.5：除传统 {@code .m3u8} 后缀外，识别「无文件后缀的 HLS API 地址」——
     * 猫抓能从某些站点（如字节系 CDN）抓到形如
     * {@code https://cdn/api/v2/.../hls/m3u8/<hash>/<ts>/<sign>_play?cdnId=6&variant=master}
     * 的地址：路径里是 {@code /hls/m3u8/} 目录段、结尾 {@code _play}、query 带
     * {@code variant=master}，但整个 URL 没有 {@code .m3u8} 后缀。旧版 {@code isM3u8}
     * 只认后缀，会把这类地址当成普通网页去「抓页面源码」，从而下载失败。判据刻意收窄：
     * 必须同时命中一个 HLS 路径段和一个强播放特征，避免误伤普通网页/API。</p>
     */
    public static boolean isM3u8(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        if (u.contains(".m3u8")) return true;
        return looksLikeHlsApi(u);
    }

    /**
     * v6.5：识别无 {@code .m3u8} 后缀、但形态明确是 HLS 播放列表 API 的地址。
     * 需要同时满足：① 有 http(s) 开头；② HLS 路径段（/hls/ 或 /m3u8/ 目录）；
     * ③ 强播放特征（variant=master / variant=media / _play 结尾 / 路径以 m3u8 结尾）。
     */
    public static boolean looksLikeHlsApi(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        if (!u.startsWith("http://") && !u.startsWith("https://")) return false;
        String path = u.contains("?") ? u.substring(0, u.indexOf('?')) : u;
        String query = u.contains("?") ? u.substring(u.indexOf('?') + 1) : "";
        boolean hlsPath = path.contains("/hls/") || path.contains("/m3u8/") || path.endsWith("/m3u8");
        if (!hlsPath) return false;
        boolean playHint = query.contains("variant=master") || query.contains("variant=media")
                || path.endsWith("_play") || path.endsWith("/index") || query.contains("m3u8=");
        return playHint;
    }

    /** 判断一个地址是不是常见直链视频。v6.0：m3u8 优先，避免 query 里带 .mp4 被误判。 */
    public static boolean isDirectVideo(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        if (u.contains(".m3u8")) return false;
        return u.contains(".mp4") || u.contains(".webm") || u.contains(".mkv") || u.contains(".flv");
    }

    /** v6.0：直链实际容器后缀，供保存时按原格式透传（不重编码）。 */
    public static String directExt(String url) {
        if (url == null) return "mp4";
        int q = url.indexOf('?');
        String u = (q > 0 ? url.substring(0, q) : url).toLowerCase(Locale.US);
        if (u.endsWith(".m4v") || u.endsWith(".mov")) return "mp4";
        for (String e : new String[]{"webm", "mkv", "flv", "ts"}) if (u.endsWith("." + e)) return e;
        return "mp4";
    }

    /** v6.0：还原网页/JS 里常见的转义写法（电脑版 _unescape 口径）。 */
    public static String unescape(String s) {
        if (s == null) return "";
        return s.replace("\\/", "/").replace("&amp;", "&")
                .replace("\\u002F", "/").replace("\\u002f", "/")
                .replace("\\u003A", ":").replace("\\u003a", ":")
                .replace("\\u003D", "=").replace("\\u003d", "=")
                .replace("\\u003F", "?").replace("\\u003f", "?")
                .replace("\\u0026", "&")
                .replace("\\x2f", "/").replace("\\x2F", "/");
    }

    /**
     * 从网页 HTML / JS 源码里找出候选视频地址。
     * 兼顾常见写法：带引号的、被 JS 转义的（\/）、&amp;、单引号拼接等；
     * v6.0 追加 iframe/video/source 标签与 base64/atob 藏地址。
     * 返回顺序：m3u8 优先，其次直链视频；已去重。
     */
    public static List<String> extractCandidates(String html, String pageUrl) {
        LinkedHashSet<String> found = new LinkedHashSet<>();
        if (html == null) return new ArrayList<>(found);
        String text = unescape(html);

        Matcher m = DIRECT_RE.matcher(text);
        while (m.find()) {
            String u = cleanTail(m.group());
            if (!u.isEmpty()) found.add(u);
        }
        Matcher m2 = PROTO_REL_RE.matcher(text);
        while (m2.find()) {
            String u = cleanTail(m2.group());
            if (!u.isEmpty()) found.add(resolve(pageUrl, u));
        }

        // v6.0：iframe / video / source 标签里的地址（相对路径补全），只收视频类地址
        for (String tagUrl : tagUrls(text, pageUrl)) {
            if (isM3u8(tagUrl) || isDirectVideo(tagUrl)) found.add(tagUrl);
        }

        // v6.0：atob("...") / 长 base64 字符串里的地址，解码后再跑一遍直链匹配
        for (String b64 : base64Values(text)) {
            String decoded = decodeBase64Text(b64);
            if (decoded == null) continue;
            Matcher dm = DIRECT_RE.matcher(decoded);
            while (dm.find()) {
                String u = cleanTail(dm.group());
                if (!u.isEmpty()) found.add(u);
            }
        }

        // m3u8 排前面
        List<String> m3u8 = new ArrayList<>();
        List<String> others = new ArrayList<>();
        for (String u : found) {
            if (isM3u8(u)) m3u8.add(u); else others.add(u);
        }
        m3u8.addAll(others);
        return m3u8;
    }

    /** 收集 iframe/video/source 标签 src 类地址，反转义 + 补全相对路径。 */
    private static List<String> tagUrls(String text, String pageUrl) {
        LinkedHashSet<String> out = new LinkedHashSet<>();
        for (Pattern p : new Pattern[]{IFRAME_RE, VIDEO_SRC_RE, SOURCE_SRC_RE}) {
            Matcher m = p.matcher(text);
            while (m.find()) {
                String u = cleanTail(unescape(m.group(1)));
                if (!u.isEmpty()) out.add(resolve(pageUrl, u));
            }
        }
        return new ArrayList<>(out);
    }

    /** 收集 atob(...) 与长 base64 字符串候选。 */
    private static List<String> base64Values(String text) {
        List<String> out = new ArrayList<>();
        Matcher a = ATOB_RE.matcher(text);
        while (a.find()) out.add(a.group(1));
        Matcher b = B64_STR_RE.matcher(text);
        while (b.find()) out.add(b.group(1));
        return out;
    }

    /** 纯 Java 实现的 base64 解码（minSdk 24 没有 java.util.Base64），只接受能解出 URL 线索的文本。 */
    public static String decodeBase64Text(String value) {
        if (value == null || value.length() < 16) return null;
        String v = value.trim();
        StringBuilder norm = new StringBuilder();
        for (int i = 0; i < v.length(); i++) {
            char c = v.charAt(i);
            if (c == '=') continue; // 填充位可忽略，按有效字符数裁到 4 的倍数即可
            if (val(c) >= 0) norm.append(c);
        }
        int cut = norm.length() % 4;
        if (cut != 0) norm.setLength(norm.length() - cut);
        if (norm.length() < 12) return null;
        try {
            byte[] raw = decodeBase64(norm.toString());
            String s = new String(raw, "UTF-8");
            String low = s.toLowerCase(Locale.US);
            if (low.contains("http") || low.contains(".m3u8")) return s;
        } catch (Throwable ignored) { }
        return null;
    }

    private static int val(char c) {
        if (c >= 'A' && c <= 'Z') return c - 'A';
        if (c >= 'a' && c <= 'z') return c - 'a' + 26;
        if (c >= '0' && c <= '9') return c - '0' + 52;
        if (c == '+') return 62;
        if (c == '/') return 63;
        return -1;
    }

    private static byte[] decodeBase64(String s) {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        int acc = 0, bits = 0;
        for (int i = 0; i < s.length(); i++) {
            int v = val(s.charAt(i));
            if (v < 0) continue;
            acc = (acc << 6) | v;
            bits += 6;
            if (bits >= 8) {
                bits -= 8;
                out.write((acc >> bits) & 0xFF);
            }
        }
        return out.toByteArray();
    }

    /** v6.1：供 PageScanKit 复用同一套尾部清理口径。 */
    public static String cleanTailPublic(String u) { return cleanTail(u); }

    /** 去掉地址尾部常见的标点噪声。 */
    private static String cleanTail(String u) {
        if (u == null) return "";
        u = u.trim();
        while (!u.isEmpty()) {
            char c = u.charAt(u.length() - 1);
            if (c == '\\' || c == ')' || c == ']' || c == '}' || c == ',') {
                u = u.substring(0, u.length() - 1);
            } else {
                break;
            }
        }
        // 去掉 m3u8 后面的查询串里可能粘连的引号片段已由正则排除，这里只处理孤立问号
        if (u.endsWith("?")) u = u.substring(0, u.length() - 1);
        return u;
    }

    /**
     * 从网页 JS 里提取「中转播放地址」——很多影视站不直接写 m3u8，
     * 而是把地址放在 player_aaaa 之类的变量里，形如：
     *   var player_aaaa={"url":"https:\/\/v.xxx.com\/share\/abc123", ...}
     *   "playurl":"https://..."
     * v6.0：iframe/video 的地址也当作中转播放页跟进。
     * 返回一个 http(s) 地址列表（含 share/play 等中转链接），已补全相对路径、去重。
     */
    public static List<String> extractPlayerUrls(String html, String pageUrl) {
        LinkedHashSet<String> found = new LinkedHashSet<>();
        if (html == null) return new ArrayList<>(found);
        String text = unescape(html);

        Matcher m = PLAYER_RE.matcher(text);
        while (m.find()) {
            String u = cleanTail(m.group(1));
            if (!u.isEmpty()) found.add(u);
        }
        for (String u : tagUrls(text, pageUrl)) {
            if (isValidHttpUrl(u)) found.add(u);
        }
        return new ArrayList<>(found);
    }

    /**
     * 从「中转播放页」源码里提取 m3u8 地址，支持相对路径。
     * 常见写法： var main = "/2026/xx/index.m3u8?sign=..."；
     * 也能匹配带引号的绝对 m3u8。
     */
    public static List<String> extractM3u8InPlayer(String html, String pageUrl) {
        LinkedHashSet<String> found = new LinkedHashSet<>();
        if (html == null) return new ArrayList<>(found);
        String text = unescape(html);

        // 带引号的 m3u8 地址（相对或绝对）
        Matcher m = QUOTED_M3U8_RE.matcher(text);
        while (m.find()) {
            String u = cleanTail(m.group(1));
            if (u.isEmpty()) continue;
            found.add(resolve(pageUrl, u));
        }
        return new ArrayList<>(found);
    }

    /** 从一串候选地址里挑出第一个 m3u8，没有就返回第一个直链，再没有返回 null。 */
    public static String pickBest(List<String> candidates) {
        if (candidates == null) return null;
        for (String u : candidates) if (isM3u8(u)) return u;
        for (String u : candidates) if (isDirectVideo(u)) return u;
        return candidates.isEmpty() ? null : candidates.get(0);
    }

    /**
     * v6.0：抓不到视频地址时产出页面诊断摘要，便于定位隐藏播放地址的方式，
     * 写进日志/诊断文件后用户可以导出反馈（电脑版 diagnose_page 口径）。
     */
    public static String diagnosePage(String html, String pageUrl) {
        if (html == null) return "[页面诊断] " + pageUrl + " 页面内容为空";
        String text = unescape(html);
        StringBuilder sb = new StringBuilder("=== 页面诊断：" + pageUrl + " ===\n");
        sb.append("页面长度：").append(html.length()).append(" 字符\n");
        Matcher title = Pattern.compile("<title[^>]*>(.*?)</title>",
                Pattern.CASE_INSENSITIVE | Pattern.DOTALL).matcher(html);
        if (title.find()) sb.append("标题：").append(title.group(1).trim()).append('\n');
        for (String tag : new String[]{"iframe", "video"}) {
            Matcher tm = Pattern.compile("<" + tag + "[^>]*>", Pattern.CASE_INSENSITIVE).matcher(text);
            while (tm.find()) sb.append(tag).append(": ").append(tm.group().substring(0, Math.min(300, tm.group().length()))).append('\n');
        }
        Matcher sm = Pattern.compile("<script[^>]*>(.*?)</script>",
                Pattern.CASE_INSENSITIVE | Pattern.DOTALL).matcher(text);
        int hints = 0;
        while (sm.find() && hints < 6) {
            String s = sm.group(1).toLowerCase(Locale.US);
            if (s.contains("m3u8") || s.contains("player") || s.contains("play") || s.contains("video")) {
                sb.append("script线索: ").append(sm.group(1).replaceAll("\\s+", " ").trim().substring(0,
                        Math.min(400, sm.group(1).replaceAll("\\s+", " ").trim().length()))).append('\n');
                hints++;
            }
        }
        if (sb.indexOf("iframe:") < 0 && sb.indexOf("video:") < 0 && hints == 0) {
            sb.append("（页面里没有常见播放线索，可能是纯动态渲染/需登录/被拦截）\n");
        }
        return sb.toString();
    }

    /**
     * v4.3：识别「失效/占位站点」的默认页，避免把失效链接当成正常页面反复跳转解析而卡死。
     * 典型：域名过期/未备案后返回的「恭喜，站点创建成功」nginx 默认页、空壳页、纯错误页。
     */
    public static boolean looksLikeDeadPage(String html) {
        if (html == null) return false;
        String s = html.length() > 8192 ? html.substring(0, 8192) : html; // 只看头部，避免误伤正文含关键词的正常页
        String low = s.toLowerCase(Locale.US);
        // 占位/过期站点的标志性文案（多语言 + 常见建站默认页）
        String[] marks = {
                "站点创建成功", "网站创建成功", "站点已过期", "域名已过期", "域名过期",
                "站点正在建设", "网站正在建设", "建设中", "pending",
                "site created successfully", "welcome to nginx", "welcome to cpanel",
                "default web site page", "apache2 ubuntu default page", "404 not found",
                "403 forbidden", "access denied", "页面不存在", "网站已关闭"
        };
        for (String m : marks) if (low.contains(m)) return true;
        // 极短且没有任何视频线索的 HTML，视为无效页（正常播放页都含脚本/播放器，远大于此）
        if (s.length() < 512
                && !low.contains(".m3u8") && !low.contains(".mp4")
                && !low.contains("player") && !low.contains("video")) return true;
        return false;
    }

    /** 判断字符串是否为合法的 http(s) 地址。 */
    public static boolean isValidHttpUrl(String s) {
        if (s == null) return false;
        try {
            URI uri = URI.create(s.trim());
            String scheme = uri.getScheme();
            return ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
                    && uri.getHost() != null;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * 把用户一次粘贴的一大段文本拆成多条网址（支持换行、空格、逗号、分号分隔）。
     * 只保留合法 http(s) 地址，去重且保持原有顺序。
     * 用于「一次粘贴多条链接」——老行为（单条）天然兼容。
     */
    public static List<String> splitUrls(String text) {
        List<String> out = new ArrayList<>();
        if (text == null || text.trim().isEmpty()) return out;
        String[] parts = text.split("[\\r\\n\\s,，;；]+");
        Set<String> seen = new LinkedHashSet<>();
        for (String p : parts) {
            String u = p == null ? "" : p.trim();
            if (u.isEmpty()) continue;
            if (isValidHttpUrl(u) && seen.add(u)) out.add(u);
        }
        // v6.1：抖音等 APP 的「分享文案」里，网址常和中文说明连在一起（如
        // 「复制此链接https://v.douyin.com/xxx 打开抖音」），按空白切分会把中文粘进 URL。
        // 原有分隔结果为空时，改用正则从任意文本里捞 URL，老行为完全不变。
        if (out.isEmpty()) {
            String u = PageScanKit.firstUrlInText(text);
            if (u != null && isValidHttpUrl(u)) out.add(u);
        }
        return out;
    }
}
