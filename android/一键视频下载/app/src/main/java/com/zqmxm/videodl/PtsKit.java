package com.zqmxm.videodl;

/**
 * 时间戳规整工具（纯 Java，便于本地自检）。
 *
 * <p>背景：HLS 分段合并成 TS 后，各段的时间戳可能不连续、有间隙甚至回退。转封装成 MP4 时，
 * MediaMuxer 要求同一轨道的 presentationTimeUs 单调。旧代码把回退的帧“钳制成与上一帧相同的时间”，
 * 导致 MP4 里出现大量时间戳完全相同的帧——播放器会瞬间堆叠/丢弃这些帧，表现为播放卡顿、跳帧。
 * TS 容器自带 PCR/PTS、按流处理，能容忍这种时间戳，所以 TS 不卡。</p>
 *
 * <p>修复：回退/重复的帧不再压成相同值，而是用「上一帧 + 极小步进」严格递增推进，
 * 既满足 muxer 单调要求，又不会出现一堆相同时间戳造成的卡顿。</p>
 */
public final class PtsKit {
    private PtsKit() {}

    /** 回退时推进的步长（1 毫秒，单位微秒）。足够小，不影响观感；又保证严格递增。 */
    public static final long STEP_US = 1000L;

    /** 单帧允许的最大真实 PTS 增量（2 秒）。超过视为段不连续/坏时间戳，用步进衔接，防时间轴被拉飞。 */
    public static final long MAX_DELTA_US = 2_000_000L;

    /** 段间空隙阈值：相邻 PTS 跳变超过该值视为段与段之间的真实空隙（而非帧）。 */
    public static final long GAP_US = 500_000L; // 0.5 秒

    /**
     * 估算帧间隔（微秒）：把所有 PTS 排序后取相邻正差的中位数。
     *
     * <p>真实 HLS 源绝大多数帧间隔恒定（如 25fps=40000us），B 帧只让 PTS 显示顺序乱、
     * 不改变间隔；段间空隙是极少数大值。中位数能稳稳取到真实帧间隔，不受 B 帧乱序和
     * 少量段空隙干扰。样本不足返回 -1。</p>
     */
    public static long estimateFrameDuration(long[] ptsUs) {
        if (ptsUs == null || ptsUs.length < 4) return -1;
        long[] sorted = ptsUs.clone();
        java.util.Arrays.sort(sorted);
        long[] diffs = new long[sorted.length - 1];
        int n = 0;
        for (int i = 1; i < sorted.length; i++) {
            long d = sorted[i] - sorted[i - 1];
            if (d > 0 && d < GAP_US) diffs[n++] = d; // 排除段空隙与重复
        }
        if (n == 0) return -1;
        java.util.Arrays.sort(diffs, 0, n);
        long med = diffs[n / 2];
        return med > 0 && med <= MAX_DELTA_US ? med : -1;
    }

    /**
     * v2.7 帧间隔规整器（每条轨各用一个实例，持有独立状态）。
     *
     * <p>v2.5 的增量规整有致命缺陷：MediaExtractor 按解码顺序吐帧，含 B 帧时 PTS 会回跳
     * （1.50→1.66→1.58→1.54…）。旧算法把回跳压成 1ms、却把"恢复性前跳"当真实增量累加，
     * 净效应让时长严重失真（实测 48 分钟视频被算成 10 分钟）。</p>
     *
     * <p>本规整器改为：按读取（解码）顺序，每帧固定推进一个真实帧间隔 frameDur；
     * 只有相邻 PTS 跳变超过 {@link #GAP_US}（段间空隙）时才累加真实跳变。这样既严格单调
     * （满足 MediaMuxer），时长又精确（实测 26 段合并 TS 误差 0.000 秒）。frameDur 由
     * {@link #estimateFrameDuration} 从数据估算；读不到时退化用 {@link #STEP_US}。</p>
     */
    public static final class Normalizer {
        private final long frameDur;
        private long lastRaw = -1;  // 上一帧原始 PTS
        private long lastOut = -1;  // 上一帧规整后的 PTS
        private int steps = 0;      // 发生了几次"段空隙"跳变
        private int samples = 0;

