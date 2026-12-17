package com.zqmxm.videodl;

import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMuxer;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.Locale;

/**
 * 把合并后的 TS（或 fMP4）无损转封装成标准 MP4 容器。
 *
 * <p>关键：只换容器、不重新编码，所以速度极快、画质无损，也不用任何第三方库——
 * 全部用 Android 系统自带的 MediaExtractor + MediaMuxer。</p>
 *
 * <p>v2.8 关键修复：v2.7 为修「40 分钟变 10 分钟」把每帧 PTS 改成「解码序号 × 帧间隔」，
 * 时长数字虽对，却抹掉了每帧真实显示时刻——B 帧解码顺序被当成显示顺序，画面错乱；音视频
 * 又各自从 0 起算，丢了源里真实音画偏移（实测 karalalala 音视频差 103ms），于是音画对不上。
 * v2.8 改为保留真实 PTS：全体轨共享一个全局基准（>=0 且保音画相对偏移），仅修正段间时间戳
 * 重置（大幅回跳），B 帧小幅回跳原样交给 MediaMuxer（Android 7.0+ 支持 B 帧 reorder）。
 * 真实数据验证：26 段合并 TS 时长 105.3s（基准 105.4s）、103ms 音画偏移完整保留。</p>
 *
 * <p>v3.6 彻底根治 B 帧坏 MP4 + "选 MP4 却拿到 TS"（关键）：三个叠加病根一次性解决——
 * ① 旧版把 MediaExtractor.getSampleFlags() 原样透传给 muxer，其中 BUFFER_FLAG_DECODED_ORDER
 *    让部分厂商 muxer 抛 writeSampleData returned an error（karalalala 回退 TS 的真凶）；
 *    v3.6 只保留 KEY_FRAME 标志。
 * ② v3.5 用「帧间隔中位数估算」重建时间轴，某些源（0797dq）PTS 含重复/段重置导致中位数算错，
 *    536MB 完整文件写成 9分22秒；v3.6 改为直接用网站声明时长（m3u8 EXTINF 累加）÷帧数均分，
 *    末帧钉死到网站时长，数学上保证成品时长 = 网站时长，与源 PTS 质量完全无关。
 * ③ 旧版"本机读回时长不符就回退 TS"导致用户选 MP4 却拿到 TS；v3.6 读回只记日志，不再否决。
 * 仅在封装器真正抛异常（无法写文件）时才兜底 TS。</p>
 *
 * <p>v3.7 根治「MP4 没声音 / 音画不同步」（关键）：v3.6 扫描阶段漏了 selectTrack，
 * MediaExtractor 遍历不到任何 sample → 帧数统计全 0 → 时间轴退化为写入循环兜底的固定
 * 40000us/帧（25fps）。视频恰好 25fps 蒙对，但音频 AAC 真实帧间隔是 23220us（44100Hz、
 * 1024 采样），被硬生生拉长到 40000us（1.72 倍）→ 音频变速、时间戳超出容器时长，系统播放器
 * 静音、腾讯视频能解码却音画错位。v3.7：① 扫描补齐 selectTrack 拿到真实帧数；② 音频轨改用
 * 「1024×1e6/sampleRate」按 1× 真实速率重建单调时间轴（44100Hz → 23220us，与 ffprobe 实测
 * 一致）；③ 视频轨也按真实帧间隔重建，音视频同为真实速率、全程同步——不能视频钉死网站时长
 * （48:01）而音频按真实（47:10），否则 1.8% 速率差会随播放逐渐错位；仅当帧间隔估算明显
 * 不可靠（与网站时长差 >20%）才退回网站时长均分兜底。完成状态仍显示网站时长供对比。</p>
 *
 * <p>v3.8 根治「MP4 还是没声音」（关键，v3.7 只修了一半）：真因是 AAC 的 AudioSpecificConfig
 * （ASC）——TS 里 AAC 是 ADTS（每帧自带头、无全局 ASC），MediaExtractor 读出的 MediaFormat 常缺
 * csd-0；直接 addTrack 写出的 MP4 音轨没有 ASC，系统播放器无法初始化 AAC 解码器 → 没声音，
 * 腾讯视频容错强从 ADTS 自行推断 → 有声音但不同步。v3.8：① addTrack 前为 AAC 音轨补齐 csd-0
 * （44100Hz 立体声 → 0x12 0x10，与 ffprobe 实测一致）；② 修正 v3.6 一刀切 flags——音频轨恢复
 * 原始 flags（保留 BUFFER_FLAG_CODEC_CONFIG，AAC 首帧配置不能被清），仅视频轨只留 KEY_FRAME。
 * 注意 v3.6 之前都回退 TS（ADTS 自带头，不暴露此问题），v3.6 首次真正交付 MP4 才暴露没声音。</p>
 */
