package com.zqmxm.videodl;

import java.io.ByteArrayOutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Random;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 公共 DNS 兜底（纯 Java，便于本地自检）。
 *
 * <p>移植电脑版 v1.0.17 http_client.py 的口径：系统 DNS 优先，解析不了某些影视站域名时，
 * 用 UDP 直接向公共 DNS 查 A 记录，避免整条下载因为 "Unable to resolve host" 报废。
 * 日志里反复出现的 DNS 失败正属于这一类（本机/运营商 DNS 不通，但公共 DNS 能解析）。</p>
 *
 * <p>解析结果按域名缓存；IP 只用于建连，HTTP 层仍保留原域名的 Host 头与 HTTPS SNI，
 * 不改变任何站点看到的名字（见 {@link Http}）。</p>
 */
public final class DnsKit {
    private DnsKit() {}

    /** 阿里 / 腾讯 / 114 / Google，口径与电脑版 _DNS_SERVERS 一致。 */
    public static final String[] SERVERS = {"223.5.5.5", "119.29.29.29", "114.114.114.114", "8.8.8.8"};

    private static final int DNS_PORT = 53;
    private static final int SO_TIMEOUT_MS = 2000;
    private static final ConcurrentHashMap<String, String> CACHE = new ConcurrentHashMap<>();
    private static final Random RANDOM = new Random();

    /** 系统 DNS 解析结果缓存（含失败占位由调用方区分），避免 128 路并发时反复查系统 resolver。 */
    public static String systemResolveCached(String host) {
        if (blank(host) || isIpLiteral(host)) return host;
        String cached = CACHE.get(host);
        if (cached != null) return cached.isEmpty() ? null : cached;
        String ip = systemResolve(host);
        CACHE.put(host, ip == null ? "" : ip);
        return ip;
    }

    /** 只用系统 resolver 查第一个 IPv4；失败返回 null，绝不抛异常。 */
    public static String systemResolve(String host) {
        if (blank(host)) return null;
        try {
            for (InetAddress addr : InetAddress.getAllByName(host)) {
                String ip = addr.getHostAddress();
                if (ip != null && ip.indexOf('.') > 0 && ip.indexOf(':') < 0) return ip;
            }
        } catch (Throwable ignored) { }
        return null;
    }

    /** 系统 DNS 优先，失败再走公共 DNS；返回 null 表示彻底解析不了。 */
    public static String resolve(String host) {
        String sys = systemResolveCached(host);
        if (sys != null) return sys;
        return publicDns(host);
    }

    /** 逐个公共 DNS 服务器查 A 记录，返回第一个 IPv4 并缓存；全部失败返回 null。 */
    public static String publicDns(String host) {
        if (blank(host) || isIpLiteral(host)) return isIpLiteral(host) ? host : null;
        String cached = CACHE.get("public:" + host);
        if (cached != null) return cached.isEmpty() ? null : cached;
        byte[] query = buildQuery(host, RANDOM.nextInt(0x10000));
        if (query == null) return null;
        String ip = null;
        for (String server : SERVERS) {
            DatagramSocket sock = null;
            try {
                sock = new DatagramSocket();
                sock.setSoTimeout(SO_TIMEOUT_MS);
                sock.send(new DatagramPacket(query, query.length,
                        new InetSocketAddress(server, DNS_PORT)));
                byte[] buf = new byte[4096];
                DatagramPacket reply = new DatagramPacket(buf, buf.length);
                sock.receive(reply);
                byte[] data = new byte[reply.getLength()];
                System.arraycopy(buf, 0, data, 0, reply.getLength());
                int id = ((query[0] & 0xFF) << 8) | (query[1] & 0xFF);
                ip = parseFirstA(data, id);
                if (ip != null) break;
            } catch (Throwable ignored) {
                // 换下一个公共 DNS
            } finally {
                if (sock != null) try { sock.close(); } catch (Throwable ignored) { }
            }
        }
        CACHE.put("public:" + host, ip == null ? "" : ip);
        return ip;
    }

