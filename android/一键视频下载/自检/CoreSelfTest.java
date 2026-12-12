import com.zqmxm.videodl.*;
import java.util.Arrays;
import java.util.List;

/** 核心逻辑自检：零依赖，装个 JDK 就能跑。 */
public class CoreSelfTest {
    static int passed = 0;

    static void check(boolean cond, String name) {
        if (!cond) throw new AssertionError("失败: " + name);
        passed++;
        System.out.println("  ✓ " + name);
    }

    public static void main(String[] args) throws Exception {
        System.out.println("== 一键视频下载 · 核心自检 ==");

        // 1. 相对地址补全
        check(UrlKit.resolve("https://a.com/v/index.m3u8", "seg1.ts").equals("https://a.com/v/seg1.ts"), "相对路径补全");
        check(UrlKit.resolve("https://a.com/v/index.m3u8", "/key.bin").equals("https://a.com/key.bin"), "根路径补全");
        check(UrlKit.resolve("https://a.com/v/", "https://b.com/x.m3u8").equals("https://b.com/x.m3u8"), "绝对地址保持不变");
        check(UrlKit.resolve("https://a.com/v/", "//b.com/x.ts").equals("https://b.com/x.ts"), "协议相对地址补全");

        // 2. 从网页里抓候选地址
        String html = "<script>var u='https:\\/\\/cdn.site.com\\/live\\/index.m3u8';"
                + " var v=\"https://cdn.site.com/movie.mp4?token=1\";</script>";
        List<String> cands = UrlKit.extractCandidates(html, "https://site.com/watch");
        check(cands.size() >= 2, "抓到 2 个候选地址");
        check(UrlKit.isM3u8(cands.get(0)), "m3u8 排在前面");
        check(UrlKit.pickBest(cands).contains(".m3u8"), "优先选 m3u8");

        // 3. master 列表选最高清
        String master = "#EXTM3U\n"
                + "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\nlow.m3u8\n"
                + "#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1920x1080\nhigh.m3u8\n";
        check(M3u8Parser.isMaster(master), "识别 master 列表");
        check(M3u8Parser.pickBestVariant(master, "https://a.com/v/master.m3u8")
                .equals("https://a.com/v/high.m3u8"), "选中最高带宽流");

        // 4. media 列表解析（含加密、MAP、序号）
        String media = "#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:10\n"
                + "#EXT-X-KEY:METHOD=AES-128,URI=\"key.bin\",IV=0x000102030405060708090A0B0C0D0E0F\n"
                + "#EXT-X-MAP:URI=\"init.mp4\"\n"
                + "#EXTINF:10,\nseg1.ts\n"
                + "#EXTINF:10,\nseg2.ts\n";
        List<Segment> segs = M3u8Parser.parseMedia(media, "https://a.com/v/media.m3u8");
        check(segs.size() == 2, "解析出 2 个分段");
        check(segs.get(0).url.equals("https://a.com/v/seg1.ts"), "分段地址正确");
        check(segs.get(0).keyUri.equals("https://a.com/v/key.bin"), "密钥地址正确");
        check(segs.get(0).sequence == 10 && segs.get(1).sequence == 11, "分段序号递增");
        check("https://a.com/v/init.mp4".equals(segs.get(0).mapUri), "初始化段地址正确");

        // 5. 默认 IV 推导
        byte[] iv = Crypto.ivFromSequence(1);
        check(iv.length == 16 && iv[15] == 1 && iv[14] == 0, "序号1的默认IV低字节正确");
        byte[] hex = Crypto.hexToBytes("0x0001");
        check(hex.length == 2 && hex[1] == 1, "十六进制转换正确");

        // 6. AES 加解密往返（用标准 JDK 加密后解密，验证解密实现）
        javax.crypto.Cipher enc = javax.crypto.Cipher.getInstance("AES/CBC/PKCS5Padding");
        byte[] key = "0123456789abcdef".getBytes("UTF-8");
        byte[] ivb = new byte[16];
        enc.init(javax.crypto.Cipher.ENCRYPT_MODE,
                new javax.crypto.spec.SecretKeySpec(key, "AES"),
                new javax.crypto.spec.IvParameterSpec(ivb));
        byte[] cipher = enc.doFinal("hello视频分段".getBytes("UTF-8"));
        byte[] plain = Crypto.decrypt(cipher, key, ivb);
        check("hello视频分段".equals(new String(plain, "UTF-8")), "AES 加解密往返一致");

        // 7. 两跳解析：从影视网页 JS 里提取 player_aaaa 的中转地址
        String jsHtml = "<script>var player_aaaa={\"flag\":\"play\","
                + "\"url\":\"https:\\/\\/v.lzcdn27.com\\/share\\/abc123\","
                + "\"from\":\"liangzi\"}</script>";
        List<String> playerUrls = UrlKit.extractPlayerUrls(jsHtml, "https://m.site.com/watch/1.html");
        check(playerUrls.size() == 1, "提取到 player_aaaa 中转地址");
        check(playerUrls.get(0).equals("https://v.lzcdn27.com/share/abc123"), "中转地址反转义正确");

        // 8. 中转播放页里提取相对路径 m3u8（var main = "...m3u8?sign=..."）
        String shareHtml = "<script>var main = \"/20261211/xx/index.m3u8?sign=abc\";</script>";
        List<String> m3u8s = UrlKit.extractM3u8InPlayer(shareHtml, "https://v.lzcdn27.com/share/abc123");
        check(m3u8s.size() == 1, "从中转页提取到 m3u8");
        check(m3u8s.get(0).equals("https://v.lzcdn27.com/20261211/xx/index.m3u8?sign=abc"), "相对 m3u8 补全为绝对地址");

        // 9. 网络重试退避：指数增长且有抖动，上限 8 秒
        long b0 = Http.backoffMs(0), b3 = Http.backoffMs(3), b9 = Http.backoffMs(9);
        check(b0 >= 400 && b0 <= 600, "首次退避约 500ms");
        check(b3 >= 3200 && b3 <= 4800, "第4次退避约 4s");
        check(b9 >= 6400 && b9 <= 9600, "退避封顶约 8s 不无限增长");

        System.out.println("== 全部通过，共 " + passed + " 项 ==");
    }
}
