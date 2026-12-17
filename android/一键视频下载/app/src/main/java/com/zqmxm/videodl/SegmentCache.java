package com.zqmxm.videodl;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.util.Locale;

/**
 * 分段磁盘缓存：实现「边下边落盘 + 断点续传」（纯 Java，便于本地自检）。
 *
 * <p>设计要点：
 * <ul>
 *   <li>每个视频一个目录，目录名由 {@link #fingerprint(String, String)} 决定
 *       （去掉 query 的地址 + 输出格式），同一个视频重下时命中同一目录；</li>
 *   <li>每段下载后立即原子落盘（先写 .tmp 再 rename 成 seg_i.bin），避免半截坏段；</li>
 *   <li>meta 文件记录段数，段数变化（换了清晰度/视频）时缓存自动失效重建；</li>
 *   <li>重下时 {@link #has(int)} 判断已完成段，直接跳过，实现断点续传。</li>
 * </ul>
 * 落盘后内存不再堆积乱序分段，低内存手机也能下超长视频。</p>
 */
public final class SegmentCache {
    private static final String META = "meta.bin";
    /** v4.9：内存快路径的累计字节上限。段数少但每段很大（高码率）时不再全内存缓存，防 OOM。 */
    public static final long MEMORY_BUDGET_BYTES = 128L * 1024 * 1024;
    private final File dir;

    /**
     * @param root 缓存根目录（一般传 context.getCacheDir()）
     * @param fingerprint 视频指纹
     */
    public SegmentCache(File root, String fingerprint) {
        String safe = fingerprint == null ? "default" : fingerprint.replaceAll("[^a-zA-Z0-9_]", "");
        this.dir = new File(root, "vdl_" + (safe.isEmpty() ? "default" : safe));
    }

