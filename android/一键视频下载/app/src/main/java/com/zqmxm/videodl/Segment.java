package com.zqmxm.videodl;

/**
 * 一个视频分段的信息。
 *
 * <p>纯数据类，不依赖任何 Android API，方便在本地用 javac 自检。</p>
 */
public final class Segment {
    /** 分段的完整下载地址（已把相对路径补齐成绝对地址）。 */
    public final String url;
    /** AES-128 密钥的完整地址；未加密则为 null。 */
    public final String keyUri;
    /** 初始化向量（十六进制字符串，可带 0x 前缀）；为 null 时用分段序号推导。 */
    public final String iv;
    /** 分段序号（EXT-X-MEDIA-SEQUENCE + 下标），用于默认 IV。 */
    public final long sequence;
    /** EXT-X-MAP 的初始化段地址（fMP4 用），可能为 null。 */
    public final String mapUri;

    public Segment(String url, String keyUri, String iv, long sequence, String mapUri) {
        this.url = url;
        this.keyUri = keyUri;
        this.iv = iv;
        this.sequence = sequence;
        this.mapUri = mapUri;
    }
}
