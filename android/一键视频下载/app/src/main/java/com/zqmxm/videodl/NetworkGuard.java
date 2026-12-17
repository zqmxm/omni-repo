package com.zqmxm.videodl;

import java.util.Locale;

/**
 * 网络风险识别与对策（纯 Java，便于自检）。
 *
 * <p>针对 Cloudflare 这类会对高并发/异常请求限流的 CDN：
 * 服务端返回 429 / 444 / 挑战页，或连接被重置时，盲目加并发只会更慢。
 * 本类集中处理「是不是 CF 站点」「是不是被限流」「此时该把并发收敛到多少」的判断，
 * 供下载引擎在解析阶段与掉速阶段调用。</p>
 */
public final class NetworkGuard {
    /** 用户手动设置的基准并发上限（来自速度档位）。 */
    public static final int MIN_SAFE_CONCURRENCY = 2;

    private NetworkGuard() {}

    /**
     * 从一段 HTTP 响应头文本判断是否经过 Cloudflare（或类似 JS 挑战型 CDN）。
     * 判据：server: cloudflare / cf-ray / cf-cache-status 等特征头。
     */
    public static boolean looksLikeCloudflare(String headers) {
        if (headers == null) return false;
        String h = headers.toLowerCase(Locale.US);
        return h.contains("cf-ray") || h.contains("cf-cache-status")
                || h.contains("server: cloudflare") || h.contains("cloudflare-nginx");
    }

    /**
     * 正文是否像「JS 挑战 / 人机验证」拦截页（HTTP 200 但内容是验证页，不是视频）。
     * 典型特征：Just a moment / Attention Required / Checking your browser / cf-browser-verification。
     */
    public static boolean looksLikeChallenge(String body) {
        if (body == null) return false;
        String b = body.toLowerCase(Locale.US);
        return b.contains("just a moment") || b.contains("attention required")
                || b.contains("checking your browser") || b.contains("cf-browser-verification")
                || b.contains("enable javascript") || b.contains("verify you are human");
    }

    /** 状态码是否属于「被限流 / 服务端临时拒绝」，这类应收敛而非重试加码。 */
    public static boolean isThrottleStatus(int code) {
        return code == 429 || code == 503 || code == 444 || code == 403 || code == 502;
    }

    /**
     * 根据「是否有 CF 防护 + 连续掉速次数」给出建议并发（单视频内的分段并发）。
     *
     * <p>策略：普通站点用满用户所选档位；CF 站点先把上限压到 8；一旦出现持续掉速，
     * 逐级收敛到 4、再到 2——宁可少几路稳定下，也不要触发限流后长时间退避空等。</p>
     *
     * @param baseUser      用户所选档位基准并发（如 8）
     * @param cloudflare    是否 Cloudflare 站点
     * @param slowRounds    连续掉速轮数（0 表示顺畅）
     */
    public static int suggestConcurrency(int baseUser, boolean cloudflare, int slowRounds) {
        int base = Math.max(MIN_SAFE_CONCURRENCY, baseUser);
        if (!cloudflare) return base;             // 普通站点：尊重用户档位，不动
        int cap = 8;                              // CF 站点：即便选极速也先压到 8
        if (slowRounds >= 3) cap = 2;
        else if (slowRounds >= 2) cap = 4;
        else if (slowRounds >= 1) cap = 6;
        return Math.min(base, cap);
    }

    /** 是否值得提示用户去填 Cookie / Referer（挑战页、403、444 都值得提示）。 */
    public static boolean shouldHintHeaders(int code, boolean challenge) {
        return challenge || code == 403 || code == 444 || code == 429;
    }
}
