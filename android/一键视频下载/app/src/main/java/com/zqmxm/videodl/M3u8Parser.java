package com.zqmxm.videodl;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * m3u8 播放列表解析器。
 *
 * <p>支持两级播放列表：master（多清晰度）→ media（分段），以及：
 * AES-128 加密信息（EXT-X-KEY）、fMP4 初始化段（EXT-X-MAP）、
 * MEDIA-SEQUENCE 序号。纯 Java，便于本地自检。</p>
 */
public final class M3u8Parser {
    private M3u8Parser() {}

    private static final Pattern ATTR_VALUE = Pattern.compile("([A-Z0-9-]+)=(\"[^\"]*\"|[^,]+)");

    /** 是否为一级（master）列表：含 EXT-X-STREAM-INF 或 EXT-X-MEDIA。 */
    public static boolean isMaster(String content) {
        return content != null && (content.contains("#EXT-X-STREAM-INF") || content.contains("#EXT-X-MEDIA:"));
    }

    /**
     * 从 master 列表里挑带宽最高的一条流，返回其 m3u8 绝对地址。
     * 找不到时返回 null。
     */
    public static String pickBestVariant(String content, String baseUrl) {
        if (content == null) return null;
        String[] lines = content.split("\\r?\\n");
        long bestBandwidth = -1;
        String bestRef = null;
        for (int i = 0; i < lines.length; i++) {
            String line = lines[i].trim();
            if (!line.startsWith("#EXT-X-STREAM-INF")) continue;
            long bw = -1;
            Matcher am = ATTR_VALUE.matcher(line);
            while (am.find()) {
                if ("BANDWIDTH".equalsIgnoreCase(am.group(1)) || "AVERAGE-BANDWIDTH".equalsIgnoreCase(am.group(1))) {
                    try {
                        long v = Long.parseLong(unquote(am.group(2)).replaceAll("[^0-9]", ""));
                        if (v > bw) bw = v;
                    } catch (Exception ignored) { }
                }
            }
            // 紧跟的第一个非空、非注释行就是对应的播放列表地址
            for (int j = i + 1; j < lines.length; j++) {
                String next = lines[j].trim();
                if (next.isEmpty() || next.startsWith("#")) continue;
                if (bw > bestBandwidth) {
                    bestBandwidth = bw;
                    bestRef = next;
                }
                break;
            }
        }
        return bestRef == null ? null : UrlKit.resolve(baseUrl, bestRef);
    }

    /** 解析 media 列表，返回分段列表（按顺序）。 */
    public static List<Segment> parseMedia(String content, String baseUrl) {
        List<Segment> segments = new ArrayList<>();
        if (content == null) return segments;

        String[] lines = content.split("\\r?\\n");
        String keyUri = null;   // 当前生效的密钥地址
        String iv = null;       // 当前生效的 IV
        String mapUri = null;   // fMP4 初始化段
        long mediaSeq = 0;      // 起始序号
        long index = 0;         // 分段计数

        for (String raw : lines) {
            String line = raw.trim();
            if (line.isEmpty()) continue;

            if (line.startsWith("#EXT-X-MEDIA-SEQUENCE")) {
                try {
                    mediaSeq = Long.parseLong(line.substring(line.indexOf(':') + 1).trim());
                } catch (Exception ignored) { }
                continue;
            }

            if (line.startsWith("#EXT-X-KEY")) {
                Matcher am = ATTR_VALUE.matcher(line);
                String method = null, uri = null, newIv = null;
                while (am.find()) {
                    String k = am.group(1).toUpperCase(Locale.US);
                    String v = unquote(am.group(2));
                    if ("METHOD".equals(k)) method = v;
                    else if ("URI".equals(k)) uri = v;
                    else if ("IV".equals(k)) newIv = v;
                }
                if (method == null || "NONE".equalsIgnoreCase(method)) {
                    keyUri = null;
                    iv = null;
                } else {
                    keyUri = uri == null ? null : UrlKit.resolve(baseUrl, uri);
                    iv = newIv;
                }
                continue;
            }

            if (line.startsWith("#EXT-X-MAP")) {
                Matcher am = ATTR_VALUE.matcher(line);
                while (am.find()) {
                    if ("URI".equalsIgnoreCase(am.group(1))) {
                        mapUri = UrlKit.resolve(baseUrl, unquote(am.group(2)));
                    }
                }
                continue;
            }

            if (line.startsWith("#")) continue; // 其它标签（EXTINF、TARGETDURATION 等）忽略

            // 非注释非空行 = 分段地址
            String segUrl = UrlKit.resolve(baseUrl, line);
            segments.add(new Segment(segUrl, keyUri, iv, mediaSeq + index, mapUri));
            index++;
        }
        return segments;
    }

    /**
     * v3.0：累加 media 列表里所有 {@code #EXTINF} 的时长（微秒），作为「网站声明的视频总时长」。
     *
     * <p>这是独立于本地 PTS/封装器的权威基准——下载时 m3u8 已在手、零额外网络开销。
     * 用于下载完成后校验成品是否"一小时变几分钟"。{@code #EXTINF:4.000,标题} 与
     * {@code #EXTINF:4} 两种写法都支持。没有任何有效 EXTINF 时返回 -1（调用方据此跳过校验，
     * 避免误伤直播流/直链视频）。纯 Java，便于自检。</p>
     */
    public static long sumExtInf(String content) {
        if (content == null) return -1;
        long totalUs = 0;
        int valid = 0;
        String[] lines = content.split("\\r?\\n");
        for (String raw : lines) {
            String line = raw.trim();
            if (!line.startsWith("#EXTINF:")) continue;
            try {
                String v = line.substring("#EXTINF:".length()).trim();
                int comma = v.indexOf(',');
                if (comma >= 0) v = v.substring(0, comma); // 去掉 ",标题"
                v = v.trim();
                if (v.isEmpty()) continue;
                double sec = Double.parseDouble(v);
                if (sec > 0 && sec < 36000) { // 单段 0~10 小时，过滤异常值
                    totalUs += Math.round(sec * 1_000_000.0);
                    valid++;
                }
            } catch (Exception ignored) { }
        }
        return valid > 0 ? totalUs : -1;
    }

    private static String unquote(String v) {
        v = v == null ? "" : v.trim();
        if (v.length() >= 2 && v.startsWith("\"") && v.endsWith("\"")) {
            return v.substring(1, v.length() - 1);
        }
        return v;
    }
}
