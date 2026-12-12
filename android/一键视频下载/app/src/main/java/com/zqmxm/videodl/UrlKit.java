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
 */
public final class UrlKit {
    private UrlKit() {}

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

    /** 判断一个地址是不是 m3u8 播放列表。 */
    public static boolean isM3u8(String url) {
        return url != null && url.toLowerCase(Locale.US).contains(".m3u8");
    }

    /** 判断一个地址是不是常见直链视频。 */
    public static boolean isDirectVideo(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        return u.contains(".mp4") || u.contains(".webm") || u.contains(".mkv") || u.contains(".flv");
    }

    /**
     * 从网页 HTML / JS 源码里找出候选视频地址。
     * 兼顾常见写法：带引号的、被 JS 转义的（\/）、&amp;、单引号拼接等。
     * 返回顺序：m3u8 优先，其次直链视频；已去重。
     */
    public static List<String> extractCandidates(String html, String pageUrl) {
        LinkedHashSet<String> found = new LinkedHashSet<>();
        if (html == null) return new ArrayList<>(found);

        // 先做常见反转义，避免 "https:\/\/x\/a.m3u8" 这类转义写法漏掉
        String text = html.replace("\\/", "/").replace("&amp;", "&").replace("\\u002F", "/");

        // 匹配 http(s):// 开头直到空白 / 引号 / 尖括号 / 反斜杠 的地址，且包含 m3u8 或常见视频后缀
        Pattern p = Pattern.compile(
                "(?i)https?://[^\\s\"'<>,;\\)]+(?:\\.m3u8|\\.mp4|\\.webm|\\.mkv|\\.flv)[^\\s\"'<>,;\\)]*");
        Matcher m = p.matcher(text);
        while (m.find()) {
            String u = cleanTail(m.group());
            if (!u.isEmpty()) found.add(u);
        }

        // 协议相对写法 //host/x.m3u8
        Pattern p2 = Pattern.compile(
                "(?i)(?<!:)//[^\\s\"'<>,;\\)]+(?:\\.m3u8|\\.mp4|\\.webm|\\.mkv|\\.flv)[^\\s\"'<>,;\\)]*");
        Matcher m2 = p2.matcher(text);
        while (m2.find()) {
            String u = cleanTail(m2.group());
            if (!u.isEmpty()) found.add(resolve(pageUrl, u));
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

    /** 从一串候选地址里挑出第一个 m3u8，没有就返回第一个直链，再没有返回 null。 */
    public static String pickBest(List<String> candidates) {
        if (candidates == null) return null;
        for (String u : candidates) if (isM3u8(u)) return u;
        for (String u : candidates) if (isDirectVideo(u)) return u;
        return candidates.isEmpty() ? null : candidates.get(0);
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
}