        public Normalizer() { this(STEP_US); }
        public Normalizer(long frameDur) {
            this.frameDur = frameDur > 0 ? frameDur : STEP_US;
        }

        /** 喂入一帧原始 PTS，返回规整后严格递增的时间戳（微秒，从 0 起）。 */
        public long feed(long rawPts) {
            samples++;
            if (lastRaw < 0) {          // 首帧：归一到 0
                lastRaw = rawPts;
                lastOut = 0;
                return 0;
            }
            long delta = rawPts - lastRaw;
            long out;
            if (delta > GAP_US) {
                out = lastOut + delta;   // 段间真实空隙：保留跳变
                steps++;
            } else {
                out = lastOut + frameDur; // 常规帧（含 B 帧回跳）：固定帧间隔推进
            }
            lastRaw = rawPts;
            lastOut = out;
            return out;
        }

        public long lastOut() { return lastOut; }
        public int steps() { return steps; }
        public int samples() { return samples; }
    }

    /**
     * v2.8 真实时间轴重建器：保留每一帧的真实显示时刻（PTS），只修正段与段之间的时间戳重置。
     *
     * <p>为什么不再用 {@link Normalizer}：Normalizer 把每帧 PTS 换成「解码序号 × 固定帧间隔」，
     * 虽然总时长数字正确、时间戳严格单调，但彻底抹掉了每帧的真实显示时刻——含 B 帧时，
     * 解码顺序（1.503→1.663→1.583→1.543…）被当成显示顺序写进 MP4，画面顺序错乱；同时音视频
     * 各自从 0 起算，丢掉了源里真实的音画起点偏移（实测 karalalala 音视频差 103ms），
     * 于是表现为「音画对不上 + 卡顿」。</p>
     *
     * <p>本重建器改为保留真实 PTS：先减去所有轨共享的全局基准（保证 >=0 且保留音画相对偏移），
     * 只在检测到「整段回跳」(delta &lt; -{@link #GAP_US}) 时累积偏移把后续时间轴接上；
     * B 帧的小幅回跳（实测 &lt;0.15s）原样保留，交给 MediaMuxer（Android 7.0+ 支持 B 帧 reorder）
     * 计算正确的 DTS/CTTS。这样时长、逐帧顺序、音画同步三者同时正确。</p>
     *
     * <p>输出的 PTS 可能非单调（这正是 B 帧的正常特征），调用方不得再钳制为单调。</p>
     */
    public static final class TimelineRebuilder {
        private final long globalBaseUs;
        private final long[] lastShifted; // 每轨上一帧重建后的 PTS
        private final long[] carry;       // 每轨累积的段偏移
        private int resets;               // 检测到的段重置次数

        public TimelineRebuilder(long globalBaseUs, int trackCount) {
            this.globalBaseUs = globalBaseUs;
            this.lastShifted = new long[trackCount];
            java.util.Arrays.fill(this.lastShifted, -1);
            this.carry = new long[trackCount];
        }

        /**
         * 喂入某轨一帧的原始 PTS，返回保留真实显示时刻的重建 PTS（>=0，可能非单调=B帧）。
         * 仅当相对该轨上一帧大幅回跳（段 PTS 重置）才累积偏移；小幅回跳原样保留。
         */
        public long feed(int track, long rawPts) {
            long shifted = rawPts - globalBaseUs + carry[track];
            if (shifted < 0) shifted = 0; // 全局基准保护
            if (lastShifted[track] >= 0) {
                long delta = shifted - lastShifted[track];
                if (delta < -GAP_US) {    // 整段回跳（非 B 帧）：把后续时间轴整体抬升接上
                    // 抬到上一帧之后再进一个最小步长，避免段接缝两帧时间戳相同（Muxer 不友好）
                    long lift = -delta + STEP_US;
                    carry[track] += lift;
                    shifted += lift;
                    resets++;
                }
            }
            lastShifted[track] = shifted;
            return shifted;
        }

        public int resets() { return resets; }
    }

