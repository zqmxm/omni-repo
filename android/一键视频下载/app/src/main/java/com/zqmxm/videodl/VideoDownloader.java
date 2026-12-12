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

        // 第一步：拿到 m3u8 地址（支持网页 → 中转播放页 → m3u8 的多跳解析）
        String m3u8Url = resolveM3u8(pageUrl, referer, listener);
        if (m3u8Url == null) {
            throw new IllegalStateException(
                    "没能从这个网址里自动找到 m3u8 或视频地址。\n" +
                    "请尝试直接复制 m3u8 地址粘贴进来；部分网站需要登录或禁用了自动抓取。");
        }
        notifyStatus(listener, "找到视频地址，开始解析分段");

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

    /**
     * 从用户粘贴的地址一路解析出真正的 m3u8。
     *
     * <p>支持三种情况：
     * ① 直接就是 m3u8 地址 → 原样返回；
     * ② 网页源码里直接有 m3u8 / mp4 → 取一个；
     * ③ 网页里只有「中转播放地址」（如 player_aaaa.url = .../share/xxx）
     *    → 跟进这个中转页，从中提取 m3u8（含相对路径）。</p>
     *
     * <p>为防止死循环，最多跟进 3 层，且已访问过的地址不再重复抓取。</p>
     */
    private String resolveM3u8(String startUrl, String referer, Listener listener) throws Exception {
        java.util.Set<String> visited = new java.util.LinkedHashSet<>();
        java.util.List<String> queue = new java.util.ArrayList<>();
        queue.add(startUrl);

        for (int depth = 0; depth < 3 && !queue.isEmpty(); depth++) {
            String current = queue.remove(0);
            if (visited.contains(current)) continue;
            visited.add(current);

            if (UrlKit.isM3u8(current) || UrlKit.isDirectVideo(current)) {
                return current;
            }

            notifyStatus(listener, depth == 0 ? "正在打开网页并查找视频地址…"
                    : "发现中转播放页，正在继续解析（第 " + depth + " 跳）…");
            String html = Http.getText(current, referer, 8 * 1024 * 1024);

            // 优先找直接写出来的 m3u8 / mp4
            List<String> direct = UrlKit.extractCandidates(html, current);
            String hit = UrlKit.pickBest(direct);
            if (hit != null) return hit;

            // 找带引号的 m3u8（中转页里的 var main = "...m3u8" 这种相对路径写法）
            List<String> inPlayer = UrlKit.extractM3u8InPlayer(html, current);
            if (!inPlayer.isEmpty()) return inPlayer.get(0);

            // 还没找到 → 把网页里的「中转播放地址」加入队列，下一跳继续
            List<String> playerUrls = UrlKit.extractPlayerUrls(html, current);
            for (String u : playerUrls) {
                if (!visited.contains(u)) queue.add(u);
            }
        }
        return null;
    }

    private static void notifyStatus(Listener l, String text) {
        if (l != null) l.onStatus(text);
    }
}
