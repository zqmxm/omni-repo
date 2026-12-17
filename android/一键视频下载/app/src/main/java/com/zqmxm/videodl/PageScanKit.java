package com.zqmxm.videodl;

import java.net.URLDecoder;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 页面类型识别 + 结构化数据挖址（纯 Java，便于本地自检）。
 *
 * <p>v6.1：用户拿抖音推荐首页 https://www.douyin.com/?recommend=1 来下载，APP 报
 * 「没能从这个网址里自动找到 m3u8 或视频地址」。实测该地址返回的是字节 WAF 的 JS 挑战页
 * （waf_jschallenge / _wafchallengeid / Please wait...，要浏览器算 PoW 写 cookie 再 reload），
 * 真实视频数据则由 JS 调带签名的接口动态加载；即使过掉挑战，推荐首页也是信息流而非单个视频。
 * 这类页面源码里根本没有 m3u8/mp4，再多的正则也挖不出来，属于「静态抓页」能力的边界。</p>
 *
 * <p>本类做两件事：① 把「抓不到」的原因分门别类讲清楚并给出可操作建议，不再一律报
 * 「没能找到 m3u8」；② 把能抓的那部分尽量抓住——短视频分享页里 SSR 注入的
 * window._ROUTER_DATA / RENDER_DATA / __NEXT_DATA__ 常含 play_addr.url_list，
 * 里面的 CDN 直链没有 .mp4 后缀，旧正则匹配不到，这里专门补上，交给 v6.0 的直链通道下载。</p>
 */
public final class PageScanKit {
    private PageScanKit() {}

    public enum Kind {
        /** 普通页面，按既有规则继续找地址。 */
        NORMAL,
        /** 没抓到源码：网络不通 / 解析失败 / 站点屏蔽。 */
        EMPTY,
        /** JS 反爬挑战页（WAF PoW、Cloudflare、验证码），APP 不执行网页脚本。 */
        JS_CHALLENGE,
        /** 人机验证 / 验证码中间页（抖音 WAF 的 6301 字节「验证码中间页」）。 */
        CAPTCHA,
        /** 站点风控直接拒绝（Argus / 403 / Access Denied）。 */
        SITE_BLOCK,
        /** 纯 JS 渲染的空壳页，源码里没有任何播放线索。 */
        SPA_SHELL,
        /** 图文笔记（/share/note/）：多张图片＋背景音乐，没有可下载的视频文件。 */
        NOTE,
        /** 推荐/信息流首页，不是单个视频，无法确定要下哪一条。 */
        FEED
    }

    private static final Pattern VIDEO_ID_RE = Pattern.compile("(?i)/(?:share/)?video/(\\d{15,25})");
    private static final Pattern ITEM_ID_JSON_RE = Pattern.compile("(?i)\"itemId\"\\s*:\\s*\"(\\d{15,25})\"");
    private static final Pattern ITEM_IDS_RE = Pattern.compile("(?i)item_ids=(\\d{15,25})");
    /** v6.1.3：抖音图文笔记（note）与视频页是不同内容类型，配乐 mp3 不是视频。 */
    private static final Pattern NOTE_URL_RE = Pattern.compile("(?i)/(?:share/)?note/(\\d{15,25})");

    /**
     * v6.2：从「浏览器内核执行 JS 后抓到的一批地址」里挑出最佳媒体地址。
     * 规则与全工程一致：m3u8 优先，其次视频直链（.mp4/.webm/无后缀 CDN），
     * 且用与 collectVideoUrls 相同的过滤排除静态资源 / 嵌套畸形 URL / 页面自身地址。
     */
    public static String pickBestMedia(java.util.List<String> candidates, String pageUrl) {
        if (candidates == null) return null;
        java.util.List<String> clean = new java.util.ArrayList<>();
        for (String raw : candidates) {
            if (raw == null) continue;
            String u = UrlKit.unescape(UrlKit.cleanTailPublic(raw)).trim();
            if (!UrlKit.isValidHttpUrl(u)) continue;
            String low = u.toLowerCase(java.util.Locale.US);
            if (nestedUrlPos(low) > 0) continue;
            boolean staticFile = false;
            String head = low.contains("?") ? low.substring(0, low.indexOf('?')) : low;
            for (String sf : STATIC_MARKS) if (head.endsWith(sf)) { staticFile = true; break; }
            if (staticFile) continue;
            if (sameOriginPath(u, pageUrl)) continue;
            clean.add(u);
        }
        for (String u : clean) if (UrlKit.isM3u8(u)) return u;
        for (String u : clean) if (UrlKit.isDirectVideo(u)) return u;
        // 无后缀 CDN 直链（douyinvod / video/tos / aweme/v1/play 等）
        for (String u : clean) {
            String low = u.toLowerCase(java.util.Locale.US);
            for (String mark : VIDEO_CDN_MARKS) if (low.contains(mark)) return u;
        }
        return null;
    }