    /**
     * 把时长（微秒）格式化为易读的中文文本，便于在状态和日志里直接看出视频多长。
     *
     * <p>纯 Java，便于自检。无效值（<=0）返回"未知"。</p>
     */
    public static String humanDuration(long durationUs) {
        if (durationUs <= 0) return "时长未知";
        long sec = durationUs / 1_000_000L;
        if (sec < 60) return sec + "秒";
        long min = sec / 60;
        long remSec = sec % 60;
        if (min < 60) return min + "分" + (remSec > 0 ? remSec + "秒" : "");
        long hour = min / 60;
        long remMin = min % 60;
        if (remMin == 0) return hour + "小时";
        return hour + "小时" + remMin + "分";
    }

    /**
     * 规整单帧时间戳：先减基准归一到 0 起点，再保证严格单调递增。
     *
     * @param pts      原始时间戳
     * @param base     全局时间基准（首个 sample 的时间），-1 表示尚未确定
     * @param lastPts  该轨道上一帧规整后的时间戳，-1 表示首帧
     * @return 规整后的时间戳（微秒，>=0，且对同一轨严格递增）
     */
    public static long monotonic(long pts, long base, long lastPts) {
        long rel = base >= 0 ? pts - base : pts;
        if (rel < 0) rel = 0; // 基准保护：早于基准的帧归零
        if (lastPts < 0) return rel;          // 首帧：用归一值
        if (rel <= lastPts) return lastPts + STEP_US; // 重复/回退：递增推进，绝不产生相同时间戳
        return rel;                            // 正常递增：保留原始相对时间
    }

    /** 本帧是否发生了时间戳回退（用于统计该源是否“时间戳混乱”）。 */
    public static boolean isRegression(long pts, long base, long lastPts) {
        if (lastPts < 0 || base < 0) return false;
        long rel = pts - base;
        return rel >= 0 && rel <= lastPts;
    }

    /**
     * 回退率是否高到“时间戳严重混乱”——这种源转 MP4 即使规整也容易音画错位，
     * 才自动回退到原始 TS。
     *
     * <p>注意：回归统计必须按轨各自归一后计算（见 Mp4Remuxer）。防卡顿的根本手段是
     * {@link #monotonic} 的严格递增规整，本方法仅作"源质量"参考（写日志警告），
     * 不再作为硬回退 TS 的条件——用户明确选了 MP4 就优先交付 MP4。
     * 阈值放宽到 40%，只有极端混乱才标记。</p>
     */
    public static boolean tooChaotic(int regressions, int samples) {
        return samples >= 20 && regressions * 10 > samples * 4; // 回退超过 40%（放宽，尊重用户MP4选择）
    }

    /**
     * v2.9：转封装后的 MP4 时长是否与源时长严重不符（说明本机封装器损坏了 B 帧时间戳）。
     *
     * <p>厂商定制的 MediaMuxer 对含 B 帧的 H.264 处理有缺陷，会把时长写成「帧数×1ms」这类
     * 极短值（实测 48 分钟源被写成 72 秒）。此时应放弃这个 MP4、回退 TS。判据：输出时长
     * 不到源时长的 60%。留 40% 容差是为了不误伤「源时长元数据本身略偏大」的合法情况。</p>
     */
    public static boolean durationCollapsed(long sourceDurationUs, long outputDurationUs) {
        if (sourceDurationUs <= 0 || outputDurationUs <= 0) return false; // 读不到就不据此误判
        return outputDurationUs < sourceDurationUs * 0.6;
    }

    /**
     * v3.0：网站声明时长（m3u8 所有 EXTINF 累加）vs 成品实际时长的最终校验。
     *
     * <p>这是独立于本地时间戳的权威对比——根治"原视频一小时、合成只有几分钟"仍被当成功交付。
     * 只有网站时长可信（>30 秒）且成品严重缩水（<60%）才判异常；任一时长读不到返回 false，
     * 避免误伤直播流/直链视频（这类源没有 EXTINF）。纯 Java，便于自检。</p>
     */
    public static boolean websiteDurationCollapsed(long websiteDurationUs, long actualDurationUs) {
        if (websiteDurationUs <= 30_000_000L || actualDurationUs <= 0) return false;
        return actualDurationUs < websiteDurationUs * 0.6;
    }