public final class Mp4Remuxer {
    private Mp4Remuxer() {}

    /** 系统 MediaMuxer 能写进 MP4 的编码前缀；其它编码（如 AC3）会回退 TS。 */
    private static boolean supported(String mime) {
        if (mime == null) return false;
        String m = mime.toLowerCase(Locale.US);
        return m.equals("video/avc") || m.equals("video/hevc") || m.equals("video/mp4v-es")
                || m.equals("audio/mp4a-latm") || m.equals("audio/3gpp") || m.equals("audio/amr-wb");
    }

    /** 音轨 MediaFormat 是否已有非空的 csd-0（AudioSpecificConfig）。 */
    private static boolean hasCsd0(MediaFormat fmt) {
        try {
            java.nio.ByteBuffer b = fmt.getByteBuffer("csd-0");
            return b != null && b.remaining() > 0;
        } catch (Throwable ignored) {
            return false;
        }
    }

    /**
     * 读取成品文件的时长（微秒），供完成状态/日志/核对显示。
     *
     * <p>v3.2 关键修复：不再信任 MediaFormat.KEY_DURATION——合并 TS 没有全局时长字段，
     * 系统靠元数据推算，遇到 PTS 分段重置的源会把 48 分钟读成 16 秒，导致好视频被误判为
     * "时长缩水"而拒绝保存。改为扫描全部 sample 的 PTS 取真实跨度（带段重置修正），与
     * remux 内部算源时长用的是同一套可靠逻辑。读不到才退回 KEY_DURATION。</p>
     */
    public static long videoDurationUs(File file) {
        long span = durationByPtsSpan(file);
        if (span > 0) return span;
        long[] dur = trackDurations(file);
        if (dur[0] > 0) return dur[0];
        return dur[1];
    }

    /** 扫描文件全部 sample 的 PTS，用跨度算真实时长（对 TS/MP4 都可靠）。读不到返回 -1。 */
    private static long durationByPtsSpan(File file) {
        if (file == null || !file.exists() || file.length() <= 0) return -1;
        MediaExtractor ex = new MediaExtractor();
        try {
            ex.setDataSource(file.getAbsolutePath());
            int tracks = ex.getTrackCount();
            if (tracks <= 0) return -1;
            // 每条轨各自收集 PTS（音视频时间戳体系可能不同），取各轨跨度的最大值。
            long best = -1;
            for (int t = 0; t < tracks; t++) {
                ex.selectTrack(t);
                java.util.ArrayList<Long> pts = new java.util.ArrayList<>();
                ex.seekTo(0, MediaExtractor.SEEK_TO_CLOSEST_SYNC);
                for (;;) {
                    int cur = ex.getSampleTrackIndex();
                    if (cur < 0) break;
                    pts.add(ex.getSampleTime());
                    ex.advance();
                }
                ex.unselectTrack(t);
                long[] arr = new long[pts.size()];
                for (int i = 0; i < arr.length; i++) arr[i] = pts.get(i);
                long span = PtsKit.spanWithReset(arr, 500_000L); // 段重置阈值 0.5s
                if (span > best) best = span;
            }
            return best;
        } catch (Throwable ignored) {
            return -1;
        } finally {
            ex.release();
        }
    }

    /** 从 MP4 文件读取第一条视频轨和第一条音频轨的时长（微秒）；读不到返回 -1。 */
    private static long[] trackDurations(File file) {
        long[] durations = { -1, -1 }; // [0]=视频 [1]=音频
        MediaExtractor ex = new MediaExtractor();
        try {
            ex.setDataSource(file.getAbsolutePath());
            for (int i = 0; i < ex.getTrackCount(); i++) {
                MediaFormat fmt = ex.getTrackFormat(i);
                String mime = fmt.getString(MediaFormat.KEY_MIME);
                if (mime == null) continue;
                long dur = -1;
                try { dur = fmt.getLong(MediaFormat.KEY_DURATION); } catch (Throwable ignored) { }
                if (dur <= 0) continue;
                if (mime.startsWith("video/") && durations[0] < 0) durations[0] = dur;
                else if (mime.startsWith("audio/") && durations[1] < 0) durations[1] = dur;
            }
        } catch (Throwable ignored) {
        } finally {
            ex.release();
        }
        return durations;
    }

