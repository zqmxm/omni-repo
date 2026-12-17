package com.zqmxm.videodl;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.Arrays;

/**
 * v5.7：纯 Java 流式 MP4 封装器（零 Android 依赖、零第三方库）。
 *
 * <p><b>为什么要有它</b>：旧路径用 {@code MediaExtractor + MediaMuxer}，一个 1 小时 / 775MB
 * 的 TS 有约 24.5 万个 sample（9 万视频帧 + 15.5 万 AAC 帧），需要 24.5 万次跨 JNI 的
 * {@code writeSampleData}，且每帧还 {@code allocateDirect} + {@code new BufferInfo}，
 * 再加一遍全文件预扫描。手机上实测要十几分钟。本类直接在 Java 层构造 MP4 box，
 * 把 TS 流单遍读、单遍写，只有几百次文件 write 系统调用，理论上只是磁盘 I/O 时间。</p>
 *
 * <p><b>不重编码</b>：H.264 Annex-B 转长度前缀（SPS/PPS 收进 avcC），
 * AAC ADTS 剥离头并把 ASC 放进 esds，音视频码流字节本身原样拷贝。</p>
 *
 * <p><b>时间轴</b>：以「音频帧数 × 1024 / sampleRate」这个物理真实时长为锚
 * （AAC 每帧 1024 samples，是唯一不依赖 PTS 的权威时长，守住历史
 * 「48 分钟变 6 分钟」的底线）。v7.6 起视频不再粗暴均分：用 TsReader 传出的
 * PTS 差分还原真实帧节奏（VFR / 分段边界 / 跳过缺口都能对齐），异常 delta
 * 以中位数兜底，再整体归一化到音频锚；PTS 全无效才退回均分。
 * 音视频首帧 PTS 差用标准 edts/elst 空编辑对齐，消除 AAC encoder delay
 * 造成的固定音画偏移。moov 在文件末尾写，此时已知全部 sample 数。</p>
 */
public final class FastMp4Muxer {

    private FastMp4Muxer() {}

    public interface ProgressCallback {
        void onProgress(int pct);
    }

    public static final class Result {
        public long durationUs;
        public int videoSamples;
        public int audioSamples;
        public int sampleRate;
        public int channels;
        public int width;
        public int height;
        public long mdatBytes;
    }

    /** 每轨的 sample 元数据（原始数组，避免 24 万个小对象）。 */
    private static final class Track {
        long timescale;
        boolean video;
        long[] sizes = new long[4096];
        long[] offsets = new long[4096];
        /** v7.6：每帧 PTS（微秒），-1 表示 TS 没给；只用于还原节奏与起始对齐。 */
        long[] pts = new long[4096];
        int count = 0;
        int[] sync = new int[1024];
        int syncCount = 0;

        void add(long offset, long size, boolean isSync, long ptsUs) {
            if (count == sizes.length) {
                int cap = sizes.length << 1;
                sizes = Arrays.copyOf(sizes, cap);
                offsets = Arrays.copyOf(offsets, cap);
                pts = Arrays.copyOf(pts, cap);
            }
            offsets[count] = offset;
            sizes[count] = size;
            pts[count] = ptsUs;
            count++;
            if (isSync) {
                if (syncCount == sync.length) sync = Arrays.copyOf(sync, sync.length << 1);
                sync[syncCount++] = count; // sample_number 从 1 开始
            }
        }
    }

