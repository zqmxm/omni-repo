package com.zqmxm.videodl;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.Arrays;

/**
 * v5.7：极轻量 MPEG-TS 解复用器（纯 Java，零 Android 依赖）。
 *
 * <p>只做「不做重编码」的转封装所需的最小工作：按 188 字节包解析 PAT/PMT/PES，
 * 把 H.264 Annex-B 的一个 access unit 转成长度前缀（AVCC）的一个 sample，
 * 把 AAC 的一个 PES 里十几个 ADTS 帧拆成裸 AAC 帧，逐帧回调给 {@link SampleSink}。</p>
 *
 * <p>设计要点：</p>
 * <ul>
 *   <li><b>单遍流式</b>：一次顺序读源文件，边解析边回调，sink 直接写盘，不缓存任何帧数据；
 *       不再像旧 MediaExtractor 方案那样把整个文件扫两遍。</li>
 *   <li><b>零逐帧分配</b>：PES 缓冲与 AVCC 转换缓冲全程复用，避免每帧数十万次
 *       {@code allocateDirect}/{@code new BufferInfo} 的开销。</li>
 *   <li><b>失步自愈</b>：HLS 分段直接拼接时包边界可能有填充/脏字节，靠 0x47 + 188 步进双重
 *       校验重新对齐；PAT/PMT 有 table_id 校验，脏数据不会污染轨道映射。</li>
 * </ul>
 *
 * <p>PTS 只作诊断传递（HLS 拼接段可能出现时间戳重置），权威时间轴由
 * {@link FastMp4Muxer} 用「音频物理帧数 × 1024/sampleRate」重建，从根上规避段重置、
 * B 帧 ctts、以及历史「48 分钟变 6 分钟」的问题。</p>
 */
public final class TsReader {

    private TsReader() {}

    /** 解析结果回调。数据仅在回调期间有效，sink 必须立即消费（不得持有引用）。 */
    public interface SampleSink {
        /** 一个 H.264 access unit，已是 AVCC 长度前缀格式。 */
        void onVideo(byte[] data, int off, int len, long ptsUs, boolean sync) throws Exception;
        /** 一个裸 AAC 帧（已剥离 ADTS 头）。 */
        void onAudio(byte[] data, int off, int len, long ptsUs) throws Exception;
        void onSps(byte[] data, int off, int len);
        void onPps(byte[] data, int off, int len);
        void onAudioConfig(int sampleRate, int channels, int audioObjectType);
    }

    public interface Progress {
        void onProgress(long bytesRead, long totalBytes);
    }

    private static final int TS_PACKET = 188;
    private static final int[] SAMPLE_RATES = {
            96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050,
            16000, 12000, 11025, 8000, 7350
    };

    /** 每轨道独立的 PES 累积状态。 */
    private static final class PesState {
        byte[] buf = new byte[1 << 18];
        int len = 0;
        long ptsUs = -1;
        boolean open = false;

        void append(byte[] src, int off, int n) {
            if (len + n > buf.length) {
                int cap = buf.length;
                while (cap < len + n) cap <<= 1;
                buf = Arrays.copyOf(buf, cap);
            }
            System.arraycopy(src, off, buf, len, n);
            len += n;
        }

        void reset() { len = 0; ptsUs = -1; open = false; }
    }