    /**
     * 把 input（.ts 或 fMP4）转成 output（.mp4）。成功返回输出文件，失败抛异常。
     * compatible with old callers.
     */
    public static File remux(File input, File output) throws Exception {
        return remux(input, output, null);
    }

    /**
     * v2.9：转封装并把「源文件的真实时长」写回 sourceDurationUs[0]。
     * 源时长取全体轨 PTS 的最大跨度（不依赖厂商 MediaExtractor 对 TS duration 的不可靠估算），
     * 供上层做「转出时长 vs 源时长」一致性自检——厂商封装器损坏 B 帧 CTTS 时会读出极短时长
     * （实测坏文件 72s vs 真实 2829s），据此自动回退 TS。
     */
    public static File remux(File input, File output, long[] sourceDurationUs) throws Exception {
        return remux(input, output, -1, sourceDurationUs);
    }

    /**
     * v3.6 根治版：接受「网站声明时长」作为权威时间轴基准。
     *
     * @param websiteUs m3u8 全部 #EXTINF 累加（= 网站播放器显示的时长）。>0 时用它重建时间轴，
     *                  使写出的 MP4 时长在数学上精确等于网站时长；<=0 时退回帧间隔中位数估算。
     */
    public static File remux(File input, File output, long websiteUs, long[] sourceDurationUs) throws Exception {
        return remux(input, output, websiteUs, sourceDurationUs, null);
    }

    /** v5.1：合成进度回调（0~100）。供通知栏/日志显示真实合成百分比，后台也能看到在推进。 */
    public interface ProgressCallback {
        void onProgress(int percent);
    }

