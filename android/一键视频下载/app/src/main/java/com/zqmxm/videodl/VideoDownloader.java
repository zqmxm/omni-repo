package com.zqmxm.videodl;

import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.List;

/**
 * 一键视频下载的核心编排逻辑，与 Android 解耦（纯 Java）。
 *
 * <p>流程：粘贴的网址 → 自动找 m3u8 → 解析分段 → 逐段下载（必要时 AES-128 解密）
 * → 按顺序合并成一个完整视频文件。全程无需人工干预。</p>
 *
 * <p>输出为 MPEG-TS 容器（.ts）。m3u8 的分段本身就是 TS/fMP4，按顺序拼接即可得到
 * 一个完整可播放的视频；这是最稳妥的“分段合成”，大多数播放器（含手机自带播放器、
 * VLC、MX Player）都能直接播放。合并后的文件可再用任意转封装工具转成 mp4。</p>
 */
public final class VideoDownloader {
    private final CancelTokenHolder holder;

    /** 进度回调。 */
    public interface Listener {
        void onStatus(String text);
        void onProgress(int done, int total, long bytes);
        void onDone(String path, long bytes);
    }

    public static final class CancelTokenHolder {
        public Http.CancelToken token = new Http.CancelToken();
        public void cancel() { if (token != null) token.cancelled = true; }
        public boolean isCancelled() { return token != null && token.cancelled; }
    }

    public VideoDownloader() { this.holder = new CancelTokenHolder(); }

    public CancelTokenHolder cancelToken() { return holder; }

    /** 执行下载。outputFile 为最终合并输出路径（建议以 .ts 结尾）。 */
    public String download(String inputUrl, String referer, File outputFile, Listener listener)
            throws Exception {
        Http.CancelToken cancel = new Http.CancelToken();
        holder.token = cancel;

        String pageUrl = inputUrl.trim();
        String m3u8Url;

        // 第一步：拿到 m3u8 地址
        if (UrlKit.isM3u8(pageUrl)) {
            m3u8Url = pageUrl;
            notifyStatus(listener, "已识别为 m3u8 地址，开始解析");
        } else {
            notifyStatus(listener, "正在打开网页并查找视频地址…");
            String html = Http.getText(pageUrl, referer, 8 * 1024 * 1024);
            List<String> candidates = UrlKit.extractCandidates(html, pageUrl);
            m3u8Url = UrlKit.pickBest(candidates);
            if (m3u8Url == null) {
                throw new IllegalStateException(
                        "没能从这个网页里自动找到 m3u8 或视频地址。\n" +
                        "请尝试直接复制 m3u8 地址粘贴进来；部分网站需要登录或禁用了自动抓取。");
            }
            notifyStatus(listener, "找到视频地址，开始解析分段");
        }

        // 第二步：解析 m3u8，若是 master 再选最高清的一条
        String mainText = Http.getText(m3u8Url, referer, 4 * 1024 * 1024);
        String mediaUrl = m3u8Url;
        String mediaText = mainText;
        if (M3u8Parser.isMaster(mainText)) {
            notifyStatus(listener, "检测到多清晰度，正在选择最高画质");
            String best = M3u8Parser.pickBestVariant(mainText, m3u8Url);
            if (best == null) throw new IllegalStateException("播放列表里找不到可用清晰度");
            mediaUrl = best;
            mediaText = Http.getText(mediaUrl, referer, 4 * 1024 * 1024);
        }

        List<Segment> segments = M3u8Parser.parseMedia(mediaText, mediaUrl);
        if (segments.isEmpty()) throw new IOException("播放列表里没有可用的视频分段");
        final int total = segments.size();
        notifyStatus(listener, "共 " + total + " 个分段，开始下载并合并");

        // 第三步：逐段下载 + 解密 + 合并
        File parent = outputFile.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        String mapWritten = null;
        long bytes = 0;

        try (OutputStream fos = new BufferedOutputStream(new FileOutputStream(outputFile), 64 * 1024)) {
            int done = 0;
            for (Segment seg : segments) {
                if (cancel.cancelled) throw new Http.CanceledException("已取消下载");

                // fMP4 初始化段：整个视频只写一次
                if (seg.mapUri != null && !seg.mapUri.equals(mapWritten)) {
                    byte[] init = Http.getBytes(seg.mapUri, referer, 32 * 1024 * 1024);
                    fos.write(init);
                    bytes += init.length;
                    mapWritten = seg.mapUri;
                }

                byte[] chunk = Http.getBytes(seg.url, referer, 64 * 1024 * 1024);
                if (seg.keyUri != null) {
                    byte[] key = Http.getBytes(seg.keyUri, referer, 4096);
                    byte[] iv = seg.iv != null ? Crypto.hexToBytes(seg.iv) : Crypto.ivFromSequence(seg.sequence);
                    if (iv == null || iv.length != 16) iv = Crypto.ivFromSequence(seg.sequence);
                    chunk = Crypto.decrypt(chunk, key, iv);
                }
                fos.write(chunk);
                bytes += chunk.length;
                done++;
                if (listener != null) listener.onProgress(done, total, bytes);
            }
        }

        if (listener != null) listener.onDone(outputFile.getAbsolutePath(), bytes);
        return outputFile.getAbsolutePath();
    }

    private static void notifyStatus(Listener l, String text) {
        if (l != null) l.onStatus(text);
    }
}