    /**
     * 单遍转封装。
     *
     * @param websiteUs 网站 EXTINF 声明时长（微秒），仅作异常兜底与校验参考，<=0 表示未知
     */
    public static Result remux(File input, File output, long websiteUs, ProgressCallback cb) throws Exception {
        if (output.exists() && !output.delete()) throw new IOException("无法清理旧的 MP4 输出");
        Track video = new Track();
        video.video = true;
        video.timescale = 90000; // 与 TS 的 90kHz 同源，避免换算损失
        Track audio = new Track();
        audio.video = false;
        audio.timescale = 44100; // 拿到 ADTS 头后改为真实采样率

        byte[] sps = null, pps = null;
        int sampleRate = 0, channels = 0, aot = 2;
        int[] dims = new int[2];

        try (Out out = new Out(output)) {
            // ftyp
            Buf f = new Buf(32);
            f.str("isom");
            f.u32(0x200);
            f.str("isom"); f.str("iso2"); f.str("avc1"); f.str("mp41");
            out.write(box("ftyp", f.toArray()));

            // mdat 用 64 位扩展长度（size=1 + largesize），规避 >4GB 与回填
            long mdatStart = out.position();
            out.u32(1);
            out.str("mdat");
            out.u64(16); // 占位，写完回填

            final int[] lastPct = new int[]{-1};
            // 用数组包装以在匿名内部类里共享可变状态
            final byte[][] spsRef = new byte[1][];
            final byte[][] ppsRef = new byte[1][];
            final int[] cfg = new int[]{0, 0, 2};

            TsReader.SampleSink sink = new TsReader.SampleSink() {
                @Override
                public void onVideo(byte[] data, int off, int len, long ptsUs, boolean sync) throws Exception {
                    long at = out.position();
                    out.write(data, off, len);
                    video.add(at, len, sync, ptsUs);
                }
                @Override
                public void onAudio(byte[] data, int off, int len, long ptsUs) throws Exception {
                    long at = out.position();
                    out.write(data, off, len);
                    audio.add(at, len, false, ptsUs);
                }
                @Override public void onSps(byte[] data, int off, int len) {
                    byte[] copy = Arrays.copyOfRange(data, off, off + len);
                    if (spsRef[0] == null) spsRef[0] = copy;
                    parseSps(copy, dims);
                }
                @Override public void onPps(byte[] data, int off, int len) {
                    if (ppsRef[0] == null) ppsRef[0] = Arrays.copyOfRange(data, off, off + len);
                }
                @Override public void onAudioConfig(int rate, int ch, int objectType) {
                    cfg[0] = rate; cfg[1] = ch; cfg[2] = objectType;
                    audio.timescale = rate;
                }
            };
            TsReader.read(input, sink, (bytesRead, total) -> {
                if (cb != null && total > 0) {
                    int pct = (int) (bytesRead * 95L / total);
                    if (pct > lastPct[0] && pct <= 95) {
                        lastPct[0] = pct;
                        cb.onProgress(pct);
                    }
                }
            });

            out.flush();
            long mdatSize = out.position() - mdatStart;
            out.patchU64(mdatStart + 8, mdatSize);

            sps = spsRef[0];
            pps = ppsRef[0];
            sampleRate = cfg[0];
            channels = cfg[1];
            aot = cfg[2];

            if (video.count == 0) throw new IOException("未解析出视频帧（TS 非 H.264 或数据损坏）");
            if (audio.count == 0) throw new IOException("未解析出 AAC 音频帧（视频将无声，拒绝输出）");
            if (sps == null || pps == null) throw new IOException("缺少 SPS/PPS，无法构造 avcC");
            if (sampleRate <= 0 || channels <= 0) throw new IOException("缺少有效 ADTS 音频配置");

            // 时间轴：音频物理时长为锚
            long audioUs = audioDurationUs(audio.count, sampleRate);
            long totalUs = audioUs;
            if (totalUs <= 0 && websiteUs > 0) totalUs = websiteUs;
            long totalMs = totalUs / 1000L;
            long vTicks = totalUs * video.timescale / 1_000_000L;

            // v7.6：音视频首帧 PTS 差（微秒）。>0 表示视频比音频晚，需给音频轨加空编辑延迟；
            // <0 表示音频比视频晚，给视频轨加空编辑。只在两者都拿到有效 PTS 时启用，
            // 且限制在 2 秒内，避免 HLS 异常时间戳把成品整体挪走。
            long startSkewUs = 0;
            long vFirst = firstPts(video), aFirst = firstPts(audio);
            if (vFirst >= 0 && aFirst >= 0) {
                long d = vFirst - aFirst;
                if (Math.abs(d) <= 2_000_000L) startSkewUs = d;
            }

            byte[] moov = buildMoov(video, audio, totalMs, totalUs, vTicks, startSkewUs,
                    sps, pps, sampleRate, channels, aot, dims[0], dims[1]);
            out.write(moov);
            out.flush();

            Result r = new Result();
            r.durationUs = totalUs;
            r.videoSamples = video.count;
            r.audioSamples = audio.count;
            r.sampleRate = sampleRate;
            r.channels = channels;
            r.width = dims[0];
            r.height = dims[1];
            r.mdatBytes = mdatSize - 16;
            if (cb != null) cb.onProgress(100);
            return r;
        }
    }

