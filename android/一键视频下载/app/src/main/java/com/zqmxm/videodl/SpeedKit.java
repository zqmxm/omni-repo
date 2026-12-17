package com.zqmxm.videodl;

import java.util.Locale;

/**
 * 下载加速档位（纯 Java，便于本地自检）。
 *
 * <p>并发不是越高越好：路数太多容易被服务器限流/触发连接重置，反而更慢。
 * 因此默认回到稳健的「高速 8 路」，并配合 {@link AdaptiveWindow} 自适应调速：
 * 网络顺畅时缓慢爬升试探更快速度，一旦触发重试立刻降回，自动找到最优并发。</p>
 */
public final class SpeedKit {
    public static final String STANDARD = "standard"; // 4 路，弱网/老服务器最稳
    public static final String FAST = "fast";         // 8 路，默认（稳健 + 自适应提速）
    public static final String TURBO = "turbo";       // 16 路，服务器给力时最快
    // v4.6：激进/实验档——单条时窗口上限放到 24 路（实测安全值，32 路会触发 CDN 大量失败）。
    // 默认绝不选它，用户主动勾选才生效；带宽足、服务器不限速时可能更快，反之可能被限流变慢。
    public static final String INSANE = "insane";
    /**
     * v5.9：移植电脑版 v1.0.12 的极速并发口径——单条 32 路起步、最高冲到 128 路。
     * 适用依据（电脑版源码实测）：karalalala/zuidazym3u8 一类 CDN 单连接仅 ~12KB/s、
     * 每段固定延迟 ~2s，但几乎不封并发，128 路能到 ~1.5MB/s（单连接的 100+ 倍）。
     * 这类站是「单连接被限速、链路远未饱和」，多开连接是在捡回被浪费的带宽。
     * 多链接时按电脑版 PER_LINK_CAP 收敛到 24 路/条，避免总请求数过高被限流。
     * 默认档位仍是高速 8 路，本档必须用户主动选择；失败由 AdaptiveWindow 自动降档兜底。
     */
    public static final String ULTRA = "ultra";

    private SpeedKit() {}

    /** 归一化；非法值回退到默认「高速」。 */
    public static String normalize(String mode) {
        if (mode == null) return FAST;
        String m = mode.trim().toLowerCase(Locale.US);
        if (STANDARD.equals(m) || FAST.equals(m) || TURBO.equals(m) || INSANE.equals(m)
                || ULTRA.equals(m)) return m;
        return FAST;
    }

    /** 每路分段下载的“基准并发”，也是自适应窗口的起点。 */
    public static int concurrency(String mode) {
        switch (normalize(mode)) {
            case STANDARD: return 4;
            case TURBO: return 16;
            case INSANE: return 24; // 激进：起步即锁定 24 路（极速档是16起步爬到24，本档不爬升直接满）
            case ULTRA: return 32;  // v5.9：对齐电脑版 AUTO_START=32
            default: return 8;
        }
    }

    /**
     * 自适应窗口的上限（顺畅时最多爬到这里）。取基准的 2 倍：
     * 既能试探更快速度，又不至于一路狂飙触发限流。
     */
    public static int window(String mode) {
        if (ULTRA.equals(normalize(mode))) return 128; // v5.9：对齐电脑版 AUTO_MAX
        return concurrency(mode) * 2;
    }

    // ---------- v4.0：全局连接预算（避免多链接并发越下越慢） ----------

    /**
     * 每个速度档位的「全局连接预算」= 所有同时下载的视频加起来的总连接数上限。
     *
     * <p>单条分段并发 × 同时下条数 = 总连接数。例如「极速16路 × 同时下4条 = 64 连接」，
     * 会触发 HLS/CDN 单 IP 连接数限流（429 / 连接重置 / 限速），反而比低并发更慢。
     * 用全局预算把总连接数钉在主流 CDN 能承受的范围内（8/16/24），按条数平分。</p>
     */
    /** v5.8：暴露给 WindowBudget 做动态分配（口径与 effectiveConcurrency 完全一致）。 */
    public static int globalBudget(String mode) {
        switch (normalize(mode)) {
            case STANDARD: return 8;   // 稳定：总 8 连接
            case TURBO: return 24;     // 极速：总 24 连接
            case INSANE: return 32;    // 激进：总 32 连接（实测 milan 32 路失败率高，多条平分后实际远低于此）
            case ULTRA: return 128;    // v5.9：单条可冲到 128 路（电脑版实测不封并发的站点有效）
            default: return 16;        // 高速：总 16 连接
        }
    }

