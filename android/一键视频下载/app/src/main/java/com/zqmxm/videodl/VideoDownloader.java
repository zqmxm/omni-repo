package com.zqmxm.videodl;

import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletionService;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * 一键视频下载的核心编排逻辑，与 Android 解耦（纯 Java）。
 *
 * <p>流程：粘贴的网址 → 自动找 m3u8 → 解析分段 → 逐段下载（必要时 AES-128 解密）
 * → 按顺序合并成一个完整视频文件。全程无需人工干预。</p>
 *
 * <p>v1.9 起支持：① 每段下载后立即落盘（断点续传，重下跳过已完成段，不再内存堆积）；
 * ② 失败段进入二次重试队列，个别坏段不再毁掉整条视频；
 * ③ 自定义 Cookie / Referer / UA 贯穿全程。</p>
 *
 * <p>v7.5：下载在飞与按序写出彻底解耦——某个坏段卡住写指针时不再提前结束首轮，
 * 未提交的段仍并发下完，串行补抓只处理真正下失败的段；偶发 403 自动换身份重连。</p>
 */
public final class VideoDownloader {
    private static final int DEFAULT_CONCURRENCY = 16;
    /** v2.0：首轮快速失败——单段只试 2 次，坏段立刻丢给第二轮并发救，不让它占着连接槽死等。 */
    private static final int FIRST_ROUND_ATTEMPTS = 2;
    /** v4.9：深度重试从 12 次降到 4 次。旧版每段 12 轮×内层 3 次=48 次请求，坏段多时
     *  形成重试风暴击穿全局连接预算、触发站点更狠的限流。改为本层统一控制次数（内层不再重试），
     *  单坏段最多 4 次请求，配合失败队列的窗口化提交，救段更快且不拖垮整批。 */
    private static final int DEEP_ROUND_ATTEMPTS = 4;
    /** v7.4：并发深度重试仍救不回时，逐段串行补抓的次数（换 UA + 指数退避）。
     *  只在「少量坏段」这一收尾阶段使用，不参与首轮/深度重试并发，不会形成请求风暴。 */
    private static final int SERIAL_SALVAGE_ATTEMPTS = 6;
    /** v7.4：允许「先合并交付、标注缺口」的最大缺段数。超过仍判失败并保留缓存供续传。 */
    private static final int MAX_TOLERATED_MISSING = 2;

    private final CancelTokenHolder holder;
    private final int concurrency;
    /** v4.2：自适应窗口硬上限，由调用方按全局预算算好传入，防止多链接爬升突破预算。 */
    private final int windowCap;
    /** v5.8：线程池容量 = 单条活跃时的最大可能上限。窗口可动态放开，线程池必须预留足够线程；
     *  实际在飞数仍由 AdaptiveWindow.get() 控制，空闲线程不提交任务、不产生额外连接。 */
    private final int poolSize;
    /** v5.8：WindowBudget 回调写入的当前允许上限（跨线程），由下载主循环每轮应用。 */
    private volatile int dynamicCap = -1;

    /**
     * v3.0：网站声明的视频总时长（微秒，m3u8 所有 EXTINF 累加）。
     * download() 解析播放列表后填充，-1 表示该源没有 EXTINF（直播/直链）。
     * 供上层下载完成后与成品实际时长对比，拦截"一小时变几分钟"。
     */
    public volatile long expectedDurationUs = -1;

    /**
     * v3.3：m3u8 媒体列表的分段总数。download() 按此列表下载并合并全部段，缺段会抛异常。
     * 这是「视频物理完整」最可靠的证据（不依赖本机型时长读数），供上层做完整性交付判定。
     */
    public volatile int segmentCount = -1;

    /**
     * v5.4：本次媒体播放列表正文的内容指纹。download() 解析后填充，供上层写"合并完成标记"，
     * 合成阶段被杀后凭它校验缓存是否仍是同一播放列表（换源/换清晰度不复用旧 merged.ts）。
     */
    public volatile String playlistHash = "";

    /** v6.0：本次是视频直链（非 m3u8），上层据此跳过 TS→MP4 封装，按原容器交付。 */
    public volatile boolean directVideo = false;

    /** v6.0：直链实际格式（mp4/webm/mkv/flv/ts），供保存时决定后缀与 MIME。 */
    public volatile String directFormat = FormatKit.MP4;

    /** v6.0：抓址失败时的页面诊断摘要，供写诊断文件与日志导出。 */
    public volatile String lastDiagnosis = "";

    /** v6.1：命中 SSR 结构化数据里的无后缀 CDN 直链，强制走直链通道。 */
    public volatile boolean structuredDirectHit = false;

    /** v6.1.3：结构化数据里的备用播放地址，首选地址不可用时依次重试。 */
    public volatile java.util.List<String> structuredFallbacks = java.util.Collections.emptyList();

    /** v6.1：最后一次抓页的页面类型，供失败原因分类与可操作建议。 */
    public volatile PageScanKit.Kind lastPageKind = PageScanKit.Kind.EMPTY;

    /** v7.4：本次「跳过缺口先合并交付」的缺段数，0 表示完整交付。
     *  上层据此跳过写「合并完成标记」，保证下次重试能真正补回缺段。 */
    public volatile int toleratedMissing = 0;
    /** v7.4：跳过缺口时估算的时长缺口（微秒），仅供日志标注。 */
    public volatile long missingDurationUs = -1;

    /**
     * v6.2：JS 渲染兜底抓取器。由 Android 层（Service/Activity）注入一个基于 WebView 的实现，
     * 本类只依赖此接口、保持纯 Java 可自检。实现需在【主线程】跑 WebView 执行页面脚本，
     * 把 <video>/<source> 的 src、performance 资源列表、网络请求里的媒体地址收集后返回；
     * 找不到返回 null。抛异常由本类吞掉并继续原失败流程。
     */
    public interface JsFetcher {
        /** @return JS 执行后抓到的候选媒体地址（可多条，由 pickBestMedia 挑选）；找不到返回 null。 */
        java.util.List<String> fetch(String pageUrl, Http.CancelToken cancel);
    }

    /** v6.2：注入的 JS 兜底抓取器，默认 null（纯 Java 环境/自检不启用）。 */
    public volatile JsFetcher jsFetcher = null;
    /** v6.2：本次是否靠 JS 兜底抓到的地址（供日志/诊断区分）。 */
    public volatile boolean jsFetched = false;

    public interface Listener {
        void onStatus(String text);
        void onProgress(int done, int total, long bytes);
        void onDone(String path, long bytes);
        /** v4.6：任意分段【下载完成】即心跳（与是否连续写出无关），供看门狗判断任务活跃。
         *  默认空实现，兼容不关心进度的调用方。 */
        default void onHeartbeat() { }
        /** v4.8：任意分段【收到】（含乱序）即回调实时进度，供通知栏刷新——切后台也能看到
         *  分段数/字节在持续增长，不再因为通知栏只显示"完成任务数 0/2"而误以为卡死。
         *  received=已收到段数(含乱序缓存)，total=总段数，bytes=累计收到字节。
         *  默认空实现，兼容不关心进度的调用方。 */
        default void onSegmentsReceived(int received, int total, long bytes) { }
    }

    public static final class CancelTokenHolder {
        public Http.CancelToken token = new Http.CancelToken();
        /** 区分「暂停」与「取消」：暂停保留缓存供续传，取消也一样，仅状态文案不同。 */
        public volatile boolean pauseRequested = false;
        public void cancel() { if (token != null) token.cancel(); }
        public void pause() { pauseRequested = true; cancel(); }
        public boolean isCancelled() { return token != null && token.cancelled; }
        public boolean isPaused() { return pauseRequested; }
    }