    // ---------------------------------------------------------------- moov

    private static byte[] buildMoov(Track v, Track a, long totalMs, long totalUs, long vTicks,
                                   long startSkewUs, byte[] sps, byte[] pps, int rate,
                                   int channels, int aot, int width, int height) {
        byte[] mvhd = box("mvhd", mvhd(totalMs, 3));
        // v7.6：谁先出现就给谁加空编辑，把两轨首帧对齐（ISO 14496-12 edts/elst）。
        byte[] edtsV = startSkewUs < 0 ? edts(-startSkewUs, totalMs, v.timescale) : null;
        byte[] edtsA = startSkewUs > 0 ? edts(startSkewUs, totalMs, a.timescale) : null;
        byte[] trakV = box("trak", box("tkhd", tkhd(1, totalMs, width, height)),
                edtsV == null ? new byte[0] : edtsV,
                mdia(v, totalUs, vTicks, true, sps, pps, rate, channels, aot, width, height));
        byte[] trakA = box("trak", box("tkhd", tkhd(2, totalMs, 0, 0)),
                edtsA == null ? new byte[0] : edtsA,
                mdia(a, totalUs, totalUs * a.timescale / 1_000_000L, false,
                        sps, pps, rate, channels, aot, width, height));
        return box("moov", mvhd, trakV, trakA);
    }

    /** v7.6：空编辑（empty edit）。media_time=-1 表示前 delayUs 毫秒不播本轨，
     *  之后正常播，从而把音视频首帧对齐；segment_duration 用 movie timescale(1000)。 */
    private static byte[] edts(long delayUs, long totalMs, long mediaTimescale) {
        long delayMs = Math.min(totalMs, delayUs / 1000L);
        if (delayMs <= 0) return null;
        Buf e = new Buf(24);
        e.u32(0);                     // version/flags
        e.u32(2);                     // 2 条：空编辑 + 正常播放
        e.u32(delayMs);               // segment_duration（movie timescale = 1000）
        e.u32(0xFFFFFFFF);            // media_time = -1 → empty edit
        e.u16(1); e.u16(0);           // media_rate 1.0
        long restMs = Math.max(0, totalMs - delayMs);
        e.u32(restMs);
        e.u32(0);                     // media_time = 0：从媒体开头播
        e.u16(1); e.u16(0);
        return box("edts", box("elst", e.toArray()));
    }

    /** v7.6：第一帧有效 PTS（微秒），全无效返回 -1。 */
    private static long firstPts(Track t) {
        for (int i = 0; i < t.count; i++) if (t.pts[i] >= 0) return t.pts[i];
        return -1;
    }

    private static final int[] UNITY_MATRIX = {
            0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000
    };

    private static void matrix(Buf b) { for (int x : UNITY_MATRIX) b.u32(x); }

    private static byte[] mvhd(long durationMs, int nextTrackId) {
        Buf b = new Buf(108);
        b.u32(0);            // version/flags
        b.u32(0); b.u32(0);  // creation / modification
        b.u32(1000);         // timescale
        b.u32(durationMs);
        b.u32(0x00010000);   // rate 1.0
        b.u16(0x0100);       // volume 1.0
        b.u16(0);
        b.u32(0); b.u32(0);
        matrix(b);
        for (int i = 0; i < 6; i++) b.u32(0);
        b.u32(nextTrackId);
        return b.toArray();
    }

    private static byte[] tkhd(int trackId, long durationMs, int width, int height) {
        Buf b = new Buf(92);
        b.u32(0x00000007);   // version 0, flags = enabled|inMovie|inPreview
        b.u32(0); b.u32(0);
        b.u32(trackId);
        b.u32(0);
        b.u32(durationMs);
        b.u32(0); b.u32(0);
        b.u16(0); b.u16(0);
        b.u16(trackId == 2 ? 0x0100 : 0); // volume：音轨 1.0，视轨 0
        b.u16(0);
        matrix(b);
        b.u32((width > 0 ? width : 1920) << 16);
        b.u32((height > 0 ? height : 1080) << 16);
        return b.toArray();
    }

