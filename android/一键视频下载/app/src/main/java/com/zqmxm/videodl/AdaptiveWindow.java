package com.zqmxm.videodl;

/**
 * 自适应并发窗口（纯 Java，便于本地自检）。
 *
 * <p>并发不是越高越好：路数太多会触发 HLS 服务器的单 IP 连接数限制，导致 429 / 连接重置，
 * 进而进入重试退避，反而比低并发更慢。本类让程序自己找“服务器/网络能承受的最优点”：</p>
 * <ul>
 *   <li>下载顺畅（连续成功）时，缓慢加窗口，一点点试探更快速度；</li>
 *   <li>一旦出现重试/限流（失败信号），立刻把窗口减半，给服务器降压；</li>
 *   <li>窗口始终夹在 [下限, 上限] 之间，不会失控。</li>
 * </ul>
 * 这样既不会因为一开始路数太低浪费带宽，也不会因为路数太高被限流拖垮。
 */
public final class AdaptiveWindow {
    private final int minWindow;
    /** v5.8：可运行时调整（WindowBudget 按活跃任务数重分配），故不再 final。 */
    private int maxWindow;
    private int current;
    private int successStreak; // 连续成功段数，用于节流“加窗”
    /** v5.9：爬升步长。默认 1（保守，逐路试探）；大窗口档位设为 8，对齐电脑版"升 8 路"。 */
    private int rampStep = 1;

    /** 以基准并发构造：起始=基准，下限≈基准的 1/4（至少 2），上限=基准的 2 倍。 */
    public AdaptiveWindow(int base) {
        this(base, Math.max(4, Math.max(1, base) * 2));
    }

    /**
     * v4.2：显式指定窗口上限。VideoDownloader 用 {@link SpeedKit#adaptiveWindowCap}
     * 传入按全局预算算好的上限，避免多链接时窗口×2突破预算（越下越慢的根因）。
     */
    public AdaptiveWindow(int base, int explicitMaxWindow) {
        int b = Math.max(1, base);
        this.minWindow = Math.max(2, b / 4);
        int cap = Math.max(b, explicitMaxWindow); // 上限不得低于起始基准
        this.maxWindow = cap;
        this.current = Math.max(this.minWindow, Math.min(this.maxWindow, b));
        this.successStreak = 0;
    }

    public int get() { return current; }
    public int min() { return minWindow; }
    public int max() { return maxWindow; }

    /**
     * v5.8：运行时调整上限（由 {@link WindowBudget} 按活跃任务数重分配）。
     * 只改上限、不直接拉高 current——爬升仍交给 onSuccess/onSpeed 的原有节流逻辑，
     * 因此不会瞬间多开连接；下调时立即收敛 current，已在飞任务由提交循环自然回收。
     * 调用方约定：只在下载主循环线程调用（VideoDownloader 每轮 poll 后应用）。
     */
    public void setMax(int newMax) {
        int m = Math.max(minWindow, newMax);
        if (m == maxWindow) return;
        maxWindow = m;
        if (current > m) current = m;
        successStreak = 0;
    }

    /**
     * 一段成功写出后调用：每隔“当前窗口大小”次成功才 +1，缓慢试探上限，
     * 避免刚降下来的窗口立刻又冲上去造成震荡。
     */
    public void onSuccess() {
        if (current >= maxWindow) { successStreak = 0; return; }
        successStreak++;
        int need = Math.max(2, current);
        if (successStreak >= need) {
            current = Math.min(maxWindow, current + rampStep);
            successStreak = 0;
        }
    }

    /** v5.9：设置爬升步长（大窗口档位加快试探，失败时仍由 onFailure 快速减半兜底）。 */
    public void setRampStep(int step) { rampStep = Math.max(1, step); }
    public int rampStep() { return rampStep; }

    /** 发生一次重试/失败后调用：窗口快速减半，但绝不低于下限。 */
    public void onFailure() {
        current = Math.max(minWindow, current / 2);
        successStreak = 0;
    }

    // ---------- v2.0：按实测速度探测，而非只数成功次数 ----------

    private long peakSpeed = 0;     // 观测到的峰值吞吐（字节/秒）
    private int slowSamples = 0;    // 连续低于峰值的样本数

    /**
     * 每段写出后传入「本段实际吞吐」，用真实速度判断窗口是否加过头。
     *
     * <p>旧逻辑只看成功次数、一路爬到上限，即使带宽早已跑满也继续加路数，只会增加连接开销。
     * 新逻辑：速度创新高就保留窗口并更快加档；连续 2 次掉到峰值的 70% 以下，说明带宽到顶，
     * 主动收一点窗口减少连接开销——用「速度」而非「次数」找最优点。</p>
     *
     * @param bytesPerSec 本段吞吐（字节/秒），<=0 表示样本无效（不计入）
     */
    public void onSpeed(long bytesPerSec) {
        if (bytesPerSec <= 0) return;
        if (bytesPerSec > peakSpeed) {
            peakSpeed = bytesPerSec;
            slowSamples = 0;
            if (current < maxWindow) current = Math.min(maxWindow, current + rampStep); // 速度还在涨：试探更高上限
            return;
        }
        if (peakSpeed > 0 && bytesPerSec * 10 < peakSpeed * 7) {
            slowSamples++;
            if (slowSamples >= 2 && current > minWindow) {
                current = Math.max(minWindow, current - 1); // 连续掉速：收一档，减连接开销
                slowSamples = 0;
                // v2.3 关键修复：降档时把峰值重置到当前实测速度。
                // 旧逻辑峰值只增不减，分段离散到达时一个虚高的瞬时速度会把峰值永久顶高，
                // 之后正常速度既超不过它（无法加档）、又被它判成掉速（反复降档），
                // 窗口一路锁死到最低 2 路且升不回来——这就是"越下越慢"的根因。
                // 重置后，速度只要回升超过当前实测值就能重新加档，窗口可升可降。
                peakSpeed = bytesPerSec;
            }
        } else {
            slowSamples = 0;
        }
    }

    public long peakSpeed() { return peakSpeed; }
}
