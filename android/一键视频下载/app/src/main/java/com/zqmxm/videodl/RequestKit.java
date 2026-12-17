package com.zqmxm.videodl;

/**
 * 自定义请求头配置（纯 Java，便于本地自检）。
 *
 * <p>部分视频站需要登录态或特定来源头才能拿到 m3u8：
 * <ul>
 *   <li>Cookie —— 带上登录态；</li>
 *   <li>Referer —— 防盗链来源；留空时自动用「用户粘贴的页面地址」；</li>
 *   <li>Origin —— v6.9：跨站 HLS 的来源校验头（猫抓 requestHeaders.origin 那一类）；</li>
 *   <li>User-Agent —— 留空时用内置移动端 UA。</li>
 * </ul>
 * 所有字段都允许留空，留空即退回默认行为，保证老用户零感知。</p>
 */
public final class RequestKit {
    /** 内置移动端 UA：与原先写死的值一致，避免改动后反而被站点拦截。 */
    public static final String DEFAULT_UA =
            "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36";

    private final String userAgent;
    private final String referer;
    private final String cookie;
    /** v6.9：跨站来源校验头，null 表示不发送。 */
    private final String origin;

    private RequestKit(String ua, String referer, String cookie, String origin) {
        this.userAgent = blank(ua) ? DEFAULT_UA : ua.trim();
        this.referer = blank(referer) ? null : referer.trim();
        this.cookie = blank(cookie) ? null : cookie.trim();
        this.origin = blank(origin) ? null : origin.trim();
    }

    /** 全默认（无自定义头），兼容旧调用。 */
    public static RequestKit defaults() { return new RequestKit(null, null, null, null); }

    /** 旧三参形式，兼容 v6.8 及更早的调用点。 */
    public static RequestKit of(String ua, String referer, String cookie) {
        return new RequestKit(ua, referer, cookie, null);
    }

    /** v6.9：带 Origin 的完整构造。 */
    public static RequestKit of(String ua, String referer, String cookie, String origin) {
        return new RequestKit(ua, referer, cookie, origin);
    }

    /** 实际发出的 UA，永不为空。 */
    public String userAgent() { return userAgent; }

    /** v6.0：用户是否自己填了 UA（自动身份轮换时自定义 UA 永远排第一）。 */
    public boolean hasCustomUa() { return !DEFAULT_UA.equals(userAgent); }

    /** v6.0：换一个 UA 生成新配置，Referer/Cookie 原样保留（多身份抓页用）。 */
    public RequestKit withUa(String ua) { return new RequestKit(ua, referer, cookie, origin); }

    /** 自定义 Cookie；null 表示不发送。 */
    public String cookie() { return cookie; }

    /** v6.9：跨站来源校验头；null 表示不发送。 */
    public String origin() { return origin; }

    /** 用户是否自定义了 Referer。 */
    public boolean hasCustomReferer() { return referer != null; }

    /**
     * 实际发出的 Referer：用户填了就用用户的，否则用当前页面地址（老行为）。
     */
    public String effectiveReferer(String pageUrl) { return referer != null ? referer : pageUrl; }

    /**
     * v7.0：把「本次实际会发出的请求头」写成可读摘要，写进日志与错误诊断。
     * 只显示用户自己填的公开来源头，Cookie 只显示有无与长度、不显示内容。
     * 目的：403 时一眼看出 Origin/Referer 到底带没带上，不再靠猜。
     */
    public String describe() {
        String ref = referer != null ? referer : "(未填，退回当前页面地址)";
        String og = origin != null ? origin : "(未填，不发 Origin 头)";
        String ck = cookie != null ? "已填(" + cookie.length() + " 字符)" : "未填(用自动收集)";
        return "请求头快照：Referer=" + ref + " | Origin=" + og
                + " | Cookie=" + ck + " | UA=" + userAgent.substring(0, Math.min(40, userAgent.length())) + "…";
    }

    /** 是否三项全空（完全默认）。 */
    public boolean isDefault() {
        return DEFAULT_UA.equals(userAgent) && referer == null && cookie == null && origin == null;
    }

    private static boolean blank(String s) { return s == null || s.trim().isEmpty(); }
}