    public VideoDownloader() { this(DEFAULT_CONCURRENCY); }

    public VideoDownloader(int concurrency) {
        this(concurrency, Math.max(4, concurrency * 2)); // 兼容旧调用：上限=基准×2
    }

    /** v4.2：显式指定并发基准与自适应上限（上限按全局预算算好，防多链接突破预算）。 */
    public VideoDownloader(int concurrency, int windowCap) {
        this(concurrency, windowCap, windowCap);
    }

    /** v5.8：额外指定线程池容量（单条甜点上限），供动态窗口放开时使用。 */
    public VideoDownloader(int concurrency, int windowCap, int poolSize) {
        this.holder = new CancelTokenHolder();
        // v5.9：硬夹由 64 放开到 128（对齐电脑版 v1.0.12 的 AUTO_MAX=128）。
        // 部分 CDN 单连接仅 ~12KB/s、每段固定延迟 ~2s 但几乎不封并发，
        // 只有高并发才能捡回被服务端限速浪费掉的带宽；默认档位不受影响。
        this.concurrency = Math.max(1, Math.min(128, concurrency));
        this.windowCap = Math.max(this.concurrency, Math.min(128, windowCap));
        this.poolSize = Math.max(this.windowCap, Math.min(128, Math.max(1, poolSize)));
    }

    /** v5.8：由 WindowBudget 在活跃任务数变化时回调；只记录目标，主循环线程负责应用。 */
    public void setWindowCap(int cap) { dynamicCap = cap; }

    private void applyDynamicWindow(AdaptiveWindow adaptive) {
        int cap = dynamicCap;
        if (cap > 0) adaptive.setMax(cap);
    }

    public CancelTokenHolder cancelToken() { return holder; }

    /** 旧签名：默认请求头、不启用磁盘续传。 */
    public String download(String inputUrl, String referer, File outputFile, Listener listener)
            throws Exception {
        return download(inputUrl, referer, outputFile, listener, RequestKit.defaults(), null);
    }