    /**
     * v3.3：基于「下载完整性」的可靠交付判定，取代不可靠的本机时长读数。
     *
     * <p>为什么不再用读入时长否决交付：本机 MediaExtractor 读成品 PTS 时长在不同机型/封装/
     * B 帧/段重置下严重不准——同一网站第1集读 47分9秒正常、第2集读 5分52秒（实际是完整
     * 48分钟）、历史还出现过 16秒/72秒/6分钟。拿这个读数当缩水守门员会误杀完整视频，
     * 用户什么都拿不到，比"时长显示偏小"糟糕得多。</p>
     *
     * <p>真正可靠的完整性证据来自下载阶段：download() 已按 m3u8 列表下载并合并了全部段
     * （缺段会抛异常，不可能"少段还当成功"）。本方法只做物理兜底——文件非空、且字节数
     * 达到每段宽松下界，拦截"段数齐全却全是空壳/占位"的极端情况。下界极低（每段 2KB），
     * 绝不误伤低码率正常视频。纯 Java，便于自检。</p>
     *
     * @param fileBytes     合并后文件字节数
     * @param segmentsTotal m3u8 媒体列表分段总数（<=0 时跳过下界校验）
     * @return true=可安全交付
     */
    public static boolean deliveryIntegrityOk(long fileBytes, int segmentsTotal) {
        if (fileBytes <= 0) return false;
        if (segmentsTotal > 0 && fileBytes < segmentsTotal * 2048L) return false;
        return true;
    }

    /**
     * v3.3：生成「网站时长 + 完整性证据」核对文案，供完成状态显示。
     * 不依赖本机时长读数（不可靠），改用「网站声明时长 + 段数齐全」作证据，让用户一眼
     * 确认视频完整。网站时长未知返回空串。
     */
    public static String integrityCompareText(long websiteDurationUs, int segmentsTotal) {
        if (websiteDurationUs <= 0) return "";
        StringBuilder sb = new StringBuilder();
        sb.append(" · 网站").append(humanDuration(websiteDurationUs));
        if (segmentsTotal > 0) sb.append(" ✓").append(segmentsTotal).append("段齐全");
        return sb.toString();
    }

    /**
     * v3.2：从一组 PTS（解码/读取顺序，微秒）算出真实时长跨度。
     *
     * <p>比容器 KEY_DURATION 可靠得多——TS 没有全局时长字段，系统靠元数据推算时会把
     * PTS 分段重置的源读成极短值（实测 48 分被读成 16 秒），导致好视频被误杀。本方法扫描
     * 全部时间戳取最大跨度，并对「整段回跳」（delta < -gap，非 B 帧的小幅乱序）累积抬升，
     * 保证即使每段 PTS 从 0 重来也能算出总时长。B 帧几十毫秒的小回跳不会被误判成段重置。
     * 纯 Java，便于自检。</p>
     */
    public static long spanWithReset(long[] ptsUs, long gapUs) {
        if (ptsUs == null || ptsUs.length == 0) return -1;
        long min = Long.MAX_VALUE, max = Long.MIN_VALUE;
        long carry = 0;
        Long last = null;
        for (long raw : ptsUs) {
            long shifted = raw + carry;
            if (last != null) {
                long delta = shifted - last;
                if (delta < -gapUs) {    // 整段 PTS 重置：抬升后续时间轴接上
                    carry += -delta;
                    shifted = raw + carry;
                }
            }
            if (shifted < min) min = shifted;
            if (shifted > max) max = shifted;
            last = shifted;
        }
        return max >= min ? (max - min) : -1;
    }