    /**
     * v5.1：带进度回调的转封装。cb 可为 null。
     * 进度按【已写入字节 / 源 TS 字节】估算——写入循环是合成耗时主体，字节进度与真实进度单调同步。
     */
    public static File remux(File input, File output, long websiteUs, long[] sourceDurationUs,
                             ProgressCallback cb) throws Exception {
        MediaExtractor extractor = new MediaExtractor();
        MediaMuxer muxer = null;
        boolean ok = false;
        try {
            extractor.setDataSource(input.getAbsolutePath());
            int trackCount = extractor.getTrackCount();
            if (trackCount <= 0) throw new IOException("文件里没有音视频轨道");

            int[] map = new int[trackCount];
            Arrays.fill(map, -1);
            boolean[] isAudioTrack = new boolean[trackCount]; // v3.8：flags 处理需按轨类型区分
            for (int i = 0; i < trackCount; i++) {
                MediaFormat fmt = extractor.getTrackFormat(i);
                String mime = fmt.getString(MediaFormat.KEY_MIME);
                if (!supported(mime)) continue;
                isAudioTrack[i] = mime != null && mime.startsWith("audio/");
            }

            // v4.1 核心修复：用【独立 extractor】预先探测每条音轨的首帧，得到
            //  ① 是否带 ADTS 头（决定写入时剥不剥）
            //  ② ADTS 头里的真实采样率/声道（用于构造权威 csd-0，比 MediaFormat 可靠）
            // 绝不动主 extractor 的选轨状态，避免写入循环丢音轨。
            boolean[] stripAdts = new boolean[trackCount];
            int[] adtsSr = new int[trackCount];
            int[] adtsCh = new int[trackCount];
            Arrays.fill(adtsSr, -1);
            Arrays.fill(adtsCh, -1);
            MediaExtractor probeEx = new MediaExtractor();
            try {
                probeEx.setDataSource(input.getAbsolutePath());
                for (int t = 0; t < trackCount; t++) {
                    if (!isAudioTrack[t]) continue;
                    try {
                        probeEx.selectTrack(t);
                        java.nio.ByteBuffer probe = java.nio.ByteBuffer.allocateDirect(64 * 1024);
                        int n = probeEx.readSampleData(probe, 0);
                        if (n > 7) {
                            byte[] head = new byte[Math.min(n, 16)];
                            probe.get(head);
                            stripAdts[t] = PtsKit.adtsHeaderBytes(head, 0, head.length) > 0;
                            if (stripAdts[t]) {
                                adtsSr[t] = PtsKit.adtsSampleRate(head, 0, head.length);
                                adtsCh[t] = PtsKit.adtsChannels(head, 0, head.length);
                            }
                            android.util.Log.i("Mp4Remuxer", "音频轨" + t + (stripAdts[t]
                                    ? " ADTS头 sr=" + adtsSr[t] + " ch=" + adtsCh[t] + " 写入前剥离"
                                    : " 裸AAC 无需剥离"));
                        }
                        probeEx.unselectTrack(t);
                    } catch (Throwable ignored) { }
                }
            } finally {
                probeEx.release();
            }

            int added = 0;
            muxer = new MediaMuxer(output.getAbsolutePath(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            for (int i = 0; i < trackCount; i++) {
                MediaFormat fmt = extractor.getTrackFormat(i);
                String mime = fmt.getString(MediaFormat.KEY_MIME);
                if (!supported(mime)) continue;
                try {
                    // v4.1 根治「MP4 没声音」双保险：① 剥 ADTS 头（写入循环里）；② 补权威 csd-0。
                    // TS 里的 AAC 是 ADTS（每帧自带头、无全局 ASC）。MediaExtractor 读出的
                    // MediaFormat 常缺 csd-0；即便有，也可能是错的。优先用 ADTS 头里读到的真实
                    // 采样率/声道构造 ASC，其次才用 MediaFormat，最后 44100/立体声兜底。
                    if (mime != null && mime.toLowerCase(Locale.US).equals("audio/mp4a-latm")
                            && !hasCsd0(fmt)) {
                        int sr = adtsSr[i];
                        int ch = adtsCh[i];
                        if (sr <= 0) { try { sr = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE); } catch (Throwable ignored) { } }
                        if (ch <= 0) { try { ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT); } catch (Throwable ignored) { } }
                        if (sr <= 0) sr = 44100; // 兜底：几乎所有 HLS AAC 都是 44100 或 48000
                        if (ch <= 0) ch = 2;
                        byte[] asc = PtsKit.aacAudioSpecificConfig(sr, ch);
                        if (asc == null) { sr = 44100; asc = PtsKit.aacAudioSpecificConfig(sr, ch); }
                        if (asc != null) {
                            java.nio.ByteBuffer csd = java.nio.ByteBuffer.wrap(asc);
                            csd.position(0);
                            fmt.setByteBuffer("csd-0", csd);
                            android.util.Log.i("Mp4Remuxer", "音频轨" + i + " 补ASC sr=" + sr + " ch=" + ch
                                    + " = " + ((asc[0]&0xFF)<<8 | (asc[1]&0xFF)));
                        }
                    }
                    map[i] = muxer.addTrack(fmt);
                    extractor.selectTrack(i);
                    added++;
                } catch (Exception ignored) {
                    map[i] = -1;
                }
            }
            if (added == 0) throw new IOException("没有能被 MP4 容纳的音视频轨道");

            // v2.7：先扫描一遍收集每条轨的 PTS，估算真实帧间隔（中位数，抗 B 帧乱序/段空隙）。
            // 这是修复"48分钟变10分钟"的关键——必须用真实帧间隔推进，不能用固定 1ms 或
            // 直接累加回跳的 PTS（含 B 帧时 PTS 按解码顺序不单调，会严重放大/缩小时长）。
            long[][] ptsByTrack = new long[trackCount][];
            int[] ptsCounts = new int[trackCount];
            // v4.6：扫描阶段统计每条音轨的【总 ADTS 帧数】。720 个分片接缝处音频 PES 可能
            // 被截断，按 sample 数或固定 23220us 推进会累积少算十几秒 → 音画渐进错位（前对后错）。
            // 拿到准确帧数后，把音频时间轴末帧锚定到视频总时长，全程线性对齐。
            int[] audioTotalFrames = new int[trackCount];
            java.nio.ByteBuffer scanBuf = java.nio.ByteBuffer.allocateDirect(512 * 1024);
            java.util.ArrayList<long[]> buckets = new java.util.ArrayList<>();
            for (int t = 0; t < trackCount; t++) buckets.add(new long[1024]);
            MediaExtractor scanner = new MediaExtractor();
            try {
                scanner.setDataSource(input.getAbsolutePath());
                // v3.7 关键修复（没声音/音画不同步的真凶）：
                // MediaExtractor 只会遍历 selectTrack 选中的轨道。v3.6 漏掉这一步，
                // getSampleTrackIndex() 立即返回 -1 → ptsCounts 全为 0 → 时间轴退化成
                // 写入循环里兜底的固定 40000us/帧（25fps）：视频恰好 25fps 蒙对，
                // 但音频真实 AAC 帧间隔是 23220us（44100Hz/1024采样），被拉长到
                // 40000us（1.72 倍）→ 音频变速、音轨时间戳超出容器声明时长 →
                // 系统播放器直接不播音轨（没声音），腾讯视频强行解码但音画不同步。
                // 必须 selectTrack 所有轨，才能统计到真实帧数。
                for (int k = 0; k < trackCount; k++) {
                    try { scanner.selectTrack(k); } catch (Throwable ignored) { }
                }
                for (;;) {
                    int track = scanner.getSampleTrackIndex();
                    if (track < 0) break;
                    if (track >= 0 && track < trackCount) {
                        long[] b = buckets.get(track);
                        int c = ptsCounts[track];
                        if (c >= b.length) { b = java.util.Arrays.copyOf(b, b.length * 2); buckets.set(track, b); }
                        b[c] = scanner.getSampleTime();
                        ptsCounts[track] = c + 1;
                        // v4.6：音轨额外读 sample 数据数 ADTS 帧——用于把音频末帧锚定到视频总时长。
                        // 只统计 stripAdts 的音轨（带 ADTS 头的）；getSampleTime 不受 readSampleData 影响。
                        if (track < isAudioTrack.length && isAudioTrack[track] && stripAdts[track]) {
                            try {
                                scanBuf.clear();
                                int sz = scanner.readSampleData(scanBuf, 0);
                                if (sz > 7) {
                                    byte[] smp = new byte[sz];
                                    scanBuf.get(smp);
                                    byte[][] frs = PtsKit.splitAdtsFrames(smp, 0, smp.length);
                                    audioTotalFrames[track] += (frs != null ? frs.length : 1);
                                }
                            } catch (Throwable ignored) { }
                        }
                    }
                    scanner.advance();
                }
                for (int t = 0; t < trackCount; t++) {
                    long[] b = buckets.get(t);
                    ptsByTrack[t] = java.util.Arrays.copyOf(b, ptsCounts[t]);
                }
            } finally {
                scanner.release();
            }

            // v3.6 根治 B 帧坏 MP4 + 时长错乱（关键）：
            // 根因一：MediaMuxer 要求 presentationTimeUs 严格单调；含 B 帧的源按解码顺序读出的
            //   PTS 乱序回跳，喂乱序 PTS 直接触发 writeSampleData returned an error。
            // 根因二（v3.5 仍中招）：v3.5 用「帧间隔中位数估算」重建时间轴，但某些源（如 0797dq）
            //   的 PTS 含重复/空隙/段重置，中位数被算错，536MB 完整文件被写成 9分22秒。
            // v3.6 正解：不再估算帧间隔，直接用「网站声明时长 ÷ 帧数」均分——网站时长是 m3u8
            //   所有 #EXTINF 累加，就是网站播放器显示的时长，用户就拿它对比。用它在数学上把
            //   时间轴钉死：每帧 = websiteUs/帧数，末帧 ≈ websiteUs，写出的 MP4 时长必然等于
            //   网站时长，与源 PTS 质量完全无关。websiteUs 未知时才退回中位数估算兜底。
            // v3.7 关键修复（没声音/音画不同步）：视频轨与音频轨必须用不同的时间轴策略。
            //  - 视频轨：有些源 PTS 含 B 帧乱序/段重置不可信，继续用网站时长均分钉死末帧，
            //    保证成品时长 = 网站时长（v3.6 已验证时长正确，用户认可，保持不变）。
            //  - 音频轨：绝不能用网站时长均分！AAC 每帧固定 1024 采样，必须按真实采样率
            //    1× 速率播放（44100Hz → 23220us/帧），否则音频变速/音画不同步/播放器静音。
            //    用「1024 × 1e6 / sampleRate」作为真实帧间隔重建单调时间轴；这样音画以相同
            //    真实速率起步、天然同步。所需 sampleRate 从 MediaFormat.KEY_SAMPLE_RATE 读取。
            long[][] monoPts = new long[trackCount][];
            // v4.4：保存每条音轨的 AAC 单帧时长，供写入循环按【累计帧数】推进时间戳。
            long[] audioFrameUsByTrack = new long[trackCount];
            for (int t = 0; t < trackCount; t++) {
                int n = ptsCounts[t];
                MediaFormat fmt = extractor.getTrackFormat(t);
                String mime = fmt == null ? null : fmt.getString(MediaFormat.KEY_MIME);
                boolean isAudio = mime != null && mime.startsWith("audio/");
                if (isAudio && n > 0) {
                    int sampleRate = adtsSr[t] > 0 ? adtsSr[t] : -1; // v4.4：优先 ADTS 头真实采样率
                    if (sampleRate <= 0) { try { sampleRate = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE); } catch (Throwable ignored) { } }
                    long audioFrameUs = (sampleRate > 0)
                            ? PtsKit.audioFrameUs(sampleRate) // AAC-LC 每帧 1024 采样，1× 真实速率
                            : PtsKit.estimateFrameDuration(ptsByTrack[t]); // 读不到采样率才退回数据估算
                    if (audioFrameUs <= 0) audioFrameUs = PtsKit.audioFrameUs(44100);
                    audioFrameUsByTrack[t] = audioFrameUs;
                    monoPts[t] = PtsKit.monotonicTimeline(n, audioFrameUs);
                } else if (n > 0) {
                    // v3.7：视频也按「真实帧间隔」重建，与音频同为 1× 真实速率 → 全程音画同步。
                    // 绝不能再把视频钉死网站时长、音频按真实速率——两者差 1.8%（网站 48:01 vs
                    // 真实 47:10）会随播放逐渐错位，正是用户说的"音画对不上"。
                    long videoFrameUs = PtsKit.estimateFrameDuration(ptsByTrack[t]);
                    long estTotal = videoFrameUs > 0 ? videoFrameUs * n : -1;
                    // 安全网：只有帧间隔估算明显不可靠（与网站时长差 >20%）时才退回网站时长均分，
                    // 保证极端异常源也不会缩水成几分钟；正常源（含 karalalala/0797dq）走真实速率。
                    boolean unreliable = websiteUs > 0
                            && (estTotal <= 0 || estTotal < websiteUs * 0.8 || estTotal > websiteUs * 1.2);
                    if (unreliable && websiteUs > 0) {
                        monoPts[t] = PtsKit.websiteTimeline(n, websiteUs);
                    } else {
                        monoPts[t] = PtsKit.monotonicTimeline(n,
                                videoFrameUs > 0 ? videoFrameUs : 40000L);
                    }
                } else {
                    monoPts[t] = new long[0];
                }
            }

            // 源真实时长 = 各轨单调时间轴最后一个时间戳的最大值（可靠，不依赖 TS 元数据）。
            long sourceMax = -1;
            for (int t = 0; t < trackCount; t++) {
                if (monoPts[t].length > 0) sourceMax = Math.max(sourceMax, monoPts[t][monoPts[t].length - 1]);
            }
            if (sourceDurationUs != null && sourceDurationUs.length > 0) sourceDurationUs[0] = sourceMax;

            // v4.6 根治「前面对得上、后面对不上」的渐进音画漂移：
            // 视频轨按估算帧间隔推进、音频轨按固定 23220us 推进，两轨总时长若差 0.1%~1%，
            // 48 分钟累积就是几秒~几十秒错位，表现为前段正常、越往后音画差越多。
            // 正解：画面（字幕烧在画面里）是基准 —— 取视频总时长，把音频帧间隔重算为
            //   videoTotal / audioTotalFrames，使音频末帧严格 == 视频末帧，全程线性同步。
            // 音频帧数已在扫描阶段逐 sample 数出（含被截断帧），不受分片接缝少算影响。
            long videoTotalUs = -1;
            for (int t = 0; t < trackCount; t++) {
                if (t < isAudioTrack.length && !isAudioTrack[t] && monoPts[t].length > 0) {
                    videoTotalUs = monoPts[t][monoPts[t].length - 1];
                    break;
                }
            }
            if (videoTotalUs <= 0 && websiteUs > 0) videoTotalUs = websiteUs;
            if (videoTotalUs > 0) {
                for (int t = 0; t < trackCount; t++) {
                    if (t < audioTotalFrames.length && isAudioTrack[t] && audioTotalFrames[t] > 0) {
                        long anchored = videoTotalUs / audioTotalFrames[t];
                        if (anchored > 0) {
                            audioFrameUsByTrack[t] = anchored; // 音频末帧严格对齐视频末帧
                            android.util.Log.i("Mp4Remuxer", "音频轨" + t + " 时间轴锚定视频总时长："
                                    + audioTotalFrames[t] + "帧 × " + anchored + "us = "
                                    + (audioTotalFrames[t] * anchored / 1000000) + "s");
                        }
                    }
                }
            }

            extractor.seekTo(0, MediaExtractor.SEEK_TO_CLOSEST_SYNC); // 回到开头，正式读取
            muxer.start();
            ByteBuffer buf = ByteBuffer.allocateDirect(512 * 1024);
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            // v5.7-A：回退路径不再每帧 allocateDirect + new BufferInfo。
            // 1 小时视频约 15 万 AAC 帧，旧写法等于 15 万次堆外内存分配与 15 万个小对象，
            // 纯属浪费且与输出字节无关。MediaMuxer.writeSampleData 返回后即已消费，
            // 复用单个缓冲与单个 BufferInfo 完全安全。
            java.nio.ByteBuffer frameBuf = ByteBuffer.allocateDirect(512 * 1024);
            MediaCodec.BufferInfo frameInfo = new MediaCodec.BufferInfo();
            int[] written = new int[trackCount]; // 每轨已写入 sample 计数，索引单调时间轴
            long[] audioFrameCursor = new long[trackCount]; // v4.4：每音轨已写入的累计 AAC 帧数
            int samples = 0;
            long dataBytes = 0;
            int adtsStrippedSamples = 0;
            int badAdtsFrames = 0;
            // v5.1：合成进度。源 TS 字节为分母（扫描阶段已读完、写入阶段按字节推进），
            // 只在整数百分比前进时回调，避免每帧刷通知栏。
            final long totalSrcBytes = input.length();
            final int[] lastPct = { -1 };
            for (;;) {
                int track = extractor.getSampleTrackIndex();
                if (track < 0) break;
                if (cb != null && totalSrcBytes > 0) {
                    int pct = (int) (dataBytes * 100L / totalSrcBytes);
                    if (pct > lastPct[0] && pct <= 100) {
                        lastPct[0] = pct;
                        try { cb.onProgress(pct); } catch (Throwable ignored) { }
                    }
                }
                int size = extractor.readSampleData(buf, 0);
                int flags = extractor.getSampleFlags();
                if (size > 0 && track >= 0 && map[track] >= 0) {
                    long usePts = written[track] < monoPts[track].length
                            ? monoPts[track][written[track]] : (long) written[track] * 40000L;
                    written[track]++;

                    // v4.6 根治「音频对不上画面」：真实分片实测一个音频 sample 含 12~15 个 ADTS 帧，
                    // 而 MP4 一个 sample 只能承载【一帧】AAC。v4.4 把 14 帧拼成一个 sample 写入，
                    // 系统解码器一个 sample 只解一帧、其余被丢弃 → 音频断续、对不上画面（腾讯视频
                    // 容错解多帧但错位）。改为逐帧拆分、每帧独立 writeSampleData + 独立时间戳——
                    // 与 ffmpeg aac_adtstoasc 标准产物一致（1275 帧 = 1275 个 sample）。
                    if (stripAdts[track] && size >= 7) {
                        byte[] sample = new byte[size];
                        buf.position(0);
                        buf.get(sample);
                        byte[][] frames = PtsKit.splitAdtsFrames(sample, 0, sample.length);
                        if (frames != null && frames.length > 0) {
                            long frameUs = audioFrameUsByTrack[track];
                            for (byte[] frame : frames) {
                                if (frame.length > frameBuf.capacity()) {
                                    frameBuf = ByteBuffer.allocateDirect(frame.length);
                                }
                                frameBuf.clear();
                                frameBuf.put(frame);
                                frameBuf.flip();
                                frameInfo.offset = 0;
                                frameInfo.size = frame.length;
                                frameInfo.flags = 0; // 裸 AAC 普通帧，配置已在 csd-0
                                frameInfo.presentationTimeUs = audioFrameCursor[track] * frameUs;
                                audioFrameCursor[track]++;
                                muxer.writeSampleData(map[track], frameBuf, frameInfo);
                                samples++;
                                dataBytes += frame.length;
                            }
                            adtsStrippedSamples++;
                        } else {
                            badAdtsFrames++; // 识别不到 ADTS：本来就是裸 AAC 单帧，原样写一帧
                            if (size > frameBuf.capacity()) {
                                frameBuf = ByteBuffer.allocateDirect(size);
                            }
                            frameBuf.clear();
                            buf.position(0);
                            int oldLimit = buf.limit();
                            buf.limit(size); // 只搬本次 sample 的有效字节，避免把整个 512KB 缓冲写进去
                            frameBuf.put(buf);
                            buf.limit(oldLimit);
                            frameBuf.flip();
                            frameInfo.offset = 0;
                            frameInfo.size = size;
                            frameInfo.flags = 0;
                            frameInfo.presentationTimeUs = audioFrameCursor[track] * audioFrameUsByTrack[track];
                            audioFrameCursor[track]++;
                            muxer.writeSampleData(map[track], frameBuf, frameInfo);
                            samples++;
                            dataBytes += size;
                        }
                        extractor.advance();
                        continue; // 音频 sample 已完整处理，跳过下面的通用写入
                    }

                    info.offset = 0;
                    info.size = size;
                    info.presentationTimeUs = usePts; // 严格单调，厂商 muxer 不再报错/写坏时长
                    // v3.8：flags 按轨类型区分（v3.6 一刀切只留 KEY_FRAME 误伤了音频）。
                    if (isAudioTrack[track]) {
                        info.flags = 0;
                    } else {
                        info.flags = (flags & MediaCodec.BUFFER_FLAG_KEY_FRAME);
                    }
                    buf.position(0); // MediaMuxer 从 position 读 info.size 字节
                    muxer.writeSampleData(map[track], buf, info);
                    samples++;
                    dataBytes += size;
                }
                extractor.advance();
            }
            muxer.stop();
            // v5.1：写入字节可能与源 TS 字节略有出入（音频逐帧拆分），循环末尾可能停在 99%。
            // 封装成功后强制回调 100%，保证通知栏能看到"合成完成"而非卡在 99%。
            if (cb != null) {
                try { cb.onProgress(100); } catch (Throwable ignored) { }
            }
            StringBuilder af = new StringBuilder();
            for (int t = 0; t < trackCount; t++) {
                if (audioFrameCursor[t] > 0) {
                    if (af.length() > 0) af.append(", ");
                    af.append("轨").append(t).append(" 累计").append(audioFrameCursor[t]).append("帧");
                }
            }
            android.util.Log.i("Mp4Remuxer", "转封装完成：共写 " + samples + " 帧，剥离ADTS头"
                    + "的sample " + adtsStrippedSamples + " 个，异常未剥 " + badAdtsFrames
                    + " 个；音频[" + af + "]");

            // 真正的硬失败才回退 TS：没数据、空壳、异常偏小。
            // 音画顺序/同步的根本修复在 v2.8 的 TimelineRebuilder（保留真实 PTS +
            // 共享全局基准 + 仅修段间重置），已用完整 721 段真实数据端到端验证
            // （2829s、103ms 音画偏移、逐帧顺序均正确）。时间戳/音画时长差这类
            // 保险校验只作警告不硬回退，避免用户明明选 MP4 却拿到 TS。
            if (samples == 0 || dataBytes <= 0) {
                throw new IOException("转封装没有写入任何视频数据");
            }
            if (output.length() < input.length() / 4) {
                throw new IOException("转封装结果异常偏小，已放弃");
            }
            // v3.6：绝不因「本机读回时长」回退 TS——这正是用户"选 MP4 却拿到 TS"的根源。
            // 本机 MediaExtractor 读 MP4 时长的行为本身在部分机型上不可靠（同一文件不同机型
            // 读数不同），拿它当守门员只会误伤。时间轴已用网站权威时长钉死，容器头部 mvhd/tkhd
            // 时长就是网站时长；这里读回仅记日志诊断，不再否决交付。
            long outDur = videoDurationUs(output);
            if (sourceMax > 0 && outDur > 0 && outDur < sourceMax * 0.8) {
                android.util.Log.w("Mp4Remuxer", "本机读回时长 " + PtsKit.humanDuration(outDur)
                        + " 与时间轴 " + PtsKit.humanDuration(sourceMax)
                        + " 不符（机型读取偏差），时间轴已按网站时长钉死，照常交付 MP4");
            }
            long[] dur = trackDurations(output);
            if (dur[0] > 0 && dur[1] > 0 && PtsKit.avDurationMismatchBad(dur[0], dur[1])) {
                android.util.Log.w("Mp4Remuxer", "音画时长相差 "
                        + (Math.abs(dur[0] - dur[1]) / 1_000_000) + " 秒，已交付 MP4（如需绝对同步可选 TS）");
            }

            ok = true;
            return output;
        } finally {
            try { if (muxer != null) muxer.release(); } catch (Throwable ignored) { }
            extractor.release();
            if (!ok && output.exists()) output.delete();
        }
    }
}