    /**
     * v4.0：根据速度档位 + 同时下的视频条数，算出每条实际用的分段并发。
     *
     * <p>规则：单条并发 = clamp(全局预算 / 条数, 2, 档位基准并发)。
     * 保证：① 单条下载时不降速（用满档位基准）；② 条数越多每条并发按比例收敛，
     * 总连接数恒定不爆炸；③ 至少保留 2 路，不因条数过多退化成串行。</p>
     *
     * <p>例（高速档，预算16，基准8）：1条→8、2条→8、3条→5、4条→4；
     * 极速档（预算24，基准16）：1条→16、2条→12、3条→8、4条→6。</p>
     */
    public static int effectiveConcurrency(String speed, int parallelVideos) {
        int base = concurrency(speed);
        int budget = globalBudget(speed);
        int pv = parallelVideos(parallelVideos);
        // v5.9：超频档按电脑版口径——单条 32 路起步，多链接时收敛到 24 路/条
        // （电脑版 PER_LINK_CAP=24，3×24=72），避免 128×N 击穿站点连接数上限。
        if (ULTRA.equals(normalize(speed))) return pv <= 1 ? 32 : 24;
        int per = budget / Math.max(1, pv);
        if (per < 2) per = 2;
        if (per > base) per = base; // 单条时用满档位基准，不超过原设定
        return per;
    }

    /**
     * v4.2：自适应窗口的【硬上限】——必须同时满足两个约束：
     *  ① 总连接数不超全局预算：单条上限 × 条数 ≤ 预算；
     *  ② 单条下载能爬到实测甜点区（真实站点实测：milan 最佳8、kara 最佳12，16路开始失败）。
     *
     * <p>背景（v4.1 及以前的隐藏 bug）：窗口上限是「基准×2」（如 fast=16），
     * 但 v4.0 的全局预算是按条数平分后的 effConcurrency。两条时 eff=8、窗口却能爬到16，
     * 总连接 32 > 预算16——全局预算在自适应爬升后形同虚设，正是"多链接越下越慢"的根因。</p>
     *
     * <p>规则：单条时用「甜点上限」（fast=12/turbo=24/standard=6）；多条时上限=基准本身，
     * 杜绝爬升突破预算。这样既保证总连接恒定受控，又让单条视频跑到实测最快的并发。</p>
     */
    public static int adaptiveWindowCap(String speed, int parallelVideos) {
        int per = effectiveConcurrency(speed, parallelVideos);
        int pv = parallelVideos(parallelVideos);
        if (pv <= 1) {
            // 单条：允许爬到实测甜点，但不超全局预算
            int sweet;
            switch (normalize(speed)) {
                case STANDARD: sweet = 6; break;
                case TURBO: sweet = 24; break;
                case INSANE: sweet = 24; break; // 激进：单条放到实测安全上限 24（32 路失败率飙升）
                case ULTRA: sweet = 128; break; // v5.9：电脑版 128 路口径（单连接限速型站点有效）
                default: sweet = 12; break;
            }
            int budget = globalBudget(speed);
            int cap = Math.max(per, sweet);
            if (cap > budget) cap = budget;
            return cap;
        }
        // 多条：上限=平分后的基准，绝不再×2（否则总连接突破预算）
        return per;
    }

    // ---------- v2.0：同时下载的视频条数（独立于单视频内的分段并发） ----------

    public static final int PARALLEL_ONE = 1;
    public static final int PARALLEL_TWO = 2;   // 默认
    public static final int PARALLEL_FOUR = 4;

    /** 视频级并发归一到 [1,4]；非法值回退默认 2。 */
    public static int parallelVideos(int n) {
        if (n < PARALLEL_ONE) return PARALLEL_TWO;
        if (n > PARALLEL_FOUR) return PARALLEL_FOUR;
        return n;
    }

    public static String parallelLabel(int n) {
        switch (parallelVideos(n)) {
            case PARALLEL_ONE: return "同时下 1 条（最省带宽）";
            case PARALLEL_FOUR: return "同时下 4 条（宽带足）";
            default: return "同时下 2 条（推荐）";
        }
    }

    /** 给用户看的中文名。 */
    public static String label(String mode) {
        switch (normalize(mode)) {
            case STANDARD: return "稳定（4 路，弱网推荐）";
            case TURBO: return "极速（16 路，服务器好时最快）";
            case INSANE: return "激进·实验（单条24路拉满，可能更快也可能被限流变慢）";
            case ULTRA: return "超频·实验（电脑版128路：单条32起步最高128路，站点限速时更快，也可能被限流变慢）";
            default: return "高速（8 路，自适应提速，推荐）";
        }
    }
}