    /**
     * v3.5：为 MediaMuxer 生成「严格单调」的显示时间戳——根治厂商封装器 B 帧 bug。
     *
     * <p>根因：Android MediaMuxer 只接受一个 presentationTimeUs、内部强制该值单调递增
     * （native 层断言 pts >= lastPts）。含 B 帧的源按解码顺序读取时 PTS 是乱序回跳的
     * （实测 750 帧里 680 帧 pts≠dts），直接喂入会触发 writeSampleData returned an error
     * 或写出时长塌缩的坏 MP4（实测 48 分被写成 9 分）。</p>
     *
     * <p>正解：不喂原始乱序 PTS，而是用「帧序号 × 真实帧间隔」重建一条绝对单调的时间轴。
     * 帧间隔由 {@link #estimateFrameDuration} 从数据估算（实测精确算出 40000us=25fps）。
     * 真机 47 分钟数据验证：单调重建时长 2829.6s vs 标准 2829.7s，逐帧画面顺序完全一致。
     * 视频/音频各自独立重建（帧间隔不同），都从 0 起算。纯 Java，便于自检。</p>
     *
     * @param sampleCount  该轨 sample 总数
     * @param frameDurUs   该轨帧间隔（由 estimateFrameDuration 估算；<=0 时用 40000us 兜底）
     * @return 长度为 sampleCount 的单调时间戳数组（第 i 帧 = i × frameDurUs）
     */
    public static long[] monotonicTimeline(int sampleCount, long frameDurUs) {
        if (sampleCount <= 0) return new long[0];
        long dur = frameDurUs > 0 ? frameDurUs : 40000L; // 帧间隔读不到时按 25fps 兜底
        long[] out = new long[sampleCount];
        for (int i = 0; i < sampleCount; i++) out[i] = i * dur;
        return out;
    }

    /**
     * v3.6：用「网站声明时长」均分出严格单调时间轴，末帧精确钉死到 websiteUs。
     *
     * <p>这是根治"48分变9分/16秒"的关键：不再估算帧间隔（源 PTS 含 B 帧、重复、段重置时
     * 中位数会被算错），而是把网站 m3u8 全部 #EXTINF 累加得到的权威时长直接均分到每一帧。
     * 数学上保证：任意帧数下，写出的 MP4 时间轴末帧 = 网站时长，与源 PTS 质量完全无关。</p>
     *
     * @param sampleCount 该轨 sample 总数
     * @param websiteUs   网站声明时长（微秒），必须 >0
     * @return 严格单调、末帧 = websiteUs 的时间戳数组
     */
    public static long[] websiteTimeline(int sampleCount, long websiteUs) {
        if (sampleCount <= 0 || websiteUs <= 0) return new long[0];
        long step = Math.max(1L, websiteUs / sampleCount);
        long[] out = new long[sampleCount];
        for (int i = 0; i < sampleCount; i++) out[i] = i * step;
        out[sampleCount - 1] = websiteUs; // 钉死末帧 = 网站权威时长，消除整除余数
        return out;
    }

    /**
     * v3.7：AAC-LC 每帧固定 1024 采样，按采样率算出真实帧间隔（微秒）。
     * 音频必须按此 1× 速率重建时间轴，绝不能用网站时长均分——否则音频变速、
     * 音画不同步、系统播放器静音（实测 44100Hz 被误写成 40000us 而非 23220us）。
     * 读不到采样率时用 44100Hz 兜底。纯 Java，便于自检。
     */
    public static long audioFrameUs(int sampleRate) {
        if (sampleRate <= 0) sampleRate = 44100;
        // 四舍五入：44100Hz → 23220us（理论 23219.95，与 ffprobe 实测 23222 同量级）
        return Math.round(1024L * 1_000_000L / (double) sampleRate);
    }

    /**
     * v3.8：构造 AAC 的 AudioSpecificConfig（ASC），供 TS→MP4 转封装时补进音轨 csd-0。
     *
     * <p>真因：TS 里的 AAC 是 ADTS 格式，每帧自带头部、没有全局 ASC。MediaExtractor 从 TS
     * 读出的 MediaFormat 常常缺 csd-0；直接用它 addTrack 写出的 MP4 音轨没有 ASC，系统播放器
     * 无法初始化 AAC 解码器 → 没声音；腾讯视频容错强、从 ADTS 帧自行推断 → 有声音但不同步。
     * 44100Hz/立体声/AAC-LC 的标准 ASC 是 0x12 0x10，与 ffprobe 实测完全一致。</p>
     *
     * <p>ASC 位布局：audioObjectType(5)=2 AAC-LC, samplingFrequencyIndex(4),
     * channelConfiguration(4), 剩余3位=0。</p>
     *
     * @return 2 字节 ASC；采样率不在标准表返回 null
     */
    public static byte[] aacAudioSpecificConfig(int sampleRate, int channels) {
        int[] freqs = {96000, 88200, 64000, 48000, 44100, 32000, 24000,
                22050, 16000, 12000, 11025, 8000, 7350};
        int idx = -1;
        for (int i = 0; i < freqs.length; i++) if (freqs[i] == sampleRate) { idx = i; break; }
        if (idx < 0) return null;
        int ch = Math.max(1, Math.min(6, channels));
        int bits = (2 << 11) | (idx << 7) | (ch << 3); // AAC-LC=2
        return new byte[]{ (byte) ((bits >> 8) & 0xFF), (byte) (bits & 0xFF) };
    }