    /** v6.2：忽略 query 与尾斜杠后判断是否为同一页面（与 VideoDownloader.samePage 同口径）。 */
    private static boolean sameOriginPath(String a, String b) {
        if (a == null || b == null) return false;
        String x = a.toLowerCase(java.util.Locale.US), y = b.toLowerCase(java.util.Locale.US);
        int qi = x.indexOf('?'); if (qi > 0) x = x.substring(0, qi);
        int qj = y.indexOf('?'); if (qj > 0) y = y.substring(0, qj);
        while (x.endsWith("/")) x = x.substring(0, x.length() - 1);
        while (y.endsWith("/")) y = y.substring(0, y.length() - 1);
        return x.equals(y);
    }

    /** 常见短视频/内容站短链域名：这些地址必须跟随 302 才能看到真实视频页。 */
    private static final String[] SHORT_HOSTS = {
            "v.douyin.com", "v.kuaishou.com", "v.douyin.com.cn", "xhslink.com",
            "b23.tv", "t.cn", "dwz.cn", "url.cn", "m.tb.cn", "sourl.cn", "u6e.cn"
    };

    /** 结构化数据里的视频 CDN 线索（无后缀直链专用，故意收得很窄，避免误伤中转播放页）。 */
    private static final String[] VIDEO_CDN_MARKS = {
            "douyinvod", "aweme/v1/play", "video_id=", "/video/tos/", "snssdk.com",
            "bytevcloud", "ixigua.com/video", "toutiaovod", "vod.", "/obj/vod", "aliyuncs.com/video"
    };
    private static final String[] STATIC_MARKS = {
            ".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
            ".woff", ".ttf", ".map", ".jsonp"
    };

    /**
     * v6.1.1：合并多次抓页的页面类型。只要出现过挑战/风控/验证码页，就保留最具体的失败原因，
     * 绝不被某个身份拿到的「看起来正常」的页面冲掉（用户日志里 72914 骨架页 + 6301 验证码中间页
     * 混合出现时，旧逻辑会误判成 NORMAL，又退回「没能找到 m3u8」的泛化提示）。
     */
    public static Kind merge(Kind a, Kind b) {
        if (a == null || a == Kind.EMPTY) return b == null ? Kind.EMPTY : b;
        if (b == null || b == Kind.EMPTY) return a;
        return rank(b) >= rank(a) ? b : a;
    }

    private static int rank(Kind k) {
        switch (k) {
            case CAPTCHA: return 7;
            case JS_CHALLENGE: return 6;
            case SITE_BLOCK: return 5;
            case NOTE: return 4;
            case SPA_SHELL: return 3;
            case FEED: return 2;
            case EMPTY: return 1;
            default: return 0;
        }
    }

    /** 从任意文本（含整段分享文案）里捞出 http(s) 地址；中文字符视为边界。 */
    private static final Pattern TEXT_URL_RE = Pattern.compile(
            "(?i)https?://[^\\s\"'<>,;)\\]}\\u4E00-\\u9FFF]+");
    private static final Pattern ANY_URL_RE = Pattern.compile(
            "(?i)https?://[^\\s\"'<>\\]\\)},;]+");

    /** 判断是不是短链域名（需要展开 302 才能解析）。 */
    public static boolean isShortLink(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        for (String h : SHORT_HOSTS) {
            if (u.contains("://" + h + "/") || u.contains("://" + h + "?") || u.contains("://" + h)) return true;
        }
        return false;
    }