    public static void read(File file, SampleSink sink, Progress progress) throws Exception {
        long total = file.length();
        long bytesRead = 0;
        int pmtPid = -1;
        int videoPid = -1;
        int audioPid = -1;
        PesState video = new PesState();
        PesState audio = new PesState();
        // 共享的「音频配置已上报」标志：整份 TS 只上报一次 ASC 参数
        boolean[] configSent = new boolean[]{false};
        long lastProgress = 0;

        // AVCC 转换缓冲（复用，避免逐帧 new byte[]）
        byte[] conv = new byte[1 << 20];

        try (BufferedInputStream in = new BufferedInputStream(new FileInputStream(file), 1 << 20)) {
            byte[] buf = new byte[1 << 20];
            int len = 0;
            int pos = 0;
            boolean eof = false;
            while (!eof) {
                int n = in.read(buf, len, buf.length - len);
                if (n < 0) eof = true;
                else len += n;
                bytesRead += (n < 0 ? 0 : n);

                while (len - pos >= TS_PACKET) {
                    if ((buf[pos] & 0xff) != 0x47) {
                        // 失步：找下一个 0x47，且 188 字节后仍为 0x47（避免把数据里的 0x47 当包头）
                        int found = -1;
                        for (int k = pos + 1; k + TS_PACKET < len; k++) {
                            if ((buf[k] & 0xff) == 0x47 && (buf[k + TS_PACKET] & 0xff) == 0x47) {
                                found = k;
                                break;
                            }
                        }
                        if (found < 0) break; // 需要更多数据才能确认对齐
                        pos = found;
                    }
                    int end = pos + TS_PACKET;
                    int pid = ((buf[pos + 1] & 0x1f) << 8) | (buf[pos + 2] & 0xff);
                    boolean pusi = (buf[pos + 1] & 0x40) != 0;
                    int afc = (buf[pos + 3] >> 4) & 0x3;
                    if (afc == 1 || afc == 3) {
                        int p = pos + 4;
                        if (afc == 3) {
                            int afl = buf[p] & 0xff;
                            p += 1 + afl;
                        }
                        if (p < end) {
                            int payloadStart = p;
                            int payloadLen = end - payloadStart;
                            if (pid == 0 && pusi) {
                                int q = payloadStart + 1 + (buf[payloadStart] & 0xff);
                                if (q + 2 < end && (buf[q] & 0xff) == 0x00) {
                                    int secLen = ((buf[q + 1] & 0x0f) << 8) | (buf[q + 2] & 0xff);
                                    int secEnd = Math.min(end, q + 3 + secLen);
                                    int r = q + 8; // 跳过 table_id/len/transport_stream_id/version/sec_num/last_sec_num
                                    while (r + 4 <= secEnd - 4) {
                                        int prog = ((buf[r] & 0xff) << 8) | (buf[r + 1] & 0xff);
                                        int ppid = ((buf[r + 2] & 0x1f) << 8) | (buf[r + 3] & 0xff);
                                        if (prog != 0 && pmtPid < 0) pmtPid = ppid;
                                        r += 4;
                                    }
                                }
                            } else if (pmtPid > 0 && pid == pmtPid && pusi) {
                                int q = payloadStart + 1 + (buf[payloadStart] & 0xff);
                                if (q + 2 < end && (buf[q] & 0xff) == 0x02) {
                                    int secLen = ((buf[q + 1] & 0x0f) << 8) | (buf[q + 2] & 0xff);
                                    int secEnd = Math.min(end, q + 3 + secLen);
                                    int pil = ((buf[q + 10] & 0x0f) << 8) | (buf[q + 11] & 0xff);
                                    int r = q + 12 + pil;
                                    while (r + 5 <= secEnd - 4) {
                                        int stype = buf[r] & 0xff;
                                        int epid = ((buf[r + 1] & 0x1f) << 8) | (buf[r + 2] & 0xff);
                                        int eil = ((buf[r + 3] & 0x0f) << 8) | (buf[r + 4] & 0xff);
                                        if (stype == 0x1b || stype == 0x02 || stype == 0x10) {
                                            if (videoPid < 0) videoPid = epid;
                                        } else if (stype == 0x0f || stype == 0x03 || stype == 0x04) {
                                            if (audioPid < 0) audioPid = epid;
                                        }
                                        r += 5 + eil;
                                    }
                                }
                            } else if (pid == videoPid || pid == audioPid) {
                                PesState st = pid == videoPid ? video : audio;
                                if (pusi) {
                                    // 完成上一个 PES
                                    if (st.open && st.len > 0) {
                                        if (pid == videoPid) {
                                            flushVideo(st, sink, conv);
                                        } else {
                                            flushAudio(st, sink, SAMPLE_RATES, configSent);
                                        }
                                        st.reset();
                                    }
                                    st.open = true;
                                    st.ptsUs = -1;
                                    // 解析 PES 头，定位 ES 起始
                                    int p0 = payloadStart;
                                    if (payloadLen >= 9 && (buf[p0] & 0xff) == 0
                                            && (buf[p0 + 1] & 0xff) == 0 && (buf[p0 + 2] & 0xff) == 1) {
                                        int streamId = buf[p0 + 3] & 0xff;
                                        int dataStart = p0 + 6;
                                        if (streamId != 0xbc && streamId != 0xbe && streamId != 0xbf
                                                && streamId != 0xf0 && streamId != 0xf1 && streamId != 0xff
                                                && streamId != 0xf2 && streamId != 0xf8) {
                                            int flags = buf[p0 + 7] & 0xff;
                                            int hdrLen = buf[p0 + 8] & 0xff;
                                            int ptsDts = (flags >> 6) & 0x3;
                                            if (ptsDts == 2 || ptsDts == 3) {
                                                long pts = readPts(buf, p0 + 9);
                                                if (pts >= 0) st.ptsUs = pts * 100L / 9L; // 90kHz → us
                                            }
                                            dataStart = p0 + 9 + hdrLen;
                                        }
                                        if (dataStart > p0 && dataStart < end) {
                                            st.append(buf, dataStart, end - dataStart);
                                        }
                                    } else {
                                        st.append(buf, payloadStart, payloadLen);
                                    }
                                } else if (st.open) {
                                    st.append(buf, payloadStart, payloadLen);
                                }
                            }
                        }
                    }
                    pos = end;
                }
                if (pos > 0) {
                    System.arraycopy(buf, pos, buf, 0, len - pos);
                    len -= pos;
                    pos = 0;
                }
                if (progress != null && total > 0) {
                    long now = System.currentTimeMillis();
                    if (now - lastProgress >= 200 || eof) {
                        lastProgress = now;
                        progress.onProgress(Math.min(bytesRead, total), total);
                    }
                }
                if (eof && len >= TS_PACKET) {
                    // 不完整的收尾交给下面 flush；剩余不足一包的数据丢弃
                    len = 0;
                }
            }
        }

        if (video.open && video.len > 0) flushVideo(video, sink, conv);
        if (audio.open && audio.len > 0) flushAudio(audio, sink, SAMPLE_RATES, configSent);
        if (videoPid < 0 && audioPid < 0) {
            throw new IOException("TS 中未找到视频/音频轨道（PAT/PMT 缺失或流类型不支持）");
        }
    }

