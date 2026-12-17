package com.zqmxm.videodl;

/**
 * 分段内容校验：识别服务器「HTTP 200 却返回 404 错误网页」的假成功。
 *
 * <p>实测某些视频源（CDN x-cache: UPDATING 时）约 30% 的分段请求会返回状态码 200，
 * 但内容其实是一个 2KB 的 HTML「404 Not Found」页面。网络层只看状态码会误判为成功，
 * 把 HTML 当视频段拼进去，导致合并后的文件时长缩水、播放卡顿甚至打不开。
 * 本类在写入前对每段字节做校验，把假响应拦下来并触发换址重试。</p>
 *
 * <p>纯 Java、无 Android 依赖，可离线自检。</p>
 */
public final class TsKit {
    private TsKit() {}

    /** MPEG-TS 固定包长 188 字节，每个包首字节必须是同步字节 0x47。 */
    public static final int TS_PACKET = 188;

    /**
     * 内容是否像 HTML 错误页（服务器假 404 的典型特征）。
     * 只看开头，不扫描全段，避免对几十 MB 的视频段造成性能开销。
     */
    public static boolean looksLikeHtml(byte[] d) {
        if (d == null || d.length < 8) return false;
        int i = 0;
        while (i < d.length && i < 64) {
            byte b = d[i];
            if (b == ' ' || b == '\t' || b == '\r' || b == '\n' || b == '\f') { i++; continue; }
            break;
        }
        if (i >= d.length) return false;
        // HTML / XML 文档一定以 '<' 开始（可能在若干空白之后）
        return (d[i] & 0xFF) == '<';
    }

    /**
     * 内容是否像合法 MPEG-TS：抽查前若干个包的首字节都是 0x47 同步字节。
     * 加密后的 TS 不再满足此特征，调用方需按是否加密决定是否启用该校验。
     */
    public static boolean looksLikeTs(byte[] d) {
        if (d == null || d.length < TS_PACKET) return false;
        // 首字节必须是同步字节 0x47。HTML 假页首字节是 '<'，在此被拦下。
        // 不强制每个 188 字节都是 0x47，以兼容少数 192 字节包（M2TS）的合法源。
        if ((d[0] & 0xFF) != 0x47) return false;
        // 再抽查一个后续同步点（兼容 188 与 192 两种包长），进一步排除随机字节
        boolean sync188 = d.length > TS_PACKET && (d[TS_PACKET] & 0xFF) == 0x47;
        boolean sync192 = d.length > 192 && (d[192] & 0xFF) == 0x47;
        return sync188 || sync192 || d.length <= TS_PACKET;
    }

    /**
     * 分段内容是否可用于合并。
     *
     * @param d       下载到的字节
     * @param tsMode  该段是否为「未加密、未使用 fMP4 init 段」的纯 TS。
     *                仅此模式才要求 TS 同步字节；加密段/fMP4 段只做 HTML 排除。
     */
    public static boolean usable(byte[] d, boolean tsMode) {
        if (d == null || d.length < 16) return false;
        if (looksLikeHtml(d)) return false;
        if (tsMode && !looksLikeTs(d)) return false;
        return true;
    }
}