    /** 判断是不是推荐/信息流首页（而非单个视频页）。 */
    public static boolean isFeedUrl(String pageUrl) {
        if (pageUrl == null) return false;
        String u = pageUrl.toLowerCase(Locale.US);
        if (VIDEO_ID_RE.matcher(u).find()) return false; // 单视频页不是信息流
        if (NOTE_URL_RE.matcher(u).find()) return false; // v6.1.3 图文笔记不是信息流
        if (u.contains("douyin.com") || u.contains("iesdouyin.com")) return true;
        return u.contains("recommend=1") || u.contains("/recommend") || u.contains("/?tab=feed");
    }

    /** v6.1.3：地址是否指向抖音图文笔记（/share/note/{id}/ 或 /note/{id}）。 */
    public static boolean isNoteUrl(String url) {
        return url != null && NOTE_URL_RE.matcher(UrlKit.unescape(url)).find();
    }

    /**
     * 给页面分类。顺序按「原因具体程度」从高到低：同一页面既是抖音首页又返回 WAF 挑战时，
     * 优先报 JS 挑战（这是当下真正挡住抓取的东西），信息流属性放在建议里补充。
     */
    public static Kind classify(String html, String pageUrl) {
        if (html == null) return Kind.EMPTY;
        String low = html.toLowerCase(Locale.US);
        // v6.1.3：图文笔记（/share/note/）本身没有视频，页面里的 play_addr 若存在也只是配乐 mp3。
        // 必须最先判定，否则会被下面「含 play_addr = 有效数据页」的逻辑判成 NORMAL，
        // 失败时又退回「没能找到 m3u8」的泛化提示。merge 里 NOTE 具体度低于挑战/风控，
        // 因此若某身份同时撞上验证码，仍会报出更具体的当下拦截原因。
        if (isNoteUrl(pageUrl)) return Kind.NOTE;
        // 挑战/风控页常常很短（403 响应体只有一行），必须先于长度判断，否则会被误判成「没抓到内容」
        // v6.1.2：抖音有效 SSR 数据页里也普遍带 captcha SDK 字样，但它含 play_addr/videoInfoRes，
        // 说明已经拿到真实播放数据，必须判为正常页，否则诊断会误报「人机验证」。
        if (low.contains("play_addr") || low.contains("videoInfoRes")) return Kind.NORMAL;
        // v6.1.1：验证码中间页标题/特征优先于泛化 WAF 词（用户日志里 6301 字节「验证码中间页」）
        if (low.contains("验证码中间页") || low.contains("captcha") || low.contains("verify_center")
                || low.contains("滑块验证") || low.contains("人机验证")) {
            return Kind.CAPTCHA;
        }
        if (low.contains("waf_jschallenge") || low.contains("_wafchallengeid")
                || low.contains("cf-challenge") || low.contains("challenge-platform")
                || (low.contains("please wait") && low.contains("document.cookie"))
                || low.contains("请完成安全验证") || low.contains("开启javascript")) {
            return Kind.JS_CHALLENGE;
        }
        if (low.contains("argussecurityplugin") || low.contains("blocked by")
                || low.contains("access denied") || low.contains("403 forbidden")
                || low.contains("请求过于频繁")) {
            return Kind.SITE_BLOCK;
        }
        if (html.trim().length() < 64) return Kind.EMPTY;
        boolean hasClue = low.contains(".m3u8") || low.contains(".mp4") || low.contains("play_addr")
                || low.contains("url_list") || low.contains("<video") || low.contains("<iframe")
                || low.contains("player_") || low.contains("m3u8_url");
        if (isFeedUrl(pageUrl)) return Kind.FEED;
        // 去掉所有 script 后正文极短 → 纯动态渲染骨架
        String body = html.replaceAll("(?is)<script[^>]*>.*?</script>", " ")
                .replaceAll("(?is)<style[^>]*>.*?</style>", " ")
                .replaceAll("(?s)<[^>]*>", " ").trim();
        if (!hasClue && body.length() < 300) return Kind.SPA_SHELL;
        return Kind.NORMAL;
    }