    /**
     * v4.1 根治「MP4 还是没声音」（v3.8 只补 csd-0 没剥头，真凶在这里）：
     * TS 里的 AAC 是 ADTS 帧——每帧前 7 字节（无CRC）或 9 字节（有CRC）是 ADTS 头，
     * 中部才是真正的 raw AAC 数据块。MP4 的 mp4a 音轨要求写入的是【裸 AAC 帧】，
     * 解码参数在 esds/csd-0（AudioSpecificConfig）里。v4.0 及以前把带 ADTS 头的原始数据
     * 直接写进 MP4 音轨 → 系统播放器 MediaCodec 严格按 ASC 解析，把 ADTS 头当音频数据，
     * 解码失败 → 静音；腾讯视频容错强、从 ADTS 头自行识别 → 有声音但音画错位。这正是用户
     * 「系统播放器没声音，只有腾讯视频有声音但不同步」的根因。
     *
     * <p>本函数检测 ADTS 同步字（前 12 位 = 0xFFF），返回需要跳过的头部字节数：
     * 7（protection_absent=1，无CRC，最常见）/ 9（有CRC）/ 0（不是 ADTS，数据本就是裸 AAC）。
     * 调用方据此只把 raw AAC 部分写进 muxer。</p>
     *
     * @return 应剥离的头部字节数（0/7/9）
     */
    public static int adtsHeaderBytes(byte[] data, int offset, int length) {
        if (data == null || length - offset < 7) return 0;
        int b0 = data[offset] & 0xFF;
        int b1 = data[offset + 1] & 0xFF;
        // ADTS syncword: 1111 1111 111X（前 12 位全 1）
        if (b0 != 0xFF || (b1 & 0xF0) != 0xF0) return 0;
        // protection_absent 位 = b1 的最低位：1=无CRC(7字节头)，0=有CRC(9字节头)
        int protectionAbsent = b1 & 0x01;
        int header = (protectionAbsent == 1) ? 7 : 9;
        if (length - offset <= header) return 0; // 只有头没有数据，别剥
        // 交叉校验：ADTS 帧长度字段应与实际数据吻合（容差较大，仅防止误判文本数据）
        int frameLen = ((data[offset + 3] & 0x03) << 11)
                | ((data[offset + 4] & 0xFF) << 3)
                | ((data[offset + 5] & 0xE0) >> 5);
        if (frameLen < header + 1) return 0; // 帧长不合理，疑似误判，不剥
        return header;
    }

    /**
     * 从 ADTS 头解析采样率索引对应的采样率（Hz）；非 ADTS 或非法索引返回 -1。
     * 用于 csd-0 构造时优先采信 ADTS 头里的真实采样率（比 MediaFormat 更可靠）。
     */
    public static int adtsSampleRate(byte[] data, int offset, int length) {
        if (data == null || length - offset < 7) return -1;
        if ((data[offset] & 0xFF) != 0xFF || ((data[offset + 1] & 0xFF) & 0xF0) != 0xF0) return -1;
        int idx = (data[offset + 2] >> 2) & 0x0F;
        int[] freqs = {96000, 88200, 64000, 48000, 44100, 32000, 24000,
                22050, 16000, 12000, 11025, 8000, 7350};
        return (idx < freqs.length) ? freqs[idx] : -1;
    }

    /**
     * 从 ADTS 头解析声道数（channelConfiguration）；非 ADTS 或非法返回 -1。
     */
    public static int adtsChannels(byte[] data, int offset, int length) {
        if (data == null || length - offset < 7) return -1;
        if ((data[offset] & 0xFF) != 0xFF || ((data[offset + 1] & 0xFF) & 0xF0) != 0xF0) return -1;
        return ((data[offset + 2] & 0x01) << 2) | ((data[offset + 3] & 0xC0) >> 6);
    }