    private static byte[] mdia(Track t, long totalUs, long ticks, boolean video,
                               byte[] sps, byte[] pps, int rate, int channels, int aot,
                               int width, int height) {
        byte[] mdhd = box("mdhd", mdhd(t.timescale, ticks));
        byte[] hdlr = box("hdlr", hdlr(video));
        byte[] minf = box("minf",
                video ? box("vmhd", vmhd()) : box("smhd", smhd()),
                dinf(),
                stbl(t, video, totalUs, sps, pps, rate, channels, aot, width, height));
        return box("mdia", mdhd, hdlr, minf);
    }

    private static byte[] mdhd(long timescale, long durationTicks) {
        Buf b = new Buf(24);
        b.u32(0); b.u32(0); b.u32(0);
        b.u32(timescale);
        b.u32(durationTicks);
        b.u16(0x55c4); // 'und'
        b.u16(0);
        return b.toArray();
    }

    private static byte[] hdlr(boolean video) {
        Buf b = new Buf(40);
        b.u32(0); b.u32(0);
        b.str(video ? "vide" : "soun");
        b.u32(0); b.u32(0); b.u32(0);
        b.bytes((video ? "VideoHandler" : "SoundHandler").getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        b.u8(0);
        return b.toArray();
    }

    private static byte[] vmhd() {
        Buf b = new Buf(12);
        b.u32(1); b.u16(0); b.u16(0); b.u16(0); b.u16(0);
        return b.toArray();
    }

    private static byte[] smhd() {
        Buf b = new Buf(8);
        b.u32(0); b.u16(0); b.u16(0);
        return b.toArray();
    }

    private static byte[] dinf() {
        return box("dinf", boxBody("dref", 0, 1, box("url ", u32(1))));
    }

    private static byte[] boxBody(String type, int verflags, int entryCount, byte[] child) {
        Buf b = new Buf(12 + child.length);
        b.u32(verflags); b.u32(entryCount); b.bytes(child);
        return box(type, b.toArray());
    }

    private static byte[] u32(int v) {
        return new byte[]{(byte) (v >>> 24), (byte) (v >>> 16), (byte) (v >>> 8), (byte) v};
    }

    private static byte[] stbl(Track t, boolean video, long totalUs,
                               byte[] sps, byte[] pps, int rate, int channels, int aot,
                               int width, int height) {
        byte[] stsd = box("stsd", stsd(video, sps, pps, rate, channels, aot, width, height));
        byte[] stts = box("stts", stts(t, video, totalUs));
        byte[] stss = video && t.syncCount > 0 && t.syncCount < t.count ? box("stss", stss(t)) : null;
        byte[] stsc = box("stsc", stsc());
        byte[] stsz = box("stsz", stsz(t));
        byte[] co64 = box("co64", co64(t));
        if (stss == null) return box("stbl", stsd, stts, stsc, stsz, co64);
        return box("stbl", stsd, stts, stss, stsc, stsz, co64);
    }

    private static byte[] stsd(boolean video, byte[] sps, byte[] pps, int rate, int channels,
                               int aot, int width, int height) {
        Buf b = new Buf(16);
        b.u32(0); b.u32(1);
        byte[] entry = video
                ? box("avc1", concat(visualSampleEntry(width, height), box("avcC", avcC(sps, pps))))
                : box("mp4a", concat(audioSampleEntry(rate, channels), box("esds", esds(aot, rate, channels))));
        b.bytes(entry);
        return b.toArray();
    }

    private static byte[] visualSampleEntry(int width, int height) {
        Buf b = new Buf(78);
        for (int i = 0; i < 6; i++) b.u8(0);       // reserved
        b.u16(1);                                   // data_reference_index
        b.u16(0); b.u16(0);                        // pre_defined / reserved
        for (int i = 0; i < 3; i++) b.u32(0);      // pre_defined[3]
        b.u16(width > 0 ? width : 1920);
        b.u16(height > 0 ? height : 1080);
        b.u32(0x00480000); b.u32(0x00480000);       // 72 dpi
        b.u32(0);
        b.u16(1);                                   // frame_count
        for (int i = 0; i < 32; i++) b.u8(0);      // compressorname
        b.u16(0x0018);                              // depth
        b.u16(0xffff);                              // pre_defined
        return b.toArray();
    }

    private static byte[] audioSampleEntry(int rate, int channels) {
        Buf b = new Buf(28);
        for (int i = 0; i < 6; i++) b.u8(0);
        b.u16(1);
        b.u32(0); b.u32(0);
        b.u16(channels);
        b.u16(16);
        b.u16(0); b.u16(0);
        b.u32(rate << 16);
        return b.toArray();
    }

    private static byte[] avcC(byte[] sps, byte[] pps) {
        Buf b = new Buf(16 + sps.length + pps.length);
        b.u8(1);
        b.u8(sps.length > 1 ? sps[1] & 0xff : 0x64); // AVCProfileIndication
        b.u8(sps.length > 2 ? sps[2] & 0xff : 0);    // profile_compatibility
        b.u8(sps.length > 3 ? sps[3] & 0xff : 0x1f); // AVCLevelIndication
        b.u8(0xff);                                    // 0xfc | lengthSizeMinusOne=3
        b.u8(0xe1);                                    // 1 SPS
        b.u16(sps.length); b.bytes(sps);
        b.u8(1);                                       // 1 PPS
        b.u16(pps.length); b.bytes(pps);
        return b.toArray();
    }

    /** AudioSpecificConfig：5 位 objectType + 4 位采样率索引 + 4 位声道。 */
    private static byte[] asc(int aot, int rate, int channels) {
        int idx = 4; // 44100
        int[] rates = {96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050,
                16000, 12000, 11025, 8000, 7350};
        for (int i = 0; i < rates.length; i++) if (rates[i] == rate) { idx = i; break; }
        int v = ((aot & 0x1f) << 11) | ((idx & 0x0f) << 7) | ((channels & 0x0f) << 3);
        return new byte[]{(byte) (v >>> 8), (byte) v};
    }

    private static byte[] esds(int aot, int rate, int channels) {
        Buf b = new Buf(64);
        b.u32(0); // version/flags
        byte[] spec = asc(aot, rate, channels);
        Buf dsi = new Buf(8);
        dsi.u8(0x05); descriptorLen(dsi, 2); dsi.bytes(spec);
        Buf sl = new Buf(4);
        sl.u8(0x06); descriptorLen(sl, 1); sl.u8(0x02);

        Buf dec = new Buf(32);
        dec.u8(0x40); dec.u8(0x15); dec.u24(0); dec.u32(0); dec.u32(0);
        dec.bytes(dsi.toArray());
        Buf decTag = new Buf(40);
        decTag.u8(0x04); descriptorLen(decTag, dec.size()); decTag.bytes(dec.toArray());

        Buf es = new Buf(64);
        es.u16(0); es.u8(0);
        es.bytes(decTag.toArray()); es.bytes(sl.toArray());
        Buf esTag = new Buf(80);
        esTag.u8(0x03); descriptorLen(esTag, es.size()); esTag.bytes(es.toArray());
        b.bytes(esTag.toArray());
        return b.toArray();
    }

    /** ISO 14496-1 描述符长度：7bit/字节，最高位为续标志。 */
    private static void descriptorLen(Buf b, int len) {
        if (len < 0x80) { b.u8(len); return; }
        b.u8(0x80 | ((len >>> 21) & 0x7f));
        b.u8(0x80 | ((len >>> 14) & 0x7f));
        b.u8(0x80 | ((len >>> 7) & 0x7f));
        b.u8(len & 0x7f);
    }

    /** AAC 帧数 → 物理真实时长（微秒）。这是整条时间轴的锚，不依赖 TS 里可重置的 PTS。 */
    public static long audioDurationUs(int frames, int sampleRate) {
        if (frames <= 0 || sampleRate <= 0) return 0;
        return frames * 1024L * 1_000_000L / sampleRate;
    }

    /**
     * 把 {@code ticks} 个时间刻度均匀分给 {@code count} 帧，返回每帧 delta（Bresenham 分散）。
     *
     * <p>余数若堆在前 rem 帧，会造成前段帧率与后段不同、末尾累积音画漂移；
     * 均匀分散后任意时刻的累计偏差都不超过 1 tick。</p>
     */
    public static long[] evenTimeline(long ticks, int count) {
        if (count <= 0) return new long[0];
        long base = ticks / count;
        if (base < 1) base = 1;
        long rem = ticks - base * count;
        long[] d = new long[count];
        long acc = 0;
        for (int i = 0; i < count; i++) {
            acc += rem;
            d[i] = base;
            if (acc >= count) { d[i] = base + 1; acc -= count; }
        }
        return d;
    }

    private static byte[] stts(Track t, boolean video, long totalUs) {
        long ticks = video
                ? totalUs * t.timescale / 1_000_000L
                : (long) t.count * 1024L; // AAC 每帧物理恒定 1024 samples
        // v7.6：视频用 PTS 差分还原真实节奏（VFR / 分段边界 / 跳过缺口）；
        // 音频保持物理恒定 1024 samples（比任何 PTS 都可靠，不动）。
        long[] deltas = video ? ptsTimeline(t, ticks) : evenTimeline(ticks, t.count);
        Buf entries = new Buf(16);
        int entryCount = 0;
        long runDelta = -1, runLen = 0;
        for (long delta : deltas) {
            if (delta == runDelta) {
                runLen++;
            } else {
                if (runLen > 0) { entries.u32(runLen); entries.u32(runDelta); entryCount++; }
                runDelta = delta;
                runLen = 1;
            }
        }
        if (runLen > 0) { entries.u32(runLen); entries.u32(runDelta); entryCount++; }

        Buf b = new Buf(8 + entries.size());
        b.u32(0);
        b.u32(entryCount);
        b.bytes(entries.toArray());
        return b.toArray();
    }

    /**
     * v7.6：由 PTS 差分生成视频帧 delta（单位 = track timescale，90000）。
     *
     * <p>流程：相邻有效 PTS 求差 → 换算 ticks → 用中位数替换异常值
     * （PTS 段重置/回绕/跳过缺口造成的突降或暴涨，<=0 或 >3× 中位数）→
     * 整体缩放到 {@code totalTicks}，保证总时长仍等于音频物理锚。</p>
     *
     * <p>有效差分不足一半时退回 {@link #evenTimeline(long, int)}，
     * 保证老 TS（无 PTS）完全沿用已验证的均分行为，不会变坏。</p>
     */
    static long[] ptsTimeline(Track t, long totalTicks) {
        int n = t.count;
        if (n <= 1 || totalTicks <= 0) return evenTimeline(totalTicks, n);

        // 收集有效差分（微秒 → 90kHz ticks）
        long[] raw = new long[n];
        int valid = 0;
        long prev = -1;
        for (int i = 0; i < n; i++) {
            long p = t.pts[i];
            if (p >= 0 && prev >= 0) {
                long dUs = p - prev;
                if (dUs > 0 && dUs < 10_000_000L) { // 单帧间隔 0~10s，超出视为异常
                    raw[valid++] = dUs * t.timescale / 1_000_000L;
                }
            }
            if (p >= 0) prev = p;
        }
        if (valid < n / 2) return evenTimeline(totalTicks, n);

        long[] sorted = Arrays.copyOf(raw, valid);
        Arrays.sort(sorted);
        long median = sorted[valid / 2];
        if (median < 1) median = 1;
        long maxDelta = median * 3;

        // 按帧位置重建：异常/缺失差分用中位数顶上，避免放大断点
        long[] deltas = new long[n];
        long sum = 0;
        for (int i = 0; i < n; i++) {
            long d = 0;
            if (i + 1 < n) {
                long a = t.pts[i], b = t.pts[i + 1];
                if (a >= 0 && b >= 0) {
                    long dUs = b - a;
                    if (dUs > 0 && dUs < 10_000_000L) d = dUs * t.timescale / 1_000_000L;
                }
            } else {
                d = median; // 末帧没有后继差分
            }
            if (d <= 0 || d > maxDelta) d = median;
            deltas[i] = d;
            sum += d;
        }
        if (sum <= 0) return evenTimeline(totalTicks, n);

        // 归一化到音频锚：不改变总时长，只重分配帧内节奏
        double k = (double) totalTicks / (double) sum;
        long acc = 0;
        for (int i = 0; i < n; i++) {
            long d = (long) (deltas[i] * k);
            if (d < 1) d = 1;
            deltas[i] = d;
            acc += d;
        }
        long diff = totalTicks - acc;
        if (diff != 0) {
            // 把舍入误差摊到最后一帧（一帧最多几 ticks，不会造成可见漂移）
            long last = deltas[n - 1] + diff;
            deltas[n - 1] = last < 1 ? 1 : last;
        }
        return deltas;
    }

    private static byte[] stss(Track t) {
        Buf b = new Buf(8 + t.syncCount * 4);
        b.u32(0); b.u32(t.syncCount);
        for (int i = 0; i < t.syncCount; i++) b.u32(t.sync[i]);
        return b.toArray();
    }

    /** 一个 chunk 装一个 sample，交错写入完全合法，避免复杂 chunk 映射。 */
    private static byte[] stsc() {
        Buf b = new Buf(20);
        b.u32(0); b.u32(1);
        b.u32(1); b.u32(1); b.u32(1);
        return b.toArray();
    }

    private static byte[] stsz(Track t) {
        Buf b = new Buf(12 + t.count * 4);
        b.u32(0); b.u32(0); b.u32(t.count);
        for (int i = 0; i < t.count; i++) b.u32(t.sizes[i]);
        return b.toArray();
    }

    private static byte[] co64(Track t) {
        Buf b = new Buf(8 + t.count * 8);
        b.u32(0); b.u32(t.count);
        for (int i = 0; i < t.count; i++) b.u64(t.offsets[i]);
        return b.toArray();
    }

    // ---------------------------------------------------------------- helpers

    private static byte[] box(String type, byte[]... parts) {
        int n = 0;
        for (byte[] p : parts) n += p.length;
        Buf b = new Buf(8 + n);
        b.u32(8 + n);
        b.str(type);
        for (byte[] p : parts) b.bytes(p);
        return b.toArray();
    }

    private static byte[] concat(byte[]... parts) {
        int n = 0;
        for (byte[] p : parts) n += p.length;
        byte[] r = new byte[n];
        int at = 0;
        for (byte[] p : parts) { System.arraycopy(p, 0, r, at, p.length); at += p.length; }
        return r;
    }

    /** 简化 SPS 解析，仅取宽高用于 avc1/tkhd；失败返回 0，播放器仍可从 SPS 自行读取。 */
    private static void parseSps(byte[] sps, int[] out) {
        try {
            byte[] rbsp = new byte[sps.length];
            int n = 0;
            for (int i = 0; i < sps.length; i++) {
                if (i >= 2 && sps[i] == 3 && sps[i - 1] == 0 && sps[i - 2] == 0) continue;
                rbsp[n++] = sps[i];
            }
            // 跳过 NAL 头（1 字节）：avcC 里存的是完整 NAL，但 SPS RBSP 从 profile_idc 开始
            BitReader br = new BitReader(Arrays.copyOfRange(rbsp, 1, n), n - 1);
            int profile = br.u(8);
            br.u(8); // constraint flags
            br.u(8); // level
            br.ue(); // sps id
            if (profile == 100 || profile == 110 || profile == 122 || profile == 244
                    || profile == 44 || profile == 83 || profile == 86 || profile == 118
                    || profile == 128 || profile == 138 || profile == 139
                    || profile == 134 || profile == 135) {
                int chroma = br.ue();
                if (chroma == 3) br.u(1);
                br.ue(); br.ue(); br.u(1);
                if (br.u(1) != 0) { // seq_scaling_matrix_present
                    int cnt = chroma != 3 ? 8 : 12;
                    for (int i = 0; i < cnt; i++) if (br.u(1) != 0) skipScaling(br, i < 6 ? 16 : 64);
                }
            }
            br.ue(); // log2_max_frame_num_minus4
            int pocType = br.ue();
            if (pocType == 0) br.ue();
            else if (pocType == 1) { br.u(1); br.se(); br.se(); int c = br.ue(); for (int i = 0; i < c; i++) br.se(); }
            br.ue(); // max_num_ref_frames
            br.u(1); // gaps
            int wMbs = br.ue() + 1;
            int hMapUnits = br.ue() + 1;
            int frameMbsOnly = br.u(1);
            if (frameMbsOnly == 0) br.u(1);
            br.u(1); // direct8x8
            int cropL = 0, cropR = 0, cropT = 0, cropB = 0;
            if (br.u(1) != 0) { cropL = br.ue(); cropR = br.ue(); cropT = br.ue(); cropB = br.ue(); }
            int w = wMbs * 16 - (cropL + cropR) * 2;
            int h = hMapUnits * 16 * (2 - frameMbsOnly) - (cropT + cropB) * 2 * (2 - frameMbsOnly);
            if (w > 0 && h > 0 && w < 8192 && h < 8192) { out[0] = w; out[1] = h; }
        } catch (Throwable ignored) { }
    }

    private static void skipScaling(BitReader br, int size) {
        int last = 8, next = 8;
        for (int i = 0; i < size; i++) {
            if (next != 0) { int d = br.se(); next = (last + d + 256) % 256; }
            last = next == 0 ? last : next;
        }
    }

    private static final class BitReader {
        private final byte[] d;
        private final int bits;
        private int p;
        BitReader(byte[] d, int len) { this.d = d; this.bits = len * 8; }
        int u(int n) {
            int v = 0;
            for (int i = 0; i < n; i++) {
                if (p >= bits) throw new IllegalStateException("SPS 位流越界");
                int bit = (d[p >>> 3] >>> (7 - (p & 7))) & 1;
                v = (v << 1) | bit;
                p++;
            }
            return v;
        }
        int ue() {
            int z = 0;
            while (u(1) == 0) { z++; if (z > 32) throw new IllegalStateException("非法 ue(v)"); }
            return (int) ((1L << z) - 1 + (z == 0 ? 0 : u(z)));
        }
        int se() {
            int k = ue();
            return (k + 1) / 2 * (k % 2 == 1 ? 1 : -1);
        }
    }

    /** 大端字节缓冲（用于构造 box，非零逐帧分配）。 */
    private static final class Buf {
        private byte[] a;
        private int n;
        Buf(int cap) { a = new byte[Math.max(16, cap)]; }
        private void ensure(int k) {
            if (n + k > a.length) {
                int cap = a.length;
                while (cap < n + k) cap <<= 1;
                a = Arrays.copyOf(a, cap);
            }
        }
        void u8(int v) { ensure(1); a[n++] = (byte) v; }
        void u16(int v) { u8(v >>> 8); u8(v); }
        void u24(int v) { u8(v >>> 16); u8(v >>> 8); u8(v); }
        void u32(long v) { u8((int) (v >>> 24)); u8((int) (v >>> 16)); u8((int) (v >>> 8)); u8((int) v); }
        void u64(long v) { u32(v >>> 32); u32(v); }
        void str(String s) { bytes(s.getBytes(java.nio.charset.StandardCharsets.US_ASCII)); }
        void bytes(byte[] b) { bytes(b, 0, b.length); }
        void bytes(byte[] b, int off, int len) { ensure(len); System.arraycopy(b, off, a, n, len); n += len; }
        int size() { return n; }
        byte[] toArray() { return Arrays.copyOf(a, n); }
    }

    /** 带 1MB 缓冲的随机写，支持回填空位；整份文件只有几百次 write 系统调用。 */
    private static final class Out implements AutoCloseable {
        private final RandomAccessFile raf;
        private final byte[] buf = new byte[1 << 20];
        private int n = 0;
        private long pos = 0;

        Out(File f) throws IOException {
            raf = new RandomAccessFile(f, "rw");
            raf.setLength(0);
        }
        long position() { return pos; }
        void u32(long v) throws IOException { write(new byte[]{(byte) (v >>> 24), (byte) (v >>> 16), (byte) (v >>> 8), (byte) v}); }
        void u64(long v) throws IOException {
            write(new byte[]{(byte) (v >>> 56), (byte) (v >>> 48), (byte) (v >>> 40), (byte) (v >>> 32),
                    (byte) (v >>> 24), (byte) (v >>> 16), (byte) (v >>> 8), (byte) v});
        }
        void str(String s) throws IOException { write(s.getBytes(java.nio.charset.StandardCharsets.US_ASCII)); }
        void write(byte[] b) throws IOException { write(b, 0, b.length); }
        void write(byte[] b, int off, int len) throws IOException {
            pos += len;
            while (len > 0) {
                if (n == buf.length) {
                    raf.write(buf, 0, n);
                    n = 0;
                }
                int k = Math.min(len, buf.length - n);
                System.arraycopy(b, off, buf, n, k);
                n += k; off += k; len -= k;
            }
        }
        void flush() throws IOException {
            if (n > 0) { raf.write(buf, 0, n); n = 0; }
        }
        void patchU64(long at, long v) throws IOException {
            flush();
            long back = raf.getFilePointer();
            raf.seek(at);
            raf.writeLong(v);
            raf.seek(back);
        }
        @Override public void close() throws IOException { flush(); raf.close(); }
    }
}
