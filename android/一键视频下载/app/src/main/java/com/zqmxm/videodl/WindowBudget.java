package com.zqmxm.videodl;

import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * v5.8：活跃任务数感知的全局连接预算协调器（纯 Java，零 Android 依赖）。
 *
 * <p><b>背景</b>：v4.0/v4.2 的全局预算按「批次初始条数」一次性算好每条的窗口上限，
 * 之后就固定不变。真实日志（v5.7，三条链接、同时下 2 条、高速档）显示：
 * 任务#1 下完进入合成/保存后，剩下的任务#2 仍被钉在 8 路；
 * 任务#3 下完后 #2 独自跑了 6 分半，速度依旧 500~700 KB/s，
 * 完全没有因为"独占链路"而放开到实测甜点 12 路。合成与保存阶段并不消耗网络连接，
 * 却一直占着预算份额，属于白白浪费的提速空间。</p>
 *
 * <p><b>做法</b>：只把「正在网络下载」的任务登记为活跃。任一任务注册/注销时重新分配：
 * 活跃数 1 → 放开到单条甜点上限；活跃数 &gt;1 → 预算按条数平分（不超过多条基准）。
 * 总和始终不超过全局预算，避免重演 v4.1「窗口×2 突破预算→越下越慢」。
 * 回调把新的上限推给各下载器的 {@link AdaptiveWindow}，由它按原有
 * onSuccess/onSpeed 逻辑缓慢爬升或收缩，不会瞬间拉满连接触发 CDN 限流。</p>
 */
public final class WindowBudget {

    public interface Target {
        /** 本任务当前被允许的最大分段并发窗口。 */
        void onWindowCapChanged(int cap);
    }

    private final int budget;    // 全局连接预算（所有活跃任务之和的上限）
    private final int sweetCap;  // 单条活跃时的实测甜点上限
    private final int multiCap;  // 多条时每条的基准上限
    private final int minPer;    // 每条至少保留的路数
    private final List<Target> targets = new CopyOnWriteArrayList<>();
    private final Object lock = new Object();

    public WindowBudget(int budget, int sweetCap, int multiCap) {
        this(budget, sweetCap, multiCap, 2);
    }

    public WindowBudget(int budget, int sweetCap, int multiCap, int minPer) {
        this.budget = Math.max(1, budget);
        this.sweetCap = Math.max(1, sweetCap);
        this.multiCap = Math.max(1, multiCap);
        this.minPer = Math.max(1, minPer);
    }

    /**
     * 纯函数：给定活跃任务数，算出每条应得的窗口上限。便于自检直接验证分配规则。
     * 单条时给甜点区（不超过预算）；多条时预算平分且不超过基准；始终不低于 minPer。
     */
    public int capFor(int activeCount) {
        if (activeCount <= 0) return 0;
        if (activeCount == 1) return Math.min(sweetCap, budget);
        int per = budget / activeCount;
        if (per > multiCap) per = multiCap;
        if (per < minPer) per = minPer;
        return per;
    }

    /** 登记一个活跃下载任务，返回它当前被分配的上限，并触发全体重分配。 */
    public int register(Target t) {
        if (t == null) return 0;
        synchronized (lock) {
            targets.add(t);
            return rebalance();
        }
    }

    /** 注销（下载结束即调用，合成/保存阶段不再占用下载预算），触发全体重分配。 */
    public void unregister(Target t) {
        if (t == null) return;
        synchronized (lock) {
            if (targets.remove(t)) rebalance();
        }
    }

    public int activeCount() { return targets.size(); }
    public int budget() { return budget; }
    public int sweetCap() { return sweetCap; }

    /** 调用方必须持有 lock。 */
    private int rebalance() {
        int cap = capFor(targets.size());
        for (Target t : targets) {
            try { t.onWindowCapChanged(cap); } catch (Throwable ignored) { }
        }
        return cap;
    }
}