    /** 读 33-bit PTS/DTS（5 字节，marker 位布局）；非法返回 -1。 */
    private static long readPts(byte[] b, int p) {
        if (p + 4 >= b.length) return -1;
        int b0 = b[p] & 0xff;
        if ((b0 & 0xf0) >> 4 != 0x02 && (b0 & 0xf0) >> 4 != 0x03 && (b0 & 0xf0) >> 4 != 0x00) {
            // 0x2 = PTS only, 0x3 = PTS+DTS; 其余按宽松处理
        }
        long v = ((long) (b0 >> 1) & 0x07) << 30;
        v |= ((long) (b[p + 1] & 0xff)) << 22;
        v |= ((long) ((b[p + 2] & 0xff) >> 1)) << 15;
        v |= ((long) (b[p + 3] & 0xff)) << 7;
        v |= (long) ((b[p + 4] & 0xff) >> 1);
        return v;
    }

    /** Annex-B → AVCC（4 字节长度前缀），同时提取 SPS/PPS 并判关键帧。 */
    private static void flushVideo(PesState st, SampleSink sink, byte[] conv) throws Exception {
        byte[] d = st.buf;
        int len = st.len;
        int out = 0;
        boolean sync = false;
        int i = 0;
        // 找第一个 start code
        int first = findStartCode(d, 0, len);
        if (first < 0) return;
        i = first;
        while (i < len) {
            int scLen = startCodeLen(d, i, len);
            int nalStart = i + scLen;
            int next = findStartCode(d, nalStart, len);
            int nalEnd = next < 0 ? len : next;
            // 去掉 NAL 尾部可能存在的 trailing zero bytes
            while (nalEnd > nalStart && d[nalEnd - 1] == 0) nalEnd--;
            int n = nalEnd - nalStart;
            if (n <= 0) { i = next < 0 ? len : next; continue; }
            int type = d[nalStart] & 0x1f;
            if (type == 7) sink.onSps(d, nalStart, n);
            else if (type == 8) sink.onPps(d, nalStart, n);
            if (type == 5) sync = true;
            // 标准 MP4 中 SPS/PPS 放 avcC；AUD(9) 无意义，丢弃；其余（含 SEI）保留
            if (type != 7 && type != 8 && type != 9) {
                if (out + 4 + n > conv.length) {
                    // 极罕见：单帧超过 1MB，扩容复用缓冲（通过新数组替换由调用方持有）
                    throw new IOException("单帧超过 AVCC 转换缓冲上限：" + n);
                }
                conv[out] = (byte) (n >>> 24);
                conv[out + 1] = (byte) (n >>> 16);
                conv[out + 2] = (byte) (n >>> 8);
                conv[out + 3] = (byte) n;
                System.arraycopy(d, nalStart, conv, out + 4, n);
                out += 4 + n;
            }
            i = next < 0 ? len : next;
        }
        if (out > 0) sink.onVideo(conv, 0, out, st.ptsUs, sync);
    }