    /** 构造 DNS A 查询报文（递归期望、标准 question）。自检可离线验证。 */
    public static byte[] buildQuery(String host, int transactionId) {
        if (blank(host)) return null;
        try {
            ByteArrayOutputStream labels = new ByteArrayOutputStream();
            for (String part : host.trim().replaceAll("\\.$", "").split("\\.")) {
                byte[] b = part.getBytes(StandardCharsets.UTF_8);
                if (b.length > 63 || b.length == 0) return null;
                labels.write(b.length);
                labels.write(b);
            }
            labels.write(0);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            write16(out, transactionId & 0xFFFF);
            write16(out, 0x0100); // RD
            write16(out, 1);      // QDCOUNT
            write16(out, 0); write16(out, 0); write16(out, 0);
            out.write(labels.toByteArray());
            write16(out, 1);      // TYPE=A
            write16(out, 1);      // CLASS=IN
            return out.toByteArray();
        } catch (Throwable e) {
            return null;
        }
    }

    /** 解析 DNS 应答里的第一条 A 记录（支持压缩指针），ID 不符/无 A 记录返回 null。 */
    public static String parseFirstA(byte[] data, int transactionId) {
        if (data == null || data.length < 12) return null;
        if (u16(data, 0) != (transactionId & 0xFFFF)) return null;
        int qd = u16(data, 4), an = u16(data, 6);
        int off = 12;
        for (int i = 0; i < qd; i++) {
            off = skipName(data, off);
            if (off < 0) return null;
            off += 4;
            if (off > data.length) return null;
        }
        for (int i = 0; i < an; i++) {
            off = skipName(data, off);
            if (off < 0 || off + 10 > data.length) return null;
            int type = u16(data, off), cls = u16(data, off + 2);
            int rdlen = u16(data, off + 8);
            off += 10;
            if (off + rdlen > data.length) return null;
            if (type == 1 && cls == 1 && rdlen == 4) {
                return (data[off] & 0xFF) + "." + (data[off + 1] & 0xFF) + "."
                        + (data[off + 2] & 0xFF) + "." + (data[off + 3] & 0xFF);
            }
            off += rdlen;
        }
        return null;
    }

    /** 跳过 DNS 报文里的域名（遇压缩指针占 2 字节）。 */
    private static int skipName(byte[] data, int off) {
        while (off < data.length) {
            int len = data[off] & 0xFF;
            if ((len & 0xC0) == 0xC0) return off + 2;
            if (len == 0) return off + 1;
            off += 1 + len;
        }
        return -1;
    }

    public static boolean isIpLiteral(String host) {
        if (blank(host)) return false;
        return host.matches("\\d{1,3}(\\.\\d{1,3}){3}");
    }

    /** 供自检注入解析结果，避免依赖真实网络。 */
    public static void cache(String host, String ip) {
        if (!blank(host)) CACHE.put(host, ip == null ? "" : ip);
    }

    public static String cached(String host) { return host == null ? null : CACHE.get(host); }

    public static void clearCache() { CACHE.clear(); }

    public static String hostOf(String url) {
        if (url == null) return null;
        try { return new java.net.URL(url).getHost(); } catch (Exception e) { return null; }
    }

    private static void write16(ByteArrayOutputStream out, int v) {
        out.write((v >> 8) & 0xFF);
        out.write(v & 0xFF);
    }

    private static int u16(byte[] d, int off) {
        return ((d[off] & 0xFF) << 8) | (d[off + 1] & 0xFF);
    }

    private static boolean blank(String s) { return s == null || s.trim().isEmpty(); }

    /** 大小写归一化，避免同一域名重复查询。 */
    public static String norm(String host) {
        return host == null ? null : host.trim().toLowerCase(Locale.US);
    }
}