    /** 由「粘贴的地址 + 输出格式」算出稳定指纹：去掉签名 query，避免 token 变化导致缓存失效。 */
    public static String fingerprint(String inputUrl, String format) {
        String base = inputUrl == null ? "" : inputUrl;
        int q = base.indexOf('?');
        if (q > 0) base = base.substring(0, q);
        String raw = base + "|" + (format == null ? "mp4" : format);
        try {
            byte[] md5 = MessageDigest.getInstance("MD5").digest(raw.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (byte b : md5) sb.append(String.format(Locale.US, "%02x", b));
            return sb.toString();
        } catch (Exception e) {
            return Integer.toHexString(raw.hashCode());
        }
    }

    public File dir() { return dir; }

    /**
     * 是否走「内存快路径」而不落盘（纯 Java，便于自检）。
     *
     * <p>v2.0 提速：分段落盘虽省内存、能续传，但每段要「写临时文件→rename→读回→删除」4 次磁盘 IO，
     * 上千段时累计开销可观。短片（段数少）内存完全放得下，直接在内存里按序合并更快；
     * 长片仍走磁盘以控制内存占用并保留断点续传。阈值按经验取 120 段（约 20~40 分钟）。</p>
     *
     * @param totalSegments 当前视频总段数
     * @param hasCached     是否已有可续传的缓存段（有则必须走磁盘，不能用内存路径丢掉进度）
     */
    public static boolean preferMemory(int totalSegments, boolean hasCached) {
        return preferMemory(totalSegments, hasCached, -1);
    }

    /**
     * v4.9 重载：额外用估算总字节约束内存快路径。旧版只看段数≤120，高码率短片
     * （每段几 MB×120 段）峰值可达数百 MB，低内存机型 OOM。现在累计估算超预算即走磁盘。
     *
     * @param estimatedTotalBytes 估算总字节；<=0 表示无法估算，退回纯段数判定（兼容旧行为）
     */
    public static boolean preferMemory(int totalSegments, boolean hasCached, long estimatedTotalBytes) {
        if (hasCached) return false;            // 有续传进度：必须用磁盘，保留已完成段
        if (totalSegments <= 0 || totalSegments > 120) return false;
        if (estimatedTotalBytes > MEMORY_BUDGET_BYTES) return false; // 高码率：改走磁盘省内存
        return true;
    }

    /**
     * 缓存是否可续传：目录存在、meta 段数与当前一致。
     * 段数不一致说明换了视频/清晰度，必须从头下，避免错段拼接。
     */
    public boolean valid(int totalSegments) { return valid(totalSegments, null); }

    /**
     * v4.9：缓存有效性校验增加播放列表内容指纹。旧版只比对段数——同一 URL（去签名后）换清晰度
     * 或换源但段数碰巧相同，会把新旧段拼成坏视频。现在 meta 多存一份 contentHash，段数一致但
     * 内容变了也判定失效重下。contentHash 为 null 时保持旧行为（只比段数，兼容老调用/自检）。
     */
    public boolean valid(int totalSegments, String contentHash) {
        File meta = new File(dir, META);
        if (!meta.exists() || !dir.isDirectory()) return false;
        try (DataInputStream in = new DataInputStream(new BufferedInputStream(new FileInputStream(meta)))) {
            if (in.readInt() != totalSegments) return false;
            if (contentHash == null) return true; // 老调用：只比段数
            // 新格式：第二字段是 contentHash；旧 meta 无此字段，读不到视为不匹配（安全重下）
            try {
                return contentHash.equals(in.readUTF());
            } catch (Exception noHash) {
                return false;
            }
        } catch (Exception e) {
            return false;
        }
    }

    /** 初始化缓存目录并写入段数（覆盖旧 meta）。 */
    public void init(int totalSegments) throws IOException { init(totalSegments, null); }

    /** v4.9：写入段数 + 播放列表内容指纹（覆盖旧 meta）。 */
    public void init(int totalSegments, String contentHash) throws IOException {
        if (!dir.exists() && !dir.mkdirs()) throw new IOException("无法创建缓存目录");
        File meta = new File(dir, META);
        try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(meta)))) {
            out.writeInt(totalSegments);
            out.writeUTF(contentHash == null ? "" : contentHash);
        }
    }

    /** v4.9：对媒体播放列表正文取稳定指纹（MD5 前 16 位），用于缓存内容一致性校验（纯 Java 可自检）。 */
    public static String contentHash(String mediaText) {
        if (mediaText == null) return "";
        try {
            byte[] md5 = MessageDigest.getInstance("MD5").digest(mediaText.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < 8; i++) sb.append(String.format(Locale.US, "%02x", md5[i]));
            return sb.toString();
        } catch (Exception e) {
            return Integer.toHexString(mediaText.hashCode());
        }
    }

    /** 某段是否已完成（存在且非空）。 */
    public boolean has(int index) {
        File f = fileOf(index);
        return f.exists() && f.length() > 0;
    }

    public File fileOf(int index) { return new File(dir, "seg_" + index + ".bin"); }

    /** 原子落盘：先写同名 .tmp，写完 rename 成正式段文件，杜绝半截坏段被当成完成。 */
    public void write(int index, byte[] data) throws IOException {
        if (data == null || data.length == 0) throw new IOException("空段不写入缓存");
        if (!dir.exists() && !dir.mkdirs()) throw new IOException("无法创建缓存目录");
        File tmp = new File(dir, "seg_" + index + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(data);
            out.flush();
        }
        File dst = fileOf(index);
        if (dst.exists() && !dst.delete()) throw new IOException("无法覆盖旧分段缓存");
        if (!tmp.renameTo(dst)) throw new IOException("分段缓存落盘失败");
    }

    /** 读回某段（合并阶段用）。 */
    public byte[] read(int index) throws IOException {
        File f = fileOf(index);
        if (!f.exists()) throw new IOException("分段 " + index + " 的缓存不存在");
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] data = new byte[(int) f.length()];
            int off = 0;
            while (off < data.length) {
                int n = in.read(data, off, data.length - off);
                if (n < 0) break;
                off += n;
            }
            if (off != data.length) {
                byte[] exact = new byte[off];
                System.arraycopy(data, 0, exact, 0, off);
                return exact;
            }
            return data;
        }
    }

    /** v5.4：合并下载完成标记文件——证明 merged.ts 已由全部段完整合并。
     *  合成阶段被系统杀进程后，凭它 + 字节数校验可直接续合成，无需重下全部分段。 */
    private static final String MERGED_DONE = "merged.done";
    private static final int DONE_MAGIC = 0x56444C31; // "VDL1"
    private static final int DONE_VERSION = 1;

    /** 下载并合并全部完成后写标记。mergedBytes 必须是 merged.ts 的实际字节数，恢复时精确比对。 */
    public void markMerged(long expectedDurationUs, int segmentCount, long mergedBytes,
                           String contentHash) throws IOException {
        if (!dir.exists() && !dir.mkdirs()) throw new IOException("无法创建缓存目录");
        File tmp = new File(dir, MERGED_DONE + ".tmp");
        try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(tmp)))) {
            out.writeInt(DONE_MAGIC);
            out.writeInt(DONE_VERSION);
            out.writeLong(expectedDurationUs);
            out.writeInt(segmentCount);
            out.writeLong(mergedBytes);
            out.writeUTF(contentHash == null ? "" : contentHash);
        }
        File dst = new File(dir, MERGED_DONE);
        if (dst.exists() && !dst.delete()) throw new IOException("无法覆盖旧合并标记");
        if (!tmp.renameTo(dst)) throw new IOException("合并标记落盘失败");
    }

    /** 读取合并完成标记；文件损坏/版本不符返回 null。 */
    public MergedDone readMergedDone() {
        File f = new File(dir, MERGED_DONE);
        if (!f.exists()) return null;
        try (DataInputStream in = new DataInputStream(new BufferedInputStream(new FileInputStream(f)))) {
            if (in.readInt() != DONE_MAGIC) return null;
            if (in.readInt() != DONE_VERSION) return null;
            long dur = in.readLong();
            int segs = in.readInt();
            long bytes = in.readLong();
            String hash = in.readUTF();
            return new MergedDone(dur, segs, bytes, hash);
        } catch (Exception e) {
            return null;
        }
    }

    /** 合并完成标记的快照（不可变）。 */
    public static final class MergedDone {
        public final long expectedDurationUs;
        public final int segmentCount;
        public final long mergedBytes;
        public final String contentHash;
        MergedDone(long d, int s, long b, String h) {
            this.expectedDurationUs = d; this.segmentCount = s; this.mergedBytes = b; this.contentHash = h;
        }
    }

    /** 清空该视频的全部缓存（下载成功后调用，释放空间）。 */
    public void clear() {
        File[] files = dir.listFiles();
        if (files != null) for (File f : files) {
            if (!f.delete()) f.deleteOnExit();
        }
        dir.delete();
    }
}