    /** 针对分类给出人能看懂的原因 + 可操作建议（中文，直接展示在下载列表失败项里）。 */
    public static String advice(Kind kind, String pageUrl) {
        String share = "在 APP / 浏览器里点开想下载的那条视频 →「分享 → 复制链接」，把单条视频的分享链接粘贴进来；"
                + "也可以直接粘贴 m3u8 / mp4 直链。";
        switch (kind) {
            case JS_CHALLENGE:
                return "这个页面先弹出 JS 安全验证（反爬挑战），本 APP 只抓网页源码、不执行网页脚本，"
                        + "所以拿不到脚本运行后才加载的视频地址。" + (isFeedUrl(pageUrl)
                        ? "而且这是推荐信息流首页，里面有很多条视频，也没有指定要下哪一条。" : "")
                        + "建议：" + share;
            case NOTE:
                return "这是一条图文笔记（多张图片＋背景音乐），本身没有可下载的视频文件，"
                        + "页面里的 .mp3 只是配乐，不能当视频下载。建议：" + share;
            case FEED:
                return "这是推荐信息流首页（里面有很多条视频），不是一个具体视频，APP 不知道该下载哪一条，"
                        + "且这类页面的视频地址由脚本动态加载，源码里没有。建议：" + share;
            case CAPTCHA:
                return "站点弹出了人机验证（验证码中间页），本 APP 无法代替你完成滑块/验证码，"
                        + "所以后续的视频数据一个字节都拿不到。" + (isFeedUrl(pageUrl)
                        ? "而且这是推荐信息流首页，也没有指定要下载哪一条视频。" : "")
                        + "建议：" + share;
            case SITE_BLOCK:
                return "站点的风控拦截了自动抓取（返回拒绝/验证页），不是网址写错。建议：" + share
                        + " 若仍被拦，可换网络或在「高级：请求头」里填该站的 Cookie / UA。";
            case SPA_SHELL:
                return "这个网页是纯 JS 动态渲染的空壳，视频地址要等脚本执行后才会请求，源码里没有任何地址。"
                        + "建议：" + share;
            case EMPTY:
                return "没能抓到网页内容（网络不通 / 域名解析失败 / 站点直接断开）。建议：检查网络、换网络重试，"
                        + "或直接粘贴 m3u8 / mp4 直链。";
            default:
                return "没能从这个网址里自动找到 m3u8 或视频地址。请尝试直接复制 m3u8 地址粘贴进来；"
                        + "部分网站需要登录或禁用了自动抓取。";
        }
    }

    /** 从整段分享文案里取第一条 http(s) 地址（用于 splitUrls 兜底）。 */
    public static String firstUrlInText(String text) {
        if (text == null) return null;
        Matcher m = TEXT_URL_RE.matcher(text);
        while (m.find()) {
            String u = UrlKit.unescape(m.group()).trim();
            while (!u.isEmpty() && ".,;:!?)]}".indexOf(u.charAt(u.length() - 1)) >= 0) {
                u = u.substring(0, u.length() - 1);
            }
            if (UrlKit.isValidHttpUrl(u)) return u;
        }
        return null;
    }

    /** 从网址里提取抖音系视频 id（aweme_id）。 */
    public static String awemeId(String url) {
        if (url == null) return null;
        String u = UrlKit.unescape(url);
        for (Pattern p : new Pattern[]{VIDEO_ID_RE, ITEM_ID_JSON_RE, ITEM_IDS_RE}) {
            Matcher m = p.matcher(u);
            if (m.find()) return m.group(1);
        }
        return null;
    }

    /**
     * 把 www.douyin.com/video/{id} 这类需要跑脚本的页面，换成有 SSR 数据的分享页。
     * 已是 iesdouyin 分享页或不是抖音系时返回 null（调用方继续走原地址）。
     */
    public static String sharePageFor(String url) {
        if (url == null) return null;
        String low = url.toLowerCase(Locale.US);
        if (low.contains("iesdouyin.com/share/video/")) return null;
        if (!low.contains("douyin.com")) return null;
        String id = awemeId(url);
        return id == null ? null : "https://www.iesdouyin.com/share/video/" + id + "/";
    }

