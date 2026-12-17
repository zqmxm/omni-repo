package com.zqmxm.videodl;

import java.util.Locale;

/**
 * 输出格式配置（纯 Java，便于本地自检）。
 *
 * <p>支持两种保存格式：
 * <ul>
 *   <li>{@code mp4} —— 默认，标准 MP4 容器（手机相册、微信、抖音等普遍识别）；
 *       合并后的 TS 用 v5.7 纯 Java 流式封装器单遍无损转 MP4（不重编码、不掉画质），
 *       异常时自动回退系统 MediaMuxer 标准路径。</li>
 *   <li>{@code ts} —— 分段原始容器的无损拼接，最快最稳，兼容性稍弱。</li>
 * </ul>
 * 文件名后缀和 MIME 类型都从这里统一取，避免界面、服务两处不一致。</p>
 */
public final class FormatKit {
    public static final String MP4 = "mp4";
    public static final String TS = "ts";
    /** v6.0：直链视频按原容器透传保存（不重编码），只影响后缀/MIME，不加入界面格式选项。 */
    public static final String WEBM = "webm";
    public static final String MKV = "mkv";
    public static final String FLV = "flv";

    private FormatKit() {}

    /** 归一化用户输入；非法值一律回退到默认 mp4。 */
    public static String normalize(String fmt) {
        if (fmt == null) return MP4;
        String f = fmt.trim().toLowerCase(Locale.US);
        return TS.equals(f) ? TS : MP4;
    }

    /** 文件扩展名（不带点）。v6.0：直链透传格式按原后缀，界面仍只在 MP4/TS 间选。 */
    public static String ext(String fmt) {
        String f = fmt == null ? "" : fmt.trim().toLowerCase(Locale.US);
        if (TS.equals(f)) return "ts";
        if (WEBM.equals(f)) return "webm";
        if (MKV.equals(f)) return "mkv";
        if (FLV.equals(f)) return "flv";
        return "mp4";
    }

    /** 系统 MediaStore / SAF 用的 MIME 类型。 */
    public static String mime(String fmt) {
        String e = ext(fmt);
        if ("ts".equals(e)) return "video/mp2t";
        if ("webm".equals(e)) return "video/webm";
        if ("mkv".equals(e)) return "video/x-matroska";
        if ("flv".equals(e)) return "video/x-flv";
        return "video/mp4";
    }

    /** 给用户看的中文名。 */
    public static String label(String fmt) {
        String e = ext(fmt);
        if ("ts".equals(e)) return "TS（原始拼接，最快）";
        if ("webm".equals(e)) return "WEBM（直链原格式）";
        if ("mkv".equals(e)) return "MKV（直链原格式）";
        if ("flv".equals(e)) return "FLV（直链原格式）";
        return "MP4（通用，推荐）";
    }

    /** 是否需要在合并后做 MP4 转封装。 */
    public static boolean needRemux(String fmt) {
        return MP4.equals(normalize(fmt));
    }
}