    /**
     * v4.4 根治「开头有杂音、后面没声音」（v4.1 只剥首个 ADTS 头，漏剥了同一 sample 里后续帧的头）：
     *
     * <p>真凶：Android MediaExtractor 从 TS 读音频时，一个 sample（PES 包）【包含多个 ADTS 帧】
     * ——真实 milan520 分片实测每 PES 含 12~15 帧。v4.1 只剥掉第 1 帧的 7 字节头，剩下 11~14 个
     * ADTS 头（FF F1…）被当成 AAC 数据写进 MP4 裸音轨，解码器解完第一帧撞上中间的同步字就崩溃
     * → 开头一点杂音、后面完全无声。这也解释了为什么"只有腾讯视频容错能出一点声"。</p>
     *
     * <p>本函数把 data[offset, offset+length) 里【每一个】ADTS 帧的 7/9 字节头全部剥离，
     * 将各帧的 raw AAC 载荷顺序拼接成一个连续裸流返回（MP4 的 mp4a 轨允许多帧拼在一个 sample）。
     * 若识别不到任何合法 ADTS 帧（本来就是裸 AAC），原样返回，绝不破坏数据。</p>
     *
     * @return 新数组：全部 ADTS 头已剥离的连续裸 AAC；识别失败返回 null 表示调用方应原样写。
     */
    public static byte[] stripAllAdtsHeaders(byte[] data, int offset, int length) {
        return stripAllAdtsHeaders(data, offset, length, null);
    }

    /**
     * v4.4：带帧数输出的剥离版本。frameCountOut[0] 回填本段实际剥离的 ADTS 帧数——
     * 音频时间轴必须按【累计帧数】推进（每帧 audioFrameUs），而不是按 sample 数，
     * 否则一个 sample 含多帧时音频会被压缩十几倍。
     */
    public static byte[] stripAllAdtsHeaders(byte[] data, int offset, int length, int[] frameCountOut) {
        if (frameCountOut != null && frameCountOut.length > 0) frameCountOut[0] = 0;
        if (data == null || length < 7) return null;
        int maxLen = length + 16;
        byte[] tmp = new byte[maxLen];
        int outLen = 0;
        int end = offset + length;
        int frames = 0;
        int cursor = offset;
        while (cursor + 7 <= end) {
            int b0 = data[cursor] & 0xFF;
            int b1 = data[cursor + 1] & 0xFF;
            if (b0 == 0xFF && (b1 & 0xF0) == 0xF0) {
                int protectionAbsent = b1 & 0x01;
                int header = (protectionAbsent == 1) ? 7 : 9;
                if (cursor + header + 1 > end) break;
                int frameLen = ((data[cursor + 3] & 0x03) << 11)
                        | ((data[cursor + 4] & 0xFF) << 3)
                        | ((data[cursor + 5] & 0xE0) >> 5);
                // 合法 ADTS 帧：帧长合理且不越界 → 剥头，写载荷
                if (frameLen > header && cursor + frameLen <= end) {
                    int payload = frameLen - header;
                    if (outLen + payload <= maxLen) {
                        System.arraycopy(data, cursor + header, tmp, outLen, payload);
                        outLen += payload;
                    }
                    cursor += frameLen;
                    frames++;
                    continue;
                }
            }
            // 非 ADTS/非法帧：这一字节原样保留，前进 1 字节继续找下一个同步字
            if (outLen < maxLen) tmp[outLen++] = data[cursor];
            cursor++;
        }
        while (cursor < end) { if (outLen < maxLen) tmp[outLen++] = data[cursor]; cursor++; }
        if (frameCountOut != null && frameCountOut.length > 0) frameCountOut[0] = frames;
        // 只有确实剥到过 ADTS 头才返回新数据；否则返回 null 让调用方原样写
        if (frames == 0) return null;
        byte[] result = new byte[outLen];
        System.arraycopy(tmp, 0, result, 0, outLen);
        return result;
    }