    /**
     * 从 SSR 结构化数据里挖视频直链。只作为「常规候选为空」时的补充，不干扰既有抓址路径。
     * 支持 window._ROUTER_DATA / RENDER_DATA / __NEXT_DATA__ / play_addr.url_list，
     * 兼容 \u002F、\/ 转义与 RENDER_DATA 的 URL-encoded JSON。
     */
    public static List<String> structuredVideoUrls(String html, String pageUrl) {
        LinkedHashSet<String> out = new LinkedHashSet<>();
        if (html == null) return new ArrayList<>(out);
        String text = UrlKit.unescape(html);
        collectVideoUrls(text, pageUrl, out);

        // RENDER_DATA 常是一整段 encodeURIComponent 后的 JSON，解一次再找
        Matcher rd = Pattern.compile("(?is)id=[\"']RENDER_DATA[\"'][^>]*>(.*?)</script>").matcher(text);
        while (rd.find()) {
            String decoded = urlDecode(rd.group(1));
            if (decoded != null) collectVideoUrls(UrlKit.unescape(decoded), pageUrl, out);
        }
        // 兜底：整页里若出现大段 %3A%2F%2F 形式的编码 URL
        if (text.contains("%3A%2F%2F") || text.contains("%3a%2f%2f")) {
            String decoded = urlDecode(text.length() > 400000 ? text.substring(0, 400000) : text);
            if (decoded != null) collectVideoUrls(UrlKit.unescape(decoded), pageUrl, out);
        }
        List<String> m3u8 = new ArrayList<>();
        List<String> others = new ArrayList<>();
        for (String u : out) {
            if (UrlKit.isM3u8(u)) m3u8.add(u); else others.add(u);
        }
        m3u8.addAll(others);
        return m3u8;
    }

    private static void collectVideoUrls(String text, String pageUrl, LinkedHashSet<String> out) {
        Matcher m = ANY_URL_RE.matcher(text);
        while (m.find()) {
            String u = UrlKit.cleanTailPublic(m.group());
            if (u.isEmpty() || !UrlKit.isValidHttpUrl(u)) continue;
            String low = u.toLowerCase(Locale.US);
            // v6.1.3：URL 里又嵌了第二个完整 http(s) 地址 = 两个 URL 被污染拼接，
            // 典型如 playwm/?video_id=https://.../ies-music/xxx.mp3&ratio=720p&line=0。
            // 取任何一段都不是有效视频地址，交给直链下载只会得到 HTTP 404。
            if (nestedUrlPos(low) > 0) continue;
            int vi = low.indexOf("video_id=");
            if (vi >= 0) {
                int end = low.indexOf('&', vi);
                String vid = end > 0 ? low.substring(vi + 9, end) : low.substring(vi + 9);
                if (vid.isEmpty() || vid.contains("http") || vid.contains("/") || vid.contains("%")) continue;
            }
            boolean staticFile = false;
            for (String s : STATIC_MARKS) {
                String head = low.contains("?") ? low.substring(0, low.indexOf('?')) : low;
                if (head.endsWith(s)) { staticFile = true; break; }
            }
            if (staticFile) continue;
            boolean suffixed = low.contains(".m3u8") || low.contains(".mp4")
                    || low.contains(".webm") || low.contains(".mkv") || low.contains(".flv");
            boolean cdn = false;
            for (String s : VIDEO_CDN_MARKS) if (low.contains(s)) { cdn = true; break; }
            if (!suffixed && !cdn) continue;
            // 页面自身地址、站点导航页不算视频直链
            if (!cdn && low.contains("douyin.com") && !suffixed) continue;
            out.add(u);
        }
    }

    /** v6.1.3：返回首个 scheme 之后再次出现 http(s):// 的位置，没有则返回 -1。 */
    private static int nestedUrlPos(String low) {
        int from = low.startsWith("https://") ? 8 : (low.startsWith("http://") ? 7 : 0);
        int a = low.indexOf("http://", from);
        int b = low.indexOf("https://", from);
        if (a < 0) return b;
        if (b < 0) return a;
        return Math.min(a, b);
    }

    private static String urlDecode(String s) {
        if (s == null || s.isEmpty()) return null;
        try {
            return URLDecoder.decode(s, "UTF-8");
        } catch (Exception e) {
            return null;
        }
    }
}