    private static int findStartCode(byte[] d, int from, int len) {
        for (int i = from; i + 2 < len; i++) {
            if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1) {
                return (i > from && i - 1 >= 0 && d[i - 1] == 0) ? i - 1 : i;
            }
        }
        return -1;
    }

    private static int startCodeLen(byte[] d, int at, int len) {
        if (at + 3 < len && d[at] == 0 && d[at + 1] == 0 && d[at + 2] == 0 && d[at + 3] == 1) return 4;
        return 3;
    }

    /** ADTS → 裸 AAC 帧；configSent 只用于避免重复回调（数组包装以在静态方法中传递）。 */
    private static void flushAudio(PesState st, SampleSink sink, int[] rates, boolean[] configSent) throws Exception {
        byte[] d = st.buf;
        int len = st.len;
        long ptsUs = st.ptsUs;
        int pos = 0;
        while (pos + 7 <= len) {
            int b0 = d[pos] & 0xff;
            int b1 = d[pos + 1] & 0xff;
            if (b0 != 0xff || (b1 & 0xf0) != 0xf0) { pos++; continue; }
            int protectionAbsent = b1 & 0x01;
            int profile = (d[pos + 2] >> 6) & 0x03;
            int sfIndex = (d[pos + 2] >> 2) & 0x0f;
            int channels = ((d[pos + 2] & 0x01) << 2) | ((d[pos + 3] >> 6) & 0x03);
            int frameLen = ((d[pos + 3] & 0x03) << 11) | ((d[pos + 4] & 0xff) << 3)
                    | ((d[pos + 5] & 0xff) >> 5);
            int hdr = protectionAbsent == 1 ? 7 : 9;
            if (frameLen < hdr || pos + frameLen > len) { pos++; continue; }
            int rate = sfIndex < rates.length ? rates[sfIndex] : 44100;
            if (!configSent[0]) {
                sink.onAudioConfig(rate, channels, profile + 1);
                configSent[0] = true;
            }
            int rawLen = frameLen - hdr;
            if (rawLen > 0) sink.onAudio(d, pos + hdr, rawLen, ptsUs);
            if (ptsUs >= 0) ptsUs += 1024L * 1_000_000L / Math.max(1, rate);
            pos += frameLen;
        }
    }
}