    /**
     * 完整下载。
     *
     * @param req   自定义请求头（Cookie/Referer/UA），null 视作默认
     * @param cache 分段磁盘缓存；非 null 时启用断点续传（重下跳过已完成段）
     */
    public String download(String inputUrl, String referer, File outputFile, Listener listener,
                           RequestKit req, SegmentCache cache) throws Exception {
        final RequestKit request = req == null ? RequestKit.defaults() : req;
        // v3.4：复用构造时创建的 token，绝不 new 新 token 覆盖——否则用户在解析阶段点的
        // 取消/暂停会设置到旧 token 上，被这里覆盖后信号丢失，任务卡死且"点了没反应"。
        Http.CancelToken cancel = holder.token;
        if (cancel == null) { cancel = new Http.CancelToken(); holder.token = cancel; }
        // 若下载真正开始前用户已点取消/暂停，直接结束，不发起任何网络请求
        if (cancel.cancelled) throw new Http.CanceledException("已取消下载");

        String pageUrl = inputUrl.trim();

        // v7.0：把「实际会发出的请求头」和「签名时效」写进日志，403 时不再靠猜。
        notifyStatus(listener, request.describe());
        String sigHint = CatLinkKit.signatureHint(pageUrl);
        if (sigHint != null) notifyStatus(listener, "签名时效：" + sigHint);

        String m3u8Url = resolveM3u8(pageUrl, referer, request, listener, cancel);
        if (m3u8Url == null) {
            // v2.1：页面被 Cloudflare 拦时给出针对性提示（否则用户不知道要填请求头）
            String pageHeaders = Http.peekHeaders(pageUrl, referer, request, cancel);
            if (NetworkGuard.looksLikeCloudflare(pageHeaders)) {
                throw new IllegalStateException(
                        "这个网站有 Cloudflare 防护，自动抓取被拦住了。\n" +
                        "请在「高级：请求头」里填入该网站的 Cookie 和 Referer 后重试；" +
                        "或直接复制 m3u8 地址粘贴进来。");
            }
            // v6.0：抓址失败写出页面诊断文件（电脑版口径），并把摘要刷进状态/日志供导出排查
            String diag = lastDiagnosis;
            String diagPath = writeDiagnosis(outputFile, diag, pageUrl);
            if (diag != null && !diag.isEmpty()) {
                String brief = diag.replace('\n', ' ');
                if (brief.length() > 260) brief = brief.substring(0, 260);
                notifyStatus(listener, "解析诊断：" + brief + "（完整诊断见 " + diagPath + "）");
            }
            // v6.1：按页面类型给出真正的原因与下一步，不再一律「没能找到 m3u8」
            throw new IllegalStateException(
                    PageScanKit.advice(lastPageKind, pageUrl) + "\n" +
                    (diagPath == null ? "" : "已把页面诊断写到：" + diagPath));
        }

        // v6.0 直链视频专门处理（电脑版 v1.0.17 口径）：以前拿到 .mp4 直链仍去 getText +
        // parseMedia，必然报"播放列表里没有可用的视频分段"。现在流式下载 + Range 断点续传，
        // 直连原容器交付，上层跳过 TS→MP4 封装。
        if (UrlKit.isDirectVideo(m3u8Url) || structuredDirectHit) {
            directVideo = true;
            directFormat = UrlKit.directExt(m3u8Url);
            expectedDurationUs = -1;   // 直链没有 EXTINF
            segmentCount = -1;         // 直链没有分段
            playlistHash = "direct|" + m3u8Url;
            return downloadDirectWithFallback(m3u8Url, referer, request, outputFile, listener, cancel);
        }
        notifyStatus(listener, "找到视频地址，开始解析分段");

        // v2.1：探测视频 CDN 类型。Cloudflare 站点自动采用保守并发，避免触发限流反而更慢。
        String videoHeaders = Http.peekHeaders(m3u8Url, referer, request, cancel);
        boolean cloudflare = NetworkGuard.looksLikeCloudflare(videoHeaders);
        int effConcurrency = NetworkGuard.suggestConcurrency(concurrency, cloudflare, 0);
        if (cloudflare) {
            notifyStatus(listener, "检测到 CDN 防护，已自动切换低并发稳定模式（防止限流变慢）");
        }

        String mainText;
        try {
            mainText = getTextDiag(m3u8Url, referer, request, cancel, listener);
        } catch (java.io.IOException e) {
            // v6.9：master 列表被来源校验挡住时，若地址形如 variant=master，
            // 自动改用同一条流的 480p 子列表（猫抓常同时给出这两条）。
            String fallback = variantFallback(m3u8Url);
            if (fallback == null) throw e;
            notifyStatus(listener, "主播放列表取不到，自动改用 480p 清晰度");
            m3u8Url = fallback;
            mainText = getTextDiag(m3u8Url, referer, request, cancel, listener);
        }
        String mediaUrl = m3u8Url;
        String mediaText = mainText;
        if (M3u8Parser.isMaster(mainText)) {
            notifyStatus(listener, "检测到多清晰度，正在选择最高画质");
            String best = M3u8Parser.pickBestVariant(mainText, m3u8Url);
            if (best == null) throw new IllegalStateException("播放列表里找不到可用清晰度");
            mediaUrl = best;
            mediaText = getTextDiag(mediaUrl, referer, request, cancel, listener);
        }

        // v3.0：累加 EXTINF 得到网站声明的总时长，作为成品时长校验的权威基准。
        expectedDurationUs = M3u8Parser.sumExtInf(mediaText);
        if (expectedDurationUs > 0) {
            notifyStatus(listener, "已读取网站声明时长 " + PtsKit.humanDuration(expectedDurationUs)
                    + "，完成后将自动核对");
        }

        List<Segment> segments = M3u8Parser.parseMedia(mediaText, mediaUrl);
        if (segments.isEmpty()) throw new IOException("播放列表里没有可用的视频分段");
        final int total = segments.size();
        segmentCount = total; // v3.3：暴露段数，作为下载完整性可靠证据

        File parent = outputFile.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();

        // v2.0：既有缓存决定走「磁盘续传」，无缓存且段数少走「内存快路径」（省每段 4 次磁盘 IO）。
        // v4.9：① 缓存校验加入播放列表内容指纹（换清晰度/换源但段数相同不再错拼）；
        //      ② 内存快路径额外用声明时长估算总字节，高码率短片改走磁盘防 OOM。
        String listHash = SegmentCache.contentHash(mediaText);
        playlistHash = listHash; // v5.4：暴露给上层写合并完成标记
        int cachedCount = 0;
        if (cache != null && cache.valid(total, listHash)) {
            for (int i = 0; i < total; i++) if (cache.has(i)) cachedCount++;
        } else if (cache != null) {
            cachedCount = 0; // 内容指纹不匹配：旧缓存作废，绝不拼接
        }
        // 估算总字节：按声明时长 × 保守 2Mbps(≈250KB/s)；时长未知时传 -1 退回纯段数判定
        long estimatedBytes = expectedDurationUs > 0 ? (expectedDurationUs / 1_000_000L) * 256L * 1024L : -1;
        boolean useDisk = cache != null && !SegmentCache.preferMemory(total, cachedCount > 0, estimatedBytes);
        if (useDisk && !cache.valid(total, listHash)) cache.init(total, listHash);
        SegmentSink sink = useDisk ? new DiskSink(cache) : new MemorySink();
        if (cachedCount > 0) {
            notifyStatus(listener, "发现 " + cachedCount + "/" + total + " 段缓存，断点续传中");
        } else if (!useDisk) {
            notifyStatus(listener, "短片走内存快路径，省去逐段落盘开销");
        }
        notifyStatus(listener, "共 " + total + " 个分段，开始 " + effConcurrency + " 路自适应下载并合并");

        String initUri = null;
        for (Segment seg : segments) {
            if (seg.mapUri != null) { initUri = seg.mapUri; break; }
        }

        final ConcurrentHashMap<String, byte[]> keyCache = new ConcurrentHashMap<>();
        // v4.2：用调用方按全局预算算好的窗口上限，杜绝多链接时窗口×2突破预算（越下越慢根因）。
        final AdaptiveWindow adaptive = new AdaptiveWindow(effConcurrency, windowCap);
        // v5.9：大窗口档位（超频 128 路）加快爬升步长，避免从 32 路逐路爬到 128 路要几十秒；
        // 失败仍由 onFailure 减半 + onSpeed 收敛，不会一路狂飙。
        if (windowCap >= 64) adaptive.setRampStep(8);
        // v5.8：线程池按「单条活跃时的最大可能上限」建，窗口才能在运行时放开到甜点区；
        // 实际在飞数仍由 adaptive.get() 约束，空闲线程不产生连接。
        ExecutorService pool = Executors.newFixedThreadPool(Math.max(adaptive.max(), poolSize));
        CompletionService<Chunk> completion = new ExecutorCompletionService<>(pool);
        WriteState st = new WriteState(total);
        List<Integer> failed = new ArrayList<>();
        // v5.9 真流水线：把「下载在飞数」与「待写缓冲」从写指针上解耦。
        // 旧版补位条件是 submitted - next < 窗口（next=写指针）：某一段慢，
        // 后面段即使全部下完也因写指针不动而停止提交新任务，管线被一段拖死
        // （电脑版 v1.0.15 实测三个真实站点都存在此队头阻塞，修后 milan +56%、kara 翻倍）。
        // 新版：active=在飞任务数，ready=已就绪但尚未按序写出的段数；
        // 补位只受 active<窗口 与 ready<窗口*2 约束，任意段完成立刻补位，
        // 写文件时仍严格按原顺序（drainReady），成品顺序不受影响。
        final int[] active = {0};
        final int[] ready = {cachedCount}; // 缓存命中的段已在 sink 中就绪，计入初始待写缓冲
        // v4.8：按【已收到】分段统计进度（含乱序、含缓存命中），与连续写出进度解耦。
        // 旧版通知栏进度只认连续写出的 st.done，乱序下载/某段卡住时会长时间凝在原地，
        // 切后台看通知栏就像"卡死"。这里单独累计，任意段一收到就回调刷新通知栏。
        final int[] receivedCount = { cachedCount };
        final long[] receivedBytes = { 0L };
        // v7.5：待写缓冲上限与「自适应并发窗口」解耦。旧版直接用 adaptive.get()*2，
        // 窗口因限速降到 7 时上限只有 14：一个坏段卡住写指针，后面已下完的段全堆在
        // 缓冲里写不出，ready 瞬间触顶 → 补位停止 → active=0 → 首轮提前 break，
        // 剩下上百段【从没提交过】却被当成坏段推给串行补抓，白白拖几分钟。
        // 磁盘缓存落盘不占内存，给足缓冲；内存快路径（短片段数少）保守些。
        final int bufferCap = useDisk ? Math.max(64, effConcurrency * 4)
                                      : Math.max(16, effConcurrency * 2);
        final int hardBufferCap = useDisk ? total : Math.max(32, effConcurrency * 4);
        if (listener != null) listener.onSegmentsReceived(receivedCount[0], total, receivedBytes[0]);

        try (OutputStream fos = new BufferedOutputStream(new FileOutputStream(outputFile), 256 * 1024)) {
            applyDynamicWindow(adaptive); // v5.8：应用注册时分配的初始上限
            if (initUri != null) {
                byte[] init = fetchSegment(initUri, referer, request, cancel, false, DEEP_ROUND_ATTEMPTS);
                fos.write(init);
                st.bytes += init.length;
            }

            // lambda 只能捕获 effectively final 的引用，而 cancel 在上面做过补建赋值。
            final Http.CancelToken dlCancel = cancel;
            // v5.9：补位器（对齐电脑版 fill_window）。先无条件跳过已在 sink 的缓存段
            // （它们不产生新缓冲，不受 ready 上限约束），再按「在飞数 + 待写缓冲」补新任务。
            final Runnable fillWindow = () -> {
                while (st.submitted < total && sink.has(st.submitted)) st.submitted++;
                while (st.submitted < total && active[0] < adaptive.get()
                        && ready[0] < bufferCap) {
                    if (sink.has(st.submitted)) { st.submitted++; continue; }
                    completion.submit(chunkTask(st.submitted, segments.get(st.submitted), keyCache,
                            referer, request, dlCancel, false));
                    st.submitted++;
                    active[0]++;
                }
            };
            // v7.5：收尾强制补位。写指针被坏段卡住、普通补位因缓冲触顶停摆时，
            // 只要还有【从未提交过】的段，就按窗口硬补（磁盘缓存下不受 ready 约束）。
            // 这样首轮把能并发下的段全部下完，串行补抓只剩真·坏段。
            final Runnable forceFill = () -> {
                while (st.submitted < total && sink.has(st.submitted)) st.submitted++;
                while (st.submitted < total && active[0] < Math.max(1, adaptive.get())
                        && ready[0] < hardBufferCap) {
                    if (sink.has(st.submitted)) { st.submitted++; continue; }
                    completion.submit(chunkTask(st.submitted, segments.get(st.submitted), keyCache,
                            referer, request, dlCancel, false));
                    st.submitted++;
                    active[0]++;
                }
            };

            // 第一轮：提交本地没有的段，按完成顺序回收；失败段进入 failed 队列
            fillWindow.run();
            ready[0] -= drainReady(sink, fos, listener, st, adaptive);

            int seenRetries = 0;
            long lastSpeedProbeMs = System.currentTimeMillis();
            long probeBytes = 0;
            boolean slowHinted = false; // v2.1：掉速收敛提示只发一次，避免刷屏
            while (st.next < total) {
                applyDynamicWindow(adaptive); // v5.8：活跃任务数变化后重分配的窗口上限
                if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                if (active[0] == 0) {
                    // v7.5：在飞清空不等于结束。先按序落盘释放缓冲再补位；
                    // 若只是「写指针被坏段卡住 + 缓冲触顶」导致补不进，但还有从未提交过的段，
                    // 就用 forceFill 继续并发下完，绝不提前 break（否则那几百段会被误判成坏段）。
                    // 只有 submitted>=total 且无在飞，才交给深度重试/串行补抓处理真缺口。
                    ready[0] -= drainReady(sink, fos, listener, st, adaptive);
                    if (st.next >= total) break;
                    fillWindow.run();
                    if (active[0] == 0 && st.submitted < total) forceFill.run();
                    if (active[0] == 0) break;
                    continue;
                }
                // v4.3：take() 改为带超时 poll——旧版在某个分段网络请求挂起时永久阻塞，
                // 用户点取消/看门狗判死都收不到信号，任务卡死占着线程槽。每 1s 醒来复查取消标记。
                Future<Chunk> fut = completion.poll(1, TimeUnit.SECONDS);
                if (fut == null) {
                    if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                    continue; // 还没有段完成，继续等（但每轮都检查取消，不再无限睡死）
                }
                Chunk chunk = fut.get();
                active[0]--;
                if (chunk.error != null) {
                    failed.add(chunk.index);
                } else {
                    sink.put(chunk.index, chunk.data);
                    ready[0]++; // v5.9：计入待写缓冲
                    probeBytes += chunk.data.length;
                    // v4.6：任意分段下载成功即心跳。乱序下载时 drainReady 可能卡在缺的连续段上
                    // 长时间不触发 onProgress，若只看连续写出进度会误判"3分钟无进展"而误杀慢站。
                    if (listener != null) listener.onHeartbeat();
                    // v4.8：按已收到分段刷新通知栏进度（含乱序），切后台也能看到段数/字节在涨。
                    receivedCount[0]++;
                    receivedBytes[0] += chunk.data.length;
                    if (listener != null) listener.onSegmentsReceived(receivedCount[0], total, receivedBytes[0]);
                }
                if (cancel.retries > seenRetries) {
                    seenRetries = cancel.retries;
                    adaptive.onFailure();
                }
                // v2.0：每 500ms 用真实吞吐探测一次窗口，而非只数成功次数盲目加路数。
                // v4.0 修复误降档：旧版 `if (elapsed>=500 && probeBytes>0)` 里，若某个窗口
                // 恰好没有段完成（probeBytes==0，常见于大段下载中），时间戳 lastSpeedProbeMs
                // 不更新 → 下个采样窗口被拉长到几秒 → bps 被摊薄成很低的值 → 误判掉速降档，
                // 窗口一路萎缩、越下越慢。修复：时间窗口独立推进，无数据也重置计时起点，
                // 只用真实经过时间算 bps，杜绝摊薄误判。
                long now = System.currentTimeMillis();
                long elapsed = now - lastSpeedProbeMs;
                if (elapsed >= 500) {
                    if (probeBytes > 0) {
                        long bps = probeBytes * 1000L / elapsed;
                        adaptive.onSpeed(bps);
                        // v2.1：CF 站点持续掉速、窗口已收敛到低于用户档位时，提示原因（只提示一次）
                        if (cloudflare && !slowHinted && adaptive.get() < effConcurrency) {
                            slowHinted = true;
                            notifyStatus(listener, "带宽或服务器限速，已自动降到 " + adaptive.get()
                                    + " 路稳定下载（换 WiFi / 同时下1条会更快）");
                        }
                    }
                    lastSpeedProbeMs = now;   // 无论有没有数据都推进计时，避免窗口被拉长
                    probeBytes = 0;
                }
                // v5.9：任意一段完成即「按序落盘能写多少写多少」+「立刻补位」，
                // 下载在飞数与写指针完全解耦，管线不再被一段慢段拖死。
                ready[0] -= drainReady(sink, fos, listener, st, adaptive);
                fillWindow.run();
                if (active[0] == 0 && st.submitted < total) forceFill.run();
            }

            // 第二轮 v4.9：失败段深度重试【窗口化提交】。旧版把所有失败段一次性 submit，
            // 坏段多时瞬间发出几十上百个请求，击穿全局连接预算、触发站点更狠的限流（越救越慢）。
            // 现在和首轮一样受 adaptive 窗口约束：池中在飞数 < 窗口才补下一个，边回收边提交。
            if (!failed.isEmpty() && !cancel.cancelled) {
                notifyStatus(listener, "有 " + failed.size() + " 段没下到，正在并发深度重试…");
                int deepSubmitted = 0;
                int deepActive = 0;
                int rescued = 0;
                while (deepActive > 0 || deepSubmitted < failed.size()) {
                    applyDynamicWindow(adaptive); // v5.8：深度重试同样遵守动态预算
                    if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                    // 按窗口补位：在飞数没到窗口上限、待写缓冲未超限才提交下一个失败段
                    while (deepActive < Math.max(1, adaptive.get()) && ready[0] < bufferCap
                            && deepSubmitted < failed.size()) {
                        Integer idx = failed.get(deepSubmitted++);
                        if (sink.has(idx)) continue;
                        completion.submit(chunkTask(idx, segments.get(idx), keyCache,
                                referer, request, cancel, true));
                        deepActive++;
                    }
                    if (deepActive == 0) break; // 剩下的都已缓存命中
                    Future<Chunk> fut = completion.poll(1, TimeUnit.SECONDS);
                    if (fut == null) {
                        if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                        continue;
                    }
                    Chunk chunk = fut.get();
                    deepActive--;
                    if (chunk.error == null && chunk.data != null) {
                        sink.put(chunk.index, chunk.data);
                        ready[0]++; // v5.9：计入待写缓冲
                        rescued++;
                        // v4.8：深度重试救回的段也计入收到进度，通知栏实时反映
                        receivedCount[0]++;
                        receivedBytes[0] += chunk.data.length;
                        if (listener != null) listener.onSegmentsReceived(receivedCount[0], total, receivedBytes[0]);
                        if (listener != null) listener.onHeartbeat();
                    }
                    // v5.9：边救边按序落盘，及时释放待写缓冲，避免失败段多时堆积
                    ready[0] -= drainReady(sink, fos, listener, st, adaptive);
                }
                notifyStatus(listener, "并发深度重试救回 " + rescued + "/" + failed.size() + " 段");
                ready[0] -= drainReady(sink, fos, listener, st, adaptive);
            }

            // v7.5 兜底：若任何路径下仍有「从未提交过」的段，先用并发窗口补抓，
            // 而不是丢给串行补抓慢慢跑。这些段根本没下过，不该被算作坏段。
            int neverSubmitted = total - st.submitted;
            if (neverSubmitted > 0 && !cancel.cancelled) {
                notifyStatus(listener, "还有 " + neverSubmitted
                        + " 段未开始下载，正在并发补跑（不按坏段串行处理）…");
                int nsSubmitted = 0;
                int nsActive = 0;
                while (nsActive > 0 || nsSubmitted < neverSubmitted) {
                    applyDynamicWindow(adaptive);
                    if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                    while (nsActive < Math.max(1, adaptive.get()) && nsSubmitted < neverSubmitted) {
                        while (st.submitted < total && sink.has(st.submitted)) st.submitted++;
                        if (st.submitted >= total) { nsSubmitted = neverSubmitted; break; }
                        completion.submit(chunkTask(st.submitted, segments.get(st.submitted), keyCache,
                                referer, request, cancel, true));
                        st.submitted++;
                        nsSubmitted++;
                        nsActive++;
                    }
                    if (nsActive == 0) break;
                    Future<Chunk> fut = completion.poll(1, TimeUnit.SECONDS);
                    if (fut == null) {
                        if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                        continue;
                    }
                    Chunk chunk = fut.get();
                    nsActive--;
                    if (chunk.error == null && chunk.data != null) {
                        sink.put(chunk.index, chunk.data);
                        ready[0]++;
                        receivedCount[0]++;
                        receivedBytes[0] += chunk.data.length;
                        if (listener != null) {
                            listener.onSegmentsReceived(receivedCount[0], total, receivedBytes[0]);
                            listener.onHeartbeat();
                        }
                    }
                    ready[0] -= drainReady(sink, fos, listener, st, adaptive);
                }
                ready[0] -= drainReady(sink, fos, listener, st, adaptive);
            }

            // v7.5 第四轮：串行单段补抓，只处理【真正下失败】的少量段。
            // 多为 CDN 对单个分片的偶发限流：逐段串行、换身份 UA、指数退避再试。
            List<Integer> stillMissing = new ArrayList<>();
            for (int i = st.next; i < total; i++) if (!sink.has(i)) stillMissing.add(i);
            if (!stillMissing.isEmpty() && !cancel.cancelled) {
                notifyStatus(listener, "还有 " + stillMissing.size()
                        + " 段没救回，正在串行单段补抓（换 UA / 慢重试）…");
                int saved = 0;
                String lastErr = "";
                for (Integer idx : stillMissing) {
                    if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
                    if (sink.has(idx)) continue;
                    try {
                        byte[] data = fetchChunk(segments.get(idx), keyCache, referer, request, cancel,
                                SERIAL_SALVAGE_ATTEMPTS, true, true);
                        sink.put(idx, data);
                        ready[0]++;
                        saved++;
                        receivedCount[0]++;
                        receivedBytes[0] += data.length;
                        if (listener != null) {
                            listener.onSegmentsReceived(receivedCount[0], total, receivedBytes[0]);
                            listener.onHeartbeat();
                        }
                    } catch (Http.CanceledException ce) {
                        throw ce;
                    } catch (Throwable e) {
                        lastErr = e.getMessage() == null ? e.toString() : e.getMessage();
                    }
                    ready[0] -= drainReady(sink, fos, listener, st, adaptive);
                }
                notifyStatus(listener, "串行单段补抓救回 " + saved + "/" + stillMissing.size() + " 段"
                        + (saved == 0 && !lastErr.isEmpty() ? "（末次错误：" + lastErr + "）" : ""));
                ready[0] -= drainReady(sink, fos, listener, st, adaptive);
            }

            int missing = 0;
            List<Integer> missingIdx = new ArrayList<>();
            for (int i = st.next; i < total; i++) {
                if (!sink.has(i)) { missing++; missingIdx.add(i); }
            }
            if (missing > 0) {
                boolean tolerable = missing <= MAX_TOLERATED_MISSING
                        && missing * 100L <= total; // 不超过 1%
                if (!tolerable) {
                    throw new IOException("有 " + missing + " 段深度重试后仍失败，视频无法完整合并"
                            + "（已完成段已保留，点继续可续传）");
                }
                // v7.4：少量缺口不再整条判死——跳过缺口把后续段按序写出，先交付可看的成品并标注。
                toleratedMissing = missing;
                long perSegUs = expectedDurationUs > 0 ? expectedDurationUs / total : -1;
                missingDurationUs = perSegUs > 0 ? perSegUs * missing : -1;
                drainReadyTolerant(sink, fos, listener, st, adaptive, missing);
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < missingIdx.size(); i++) {
                    if (i > 0) sb.append('、');
                    sb.append('#').append(missingIdx.get(i) + 1);
                }
                notifyStatus(listener, "⚠ 有 " + missing + " 段（" + sb
                        + "）补抓后仍未下到，已跳过缺口先合并交付"
                        + (missingDurationUs > 0 ? "，时长约少 " + PtsKit.humanDuration(missingDurationUs) : "")
                        + "；建议点继续/重试补回，或换网络重下");
            }
        } finally {
            pool.shutdownNow();
        }