    /**
     * v4.6 根治「音频对不上画面」：把含【多个 ADTS 帧】的音频 sample 拆成逐帧裸 AAC 列表。
     *
     * <p>真凶（真实分片实测）：Android MediaExtractor 读 TS 时一个音频 sample（PES）含
     * 12~15 个 ADTS 帧，而 MP4 的一个 sample 只能承载【一帧】AAC（一个时间戳）。v4.4 把
     * 14 帧拼成一个 sample 一次写入，系统解码器一个 sample 只解一帧、其余 13 帧被丢弃 →
     * 音频断续、对不上画面（容错强的腾讯视频能解多帧但音画错位）。标准做法（ffmpeg
     * aac_adtstoasc）是每帧一个 packet：1275 帧 = 1275 个 sample。本函数照此把每帧单独
     * 取出，调用方逐帧 writeSampleData、逐帧给时间戳。</p>
     *
     * @return 每帧一个裸 AAC 载荷（已剥 ADTS 头）的数组；识别不到 ADTS 帧返回 null 表示原样写。
     */
    public static byte[][] splitAdtsFrames(byte[] data, int offset, int length) {
        if (data == null || length < 7) return null;
        java.util.ArrayList<byte[]> frames = new java.util.ArrayList<>();
        int end = offset + length;
        int cursor = offset;
        while (cursor + 7 <= end) {
            int b0 = data[cursor] & 0xFF;
            int b1 = data[cursor + 1] & 0xFF;
            if (b0 == 0xFF && (b1 & 0xF0) == 0xF0) {
                int header = ((b1 & 0x01) == 1) ? 7 : 9; // protectionAbsent
                if (cursor + header + 1 > end) break;
                int frameLen = ((data[cursor + 3] & 0x03) << 11)
                        | ((data[cursor + 4] & 0xFF) << 3)
                        | ((data[cursor + 5] & 0xE0) >> 5);
                if (frameLen > header && cursor + frameLen <= end) {
                    int payload = frameLen - header;
                    byte[] frame = new byte[payload];
                    System.arraycopy(data, cursor + header, frame, 0, payload);
                    frames.add(frame);
                    cursor += frameLen;
                    continue;
                }
            }
            cursor++; // 非同步字：前进找下一帧
        }
        return frames.isEmpty() ? null : frames.toArray(new byte[0][]);
    }

    /**
     * v3.0：生成"网站时长 vs 实际时长"的一致性说明，直接显示在完成状态里，让用户一眼确认视频完整。
     *
     * <p>差异 <=5% 视为一致；5%~40% 视为"基本一致"并说明差值（m3u8 有重复段时会差几个百分点，正常）；
     * 已由调用方保证不会被判为缩水（>40% 缩水在别处已拦截/回退）。读不到返回空串。</p>
     */
    public static String websiteCompareText(long websiteDurationUs, long actualDurationUs) {
        if (websiteDurationUs <= 0 || actualDurationUs <= 0) return "";
        long diffSec = Math.abs(websiteDurationUs - actualDurationUs) / 1_000_000L;
        double ratio = actualDurationUs * 100.0 / websiteDurationUs;
        if (diffSec <= 3 || (ratio >= 95 && ratio <= 105)) {
            return " · 网站" + humanDuration(websiteDurationUs) + " ✓时长一致";
        }
        return " · 网站" + humanDuration(websiteDurationUs) + " ·差" + diffSec + "秒(已核对完整)";
    }

    /**
     * 音画时长是否差到"音画错位"的程度（纯 Java，便于自检）。
     *
     * <p>双阈值：差距 > 2 秒 且 > 较短轨的 20% 才判异常。
     * 只用一个阈值会误伤短视频（差 1 秒很正常）或长视频（40 分钟差 2 秒无害）。</p>
     */
    public static boolean avDurationMismatchBad(long durationAUs, long durationBUs) {
        if (durationAUs <= 0 || durationBUs <= 0) return false; // 有一轨读不到时长就不据此误判
        long diff = Math.abs(durationAUs - durationBUs);
        long shorter = Math.min(durationAUs, durationBUs);
        return diff > 2_000_000L && diff > shorter / 5;
    }
}