        if (listener != null) listener.onDone(outputFile.getAbsolutePath(), st.bytes);
        return outputFile.getAbsolutePath();
    }

    /** 写出状态（每个下载任务一份，避免静态变量在多视频并发时串数据）。 */
    private static final class WriteState {
        final int total;
        int next = 0;
        int submitted = 0;
        int done = 0;
        long bytes = 0;
        WriteState(int total) { this.total = total; }
    }

    /**
     * 把从 next 开始、已就绪的连续段按序写出（严格保序，杜绝乱序拼接）。
     * v5.9：返回本次写出的段数，供调用方维护「待写缓冲」计数，实现下载与写盘解耦。
     */
    /**
     * v7.4：仅收尾阶段使用。允许跳过最多 maxSkip 个缺口，把后面已就绪的段按原顺序写出。
     * 与 drainReady 一样严格保序；缺口位置留空不写任何字节，成品时长会有对应缺口并在日志标注。
     * @return 实际写出的段数
     */
    private static int drainReadyTolerant(SegmentSink sink, OutputStream fos, Listener listener,
                                          WriteState st, AdaptiveWindow adaptive,
                                          int maxSkip) throws IOException {
        int wrote = 0;
        int skipped = 0;
        while (st.next < st.total) {
            if (sink.has(st.next)) {
                byte[] data = sink.get(st.next);
                fos.write(data);
                st.bytes += data.length;
                st.done++;
                st.next++;
                sink.remove(st.next - 1);
                adaptive.onSuccess();
                wrote++;
                if (listener != null) listener.onProgress(st.done, st.total, st.bytes);
            } else if (skipped < maxSkip) {
                skipped++;
                st.next++;
            } else {
                break;
            }
        }
        return wrote;
    }

    private static int drainReady(SegmentSink sink, OutputStream fos, Listener listener,
                                  WriteState st, AdaptiveWindow adaptive) throws IOException {
        int wrote = 0;
        while (st.next < st.total && sink.has(st.next)) {
            byte[] data = sink.get(st.next);
            fos.write(data);
            st.bytes += data.length;
            st.done++;
            st.next++;
            sink.remove(st.next - 1);
            adaptive.onSuccess();
            wrote++;
            if (listener != null) listener.onProgress(st.done, st.total, st.bytes);
        }
        return wrote;
    }

    /** 分段落盘目标：磁盘缓存（可续传）或内存（兼容旧调用）。 */
    private interface SegmentSink {
        boolean has(int i);
        void put(int i, byte[] data) throws IOException;
        byte[] get(int i) throws IOException;
        void remove(int i);
    }

    private static final class DiskSink implements SegmentSink {
        private final SegmentCache cache;
        DiskSink(SegmentCache cache) { this.cache = cache; }
        public boolean has(int i) { return cache.has(i); }
        public void put(int i, byte[] d) throws IOException { cache.write(i, d); }
        public byte[] get(int i) throws IOException { return cache.read(i); }
        public void remove(int i) { File f = cache.fileOf(i); if (f.exists()) f.delete(); }
    }

    private static final class MemorySink implements SegmentSink {
        private final Map<Integer, byte[]> map = new HashMap<>();
        public boolean has(int i) { return map.containsKey(i); }
        public void put(int i, byte[] d) { map.put(i, d); }
        public byte[] get(int i) { return map.get(i); }
        public void remove(int i) { map.remove(i); }
    }

    private static final class Chunk {
        final int index;
        final byte[] data;
        final String error;
        Chunk(int index, byte[] data) { this(index, data, null); }
        Chunk(int index, byte[] data, String error) { this.index = index; this.data = data; this.error = error; }
    }

    /** 单段下载+解密任务，失败以 Chunk.error 返回而非抛异常（供失败队列收集）。 */
    private Callable<Chunk> chunkTask(final int index, final Segment seg,
                                      final ConcurrentHashMap<String, byte[]> keyCache,
                                      final String referer, final RequestKit request,
                                      final Http.CancelToken cancel, final boolean deep) {
        return () -> {
            if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
            try {
                byte[] chunk = fetchChunk(seg, keyCache, referer, request, cancel,
                        deep ? DEEP_ROUND_ATTEMPTS : FIRST_ROUND_ATTEMPTS, false, false);
                return new Chunk(index, chunk);
            } catch (Http.CanceledException ce) {
                throw ce;
            } catch (Throwable e) {
                String m = e.getMessage() == null ? e.toString() : e.getMessage();
                return new Chunk(index, null, m);
            }
        };
    }

    /**
     * v7.4：抽出「取单段 + AES-128 解密」，供并发任务与收尾串行补抓共用，避免两处逻辑分叉。
     * rotateUa / longBackoff 仅串行补抓开启：换身份 UA、指数退避，应对偶发单分片限流。
     */
    private byte[] fetchChunk(Segment seg, ConcurrentHashMap<String, byte[]> keyCache,
                              String referer, RequestKit request, Http.CancelToken cancel,
                              int attempts, boolean rotateUa, boolean longBackoff) throws Exception {
        boolean tsMode = seg.keyUri == null && seg.mapUri == null;
        byte[] chunk = fetchSegment(seg.url, referer, request, cancel, tsMode,
                attempts, rotateUa, longBackoff);
        if (seg.keyUri != null) {
            byte[] key = keyCache.get(seg.keyUri);
            if (key == null) {
                key = fetchSegment(seg.keyUri, referer, request, cancel, false,
                        attempts, rotateUa, longBackoff);
                byte[] old = keyCache.putIfAbsent(seg.keyUri, key);
                if (old != null) key = old;
            }
            byte[] iv = seg.iv != null ? Crypto.hexToBytes(seg.iv) : Crypto.ivFromSequence(seg.sequence);
            if (iv == null || iv.length != 16) iv = Crypto.ivFromSequence(seg.sequence);
            chunk = Crypto.decrypt(chunk, key, iv);
        }
        return chunk;
    }

    /** 下载单段并校验；maxAttempts 越大重试越多（失败段深度重试时加大）。
     *  v4.9 重写：① 消除双重重试——内层改用单次 getBytes，重试次数完全由本层 maxAttempts 控制，
     *  旧版「内层 getBytesWithRetry 3 次 × 外层 12 次 = 单坏段 48 请求」的重试风暴被根除；
     *  ② 区分错误类型——网络超时/重置用【原 URL】重试（追加参数无意义还破坏签名），
     *  仅当 HTTP 200 却拿到假 404/HTML 页面时，才对【无签名】URL 加破缓存参数救回。 */
    private byte[] fetchSegment(String url, String referer, RequestKit request, Http.CancelToken cancel,
                                boolean tsMode, int maxAttempts) throws java.io.IOException {
        return fetchSegment(url, referer, request, cancel, tsMode, maxAttempts, false, false);
    }

    /** v7.4：新增 rotateUa（每次换身份 UA）与 longBackoff（指数退避），只在串行补抓阶段开启。 */
    private byte[] fetchSegment(String url, String referer, RequestKit request, Http.CancelToken cancel,
                                boolean tsMode, int maxAttempts, boolean rotateUa,
                                boolean longBackoff) throws java.io.IOException {
        java.io.IOException last = null;
        boolean signed = hasSignatureQuery(url); // 带防盗链签名的 URL 追加任何 query 都会 403
        boolean cacheBust = false;                // 仅"假404"且无签名时才破缓存
        String[] uas = (rotateUa || maxAttempts > 1) ? IdentityKit.identities(request) : null;
        boolean rotate403 = false; // v7.5：偶发 403 时临时换身份重连
        for (int attempt = 0; attempt < maxAttempts; attempt++) {
            if (cancel.cancelled) throw new Http.CanceledException("已取消下载");
            if (attempt > 0) {
                long sleepMs = longBackoff
                        ? Math.min(400L * (1L << Math.min(attempt, 4)), 6000L)
                        : Math.min(150L * attempt, 800L);
                try { Thread.sleep(sleepMs); } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    throw new Http.CanceledException("已取消下载");
                }
            }
            RequestKit attemptReq = (uas == null || uas.length == 0 || !(rotateUa || rotate403))
                    ? request : request.withUa(uas[attempt % uas.length]);
            String target = (cacheBust && !signed)
                    ? url + (url.contains("?") ? "&" : "?") + "_vdl=" + System.nanoTime()
                    : url;
            try {
                byte[] data = Http.getBytes(target, referer, 64 * 1024 * 1024, cancel, attemptReq);
                if (TsKit.usable(data, tsMode)) return data;
                // HTTP 200 但内容不是视频：只有破缓存有可能救回（带签名的破缓存必失败，保持原 URL）
                cacheBust = true;
                last = new java.io.IOException("分段内容不是有效视频（服务器返回假 404 页面）");
            } catch (Http.CanceledException ce) {
                throw ce;
            } catch (java.io.IOException e) {
                last = e;
                if (cancel != null) cancel.retries++; // 网络错误计入自适应降档信号（原内层逻辑上移）
                // v7.5：偶发 403 多为单连接被限流，换一个身份 UA + 加长退避后再试；
                // 不追加任何 query（带签名 URL 追加参数必失败），不改 referer/origin。
                String msg = e.getMessage() == null ? "" : e.getMessage();
                if (msg.contains("403") && attempt + 1 < maxAttempts) {
                    rotate403 = true;
                    long wait = Math.min(600L * (attempt + 1), 3000L);
                    try { Thread.sleep(wait); } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        throw new Http.CanceledException("已取消下载");
                    }
                }
            }
        }
        throw new java.io.IOException("分段重试 " + maxAttempts + " 次仍拿不到有效数据"
                + (rotateUa || rotate403 ? "（已换 UA / 长退避）" : "") + "："
                + (last == null ? "未知错误" : last.getMessage()));
    }

    /** v4.9：检测 URL query 是否含防盗链签名参数。带 sign/token 的 URL 追加任意参数都会
     *  触发签名校验失败（403）——旧版无脑追加 _vdl 导致重试必然失败，这里识别后跳过破缓存。 */
    static boolean hasSignatureQuery(String url) {
        if (url == null) return false;
        String lower = url.toLowerCase(java.util.Locale.ROOT);
        String[] keys = {"sign=", "signature=", "token=", "auth=", "key=", "expires=", "expire=", "secret=", "hash=", "auth_key="};
        for (String k : keys) if (lower.contains(k)) return true;
        return false;
    }

    /**
     * v6.9：variant=master 取不到时的同流降级地址（480p 子列表）。
     * 只做字符串替换，不猜测站点结构；不符合形态时返回 null。
     */
    private static String variantFallback(String url) {
        if (url == null) return null;
        String low = url.toLowerCase(java.util.Locale.US);
        if (!low.contains("variant=master")) return null;
        int i = low.indexOf("variant=master");
        return url.substring(0, i) + "variant=480p" + url.substring(i + "variant=master".length());
    }

    /** 从粘贴地址解析出真正的 m3u8（最多 3 跳，去重防死循环）。
     *  v6.0：每个页面按四身份 UA 轮换抓，某个身份偶发拿到屏蔽页时其它身份仍可能拿到真实页
     *  （电脑版 v1.0.17 PAGE_UAS 口径）；用户自定义 UA 永远排第一。 */
    private String resolveM3u8(String startUrl, String referer, RequestKit request, Listener listener,
                               Http.CancelToken cancel) throws Exception {
        java.util.Set<String> visited = new java.util.LinkedHashSet<>();
        java.util.List<String> queue = new java.util.ArrayList<>();
        queue.add(startUrl);
        java.util.List<String[]> lastPages = new java.util.ArrayList<>(); // (页面URL, 源码) 供失败诊断
        lastPageKind = PageScanKit.Kind.EMPTY;
        structuredDirectHit = false;
        structuredFallbacks = java.util.Collections.emptyList();

        for (int depth = 0; depth < 3 && !queue.isEmpty(); depth++) {
            if (cancel != null && cancel.cancelled) throw new Http.CanceledException("已取消下载");
            String current = queue.remove(0);
            if (visited.contains(current)) continue;
            visited.add(current);

            // v6.1：短视频 APP 分享的是短链（v.douyin.com 等），静态抓页只拿得到 302。
            // 先跟随跳转拿到真实视频页，再进入挖址流程。
            if (!UrlKit.isM3u8(current) && !UrlKit.isDirectVideo(current)
                    && PageScanKit.isShortLink(current)) {
                try {
                    String expanded = Http.resolveFinalUrl(current, referer, request, cancel);
                    if (expanded != null && !expanded.equals(current)) {
                        notifyStatus(listener, "已展开分享短链：" + expanded);
                        current = expanded;
                        visited.add(current);
                    }
                } catch (Http.CanceledException ce) {
                    throw ce;
                } catch (Exception ignored) { }
            }
            // v6.1：抖音单视频页要跑脚本才有数据，换成有 SSR 注入的 iesdouyin 分享页
            String sharePage = PageScanKit.sharePageFor(current);
            if (sharePage != null && !visited.contains(sharePage)) {
                notifyStatus(listener, "检测到抖音视频页，改用分享页解析地址…");
                queue.add(0, sharePage);
                continue;
            }

            if (UrlKit.isM3u8(current) || UrlKit.isDirectVideo(current)) return current;

            notifyStatus(listener, depth == 0 ? "正在打开网页并查找视频地址…"
                    : "发现中转播放页，正在继续解析（第 " + depth + " 跳）…");
            java.util.List<String> playerUrls = new java.util.ArrayList<>();
            String[] uas = IdentityKit.identities(request);
            boolean hintedDeadPage = false;
            for (String ua : uas) {
                if (cancel != null && cancel.cancelled) throw new Http.CanceledException("已取消下载");
                String html;
                try {
                    html = Http.getText(current, referer, 8 * 1024 * 1024, request.withUa(ua), cancel);
                } catch (Http.CanceledException ce) {
                    throw ce;
                } catch (Exception e) {
                    continue; // 换身份再试一次（电脑版：某身份被拦/超时不放弃其它身份）
                }
                if (html != null && html.length() > 200) lastPages.add(new String[]{current, html});
                // v6.1：记录页面类型，抓不到地址时给出真正的原因与下一步
                lastPageKind = PageScanKit.merge(lastPageKind, PageScanKit.classify(html, current));
                // v4.4：不再因默认页就判失效抛异常（会误伤正常站点），仅提示一次，防卡死交给看门狗
                if (!hintedDeadPage && UrlKit.looksLikeDeadPage(html)) {
                    hintedDeadPage = true;
                    notifyStatus(listener, "页面疑似默认页/被拦截，自动换身份继续解析；若失败请更换网络或粘贴 m3u8 直链");
                }
                String hit = UrlKit.pickBest(UrlKit.extractCandidates(html, current));
                if (hit != null) return hit;
                // v6.1：SSR 结构化数据里的 CDN 直链（play_addr.url_list / _ROUTER_DATA /
                // RENDER_DATA / __NEXT_DATA__），这些地址常无 .mp4 后缀，旧正则挖不到。
                // 只在常规候选为空时补充，绝不干扰既有抓址路径。
                List<String> structured = PageScanKit.structuredVideoUrls(html, current);
                if (!structured.isEmpty()) {
                    String s = UrlKit.pickBest(structured);
                    if (s != null) {
                        structuredDirectHit = true;
                        java.util.List<String> rest = new java.util.ArrayList<>(structured);
                        rest.remove(s);
                        structuredFallbacks = rest;
                        notifyStatus(listener, "从页面结构化数据里找到视频直链"
                                + (rest.isEmpty() ? "" : "（另有 " + rest.size() + " 个备用地址）"));
                        return s;
                    }
                }
                List<String> inPlayer = UrlKit.extractM3u8InPlayer(html, current);
                if (!inPlayer.isEmpty()) return inPlayer.get(0);
                java.util.List<String> pus = UrlKit.extractPlayerUrls(html, current);
                // v6.1.2：抖音这类页面在「不下发数据」时会把页面自身 URL 和导航短链
                // （z.douyin.com/...）当成中转地址。旧逻辑一拿到就 break 出身份轮换，
                // 而站点是随机吐 SSR 数据的——换下一个身份很可能就拿到 play_addr。
                // 因此：过滤掉自身/导航地址；页面被判验证码/空壳/信息流/风控时不提前 break，
                // 让四身份全部尝试完（实测单次命中约 75%，四次独立尝试后接近必中）。
                java.util.List<String> relay = new java.util.ArrayList<>();
                for (String u : pus) {
                    if (samePage(u, current) || PageScanKit.isFeedUrl(u)
                            || u.toLowerCase(java.util.Locale.US).contains("z.douyin.com")) continue;
                    relay.add(u);
                }
                PageScanKit.Kind pageKind = PageScanKit.classify(html, current);
                boolean unstable = pageKind == PageScanKit.Kind.CAPTCHA
                        || pageKind == PageScanKit.Kind.SPA_SHELL
                        || pageKind == PageScanKit.Kind.SITE_BLOCK
                        || pageKind == PageScanKit.Kind.FEED;
                if (!relay.isEmpty() && !unstable) { playerUrls = relay; break; } // 正常中转播放页才跟进
            }
            for (String u : playerUrls) {
                if (!visited.contains(u)) queue.add(u);
            }
        }
        // v6.0 彻底失败：生成页面诊断摘要供导出反馈；v6.1 追加页面类型与可操作建议
        StringBuilder diag = new StringBuilder();
        for (int i = 0; i < Math.min(3, lastPages.size()); i++) {
            String[] p = lastPages.get(i);
            diag.append(UrlKit.diagnosePage(p[1], p[0])).append('\n');
        }
        if (diag.length() == 0) {
            diag.append("未能抓取到页面源码：").append(startUrl)
                    .append("（网络不通 / 域名解析失败 / 站点屏蔽）\n");
        }
        diag.append("\n页面类型：").append(lastPageKind.name())
                .append("\n处理建议：").append(PageScanKit.advice(lastPageKind, startUrl)).append('\n');
        lastDiagnosis = diag.toString();

        // v6.2：静态抓址（源码正则 + SSR 结构化数据）全部落空后，交给注入的浏览器内核执行 JS 再试。
        // 这一步专治「纯 JS 动态渲染空壳」——真正的视频地址要等脚本运行后才注入到 DOM / 发起请求。
        // WebView 由 Android 层实现，本类只拿结果；任何异常都吞掉，保持原失败流程不变。
        if (jsFetcher != null && cancel != null && !cancel.cancelled) {
            try {
                notifyStatus(listener, "静态源码里没有地址，改用浏览器内核执行页面脚本再试一次…");
                java.util.List<String> jsUrls = jsFetcher.fetch(startUrl, cancel);
                if (jsUrls == null || jsUrls.isEmpty()) {
                    // v6.6：验证页/需人工点播放的站点，隐藏浏览器过不了验证，别再空等。
                    notifyStatus(listener, "隐藏浏览器也没抓到（页面需人工验证或交互）。"
                            + "请用主界面「网页抓址」打开网页，手动过验证并点播放，再挑抓到的地址。");
                }
                if (jsUrls != null && !jsUrls.isEmpty()) {
                    String best = PageScanKit.pickBestMedia(jsUrls, startUrl);
                    if (best != null) {
                        jsFetched = true;
                        if (UrlKit.isM3u8(best)) structuredDirectHit = false;
                        else structuredDirectHit = true; // 无后缀/带后缀直链都走直链通道
                        notifyStatus(listener, "浏览器脚本执行后抓到了视频地址");
                        return best;
                    }
                }
            } catch (Throwable ignored) {
                // JS 兜底失败不影响原有失败原因展示
            }
        }
        return null;
    }

    /**
     * v7.0：读播放列表失败时，把「请求头快照 + 签名时效 + 403 结论」一起写进状态与异常。
     * 这些日志会进 download_xxx.log，导出后能一眼看出是没带来源头、还是地址过期。
     */
    private String getTextDiag(String url, String referer, RequestKit request,
                               Http.CancelToken cancel, Listener listener) throws java.io.IOException {
        try {
            return Http.getText(url, referer, 4 * 1024 * 1024, request, cancel);
        } catch (java.io.IOException e) {
            String hint = CatLinkKit.signatureHint(url);
            String diag = "请求失败诊断：" + request.describe()
                    + (hint != null ? " | " + hint : "");
            String msg = e.getMessage() == null ? "" : e.getMessage();
            if (msg.contains("403")) {
                String og = request.origin();
                boolean sameSite = og != null && !og.isEmpty()
                        && CatLinkKit.sameSite(og, CatLinkKit.originOf(url));
                if (sameSite) {
                    diag += " | ⚠ 来源站填成了播放列表自己的 CDN 域名（" + og + "），等于没带跨站来源，校验不会通过；"
                            + "应填猫抓 initiator / requestHeaders.origin 里发起播放的站点根地址";
                } else if (og == null || og.isEmpty()) {
                    diag += " | 结论：未带来源头；请点主界面【来源站】填入猫抓 initiator / requestHeaders.origin 的站点根地址";
                } else {
                    diag += " | 结论：来源校验未通过或签名已过期；确认【来源站】填的是发起播放的页面域名，或重新抓一份新地址";
                }
            }
            notifyStatus(listener, diag);
            throw new java.io.IOException(msg + "\n" + diag, e);
        }
    }

    /** v6.1.2：忽略 query 与尾斜杠后判断是不是同一个页面，避免把页面自身当「中转地址」追。 */
    private static boolean samePage(String a, String b) {
        if (a == null || b == null) return false;
        String x = a.toLowerCase(java.util.Locale.US), y = b.toLowerCase(java.util.Locale.US);
        int qi = x.indexOf('?'); if (qi > 0) x = x.substring(0, qi);
        int qj = y.indexOf('?'); if (qj > 0) y = y.substring(0, qj);
        while (x.endsWith("/")) x = x.substring(0, x.length() - 1);
        while (y.endsWith("/")) y = y.substring(0, y.length() - 1);
        return x.equals(y);
    }

    /**
     * v6.0：直链视频流式下载 + Range 断点续传（电脑版 download_to_file 口径）。
     * 临时文件 direct.video 落在分段缓存目录里，被中断后重跑按已落盘字节发 Range 续传；
     * 下载完整后原子改名成上层约定的合并输出文件，不复制大文件。
     */
    /**
     * v6.1.3：play_addr.url_list 常给多个主备 CDN 地址，首个 404/失效时依次换地址重试。
     * 每次重试前必须删掉 direct.video，否则 Range 断点续传会拿半截文件当起点甚至误判 416 完成。
     */
    private String downloadDirectWithFallback(String mediaUrl, String referer, RequestKit request,
                                              File outputFile, Listener listener, Http.CancelToken cancel)
            throws IOException {
        java.util.List<String> all = new java.util.ArrayList<>();
        all.add(mediaUrl);
        if (structuredFallbacks != null) {
            for (String f : structuredFallbacks) if (f != null && !f.equals(mediaUrl)) all.add(f);
        }
        IOException last = null;
        for (int i = 0; i < all.size(); i++) {
            try {
                if (i > 0) {
                    File stale = new File(outputFile.getParentFile(), "direct.video");
                    if (stale.exists()) stale.delete();
                    notifyStatus(listener, "播放地址不可用，改用备用地址（" + (i + 1) + "/" + all.size() + "）");
                }
                return downloadDirect(all.get(i), referer, request, outputFile, listener, cancel);
            } catch (Http.CanceledException ce) {
                throw ce;
            } catch (IOException e) {
                last = e;
            }
        }
        throw new IOException("所有播放地址都不可用（共 " + all.size() + " 个），最后一个失败原因："
                + (last == null ? "未知" : last.getMessage()));
    }

    private String downloadDirect(String mediaUrl, String referer, RequestKit request,
                                  File outputFile, Listener listener, Http.CancelToken cancel)
            throws IOException {
        notifyStatus(listener, "检测到视频直链，开始流式下载（支持断点续传）");
        File parent = outputFile.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        File tmp = new File(parent, "direct.video");
        final long[] lastReport = {0L};
        long size = Http.downloadDirectToFile(mediaUrl, referer, tmp, cancel, request,
                (written, total) -> {
                    if (written - lastReport[0] < 5L * 1024 * 1024) return;
                    lastReport[0] = written;
                    notifyStatus(listener, "直链下载中：" + (written / 1024 / 1024) + " MB"
                            + (total > 0 ? " / " + (total / 1024 / 1024) + " MB" : ""));
                });
        if (size <= 0) throw new IOException("直链下载为空（0 字节），可能链接已失效");
        if (outputFile.exists() && !outputFile.delete()) throw new IOException("无法清理旧合并文件");
        if (!tmp.renameTo(outputFile)) {
            try (java.io.InputStream in = new FileInputStream(tmp);
                 java.io.OutputStream out = new FileOutputStream(outputFile)) {
                byte[] buf = new byte[256 * 1024];
                int n;
                while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
            }
            tmp.delete();
        }
        if (listener != null) listener.onDone(outputFile.getAbsolutePath(), size);
        return outputFile.getAbsolutePath();
    }

    /** v6.0：把抓址失败诊断写到缓存根目录（日志导出同目录），失败静默不影响主流程。 */
    private static String writeDiagnosis(File outputFile, String diag, String pageUrl) {
        try {
            File dir = outputFile.getParentFile() == null ? null : outputFile.getParentFile().getParentFile();
            if (dir == null) return null;
            if (!dir.exists() && !dir.mkdirs()) return null;
            File f = new File(dir, "视频地址诊断.txt");
            try (java.io.Writer w = new java.io.OutputStreamWriter(
                    new FileOutputStream(f, false), java.nio.charset.StandardCharsets.UTF_8)) {
                w.write("时间：" + new java.util.Date() + "\n原始网址：" + pageUrl + "\n\n");
                w.write(diag == null || diag.isEmpty() ? "（未抓到页面源码）" : diag);
            }
            return f.getAbsolutePath();
        } catch (Throwable ignored) {
            return null;
        }
    }

    private static void notifyStatus(Listener l, String text) {
        if (l != null) l.onStatus(text);
    }
}
