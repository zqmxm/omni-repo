package com.zqmxm.videodl;

import javax.crypto.Cipher;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * AES-128 解密工具（HLS 标准加密）。
 *
 * <p>只实现规范的 AES-128-CBC 解密，用于播放/下载公开流里的标准加密分段；
 * 不破解任何私有 DRM。纯 Java，便于本地自检。</p>
 */
public final class Crypto {
    private Crypto() {}

    /** 把十六进制字符串转成字节数组，容忍 0x 前缀和空白。 */
    public static byte[] hexToBytes(String hex) {
        if (hex == null) return null;
        String h = hex.trim();
        if (h.toLowerCase().startsWith("0x")) h = h.substring(2);
        h = h.replaceAll("\\s", "");
        if (h.length() % 2 != 0) h = "0" + h;
        byte[] out = new byte[h.length() / 2];
        for (int i = 0; i < out.length; i++) {
            out[i] = (byte) Integer.parseInt(h.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    /**
     * HLS 默认 IV：用分段序号的大端 128 位表示。
     * 序号写入低 8 字节，高 8 字节补 0。
     */
    public static byte[] ivFromSequence(long seq) {
        byte[] iv = new byte[16];
        for (int i = 0; i < 8; i++) {
            iv[15 - i] = (byte) (seq & 0xFF);
            seq >>>= 8;
        }
        return iv;
    }

    /** AES-128-CBC 解密；HLS 使用 PKCS7，对应 Java 的 PKCS5Padding。 */
    public static byte[] decrypt(byte[] data, byte[] key, byte[] iv) throws Exception {
        if (key == null || key.length != 16) throw new IllegalArgumentException("密钥必须是 16 字节");
        Cipher cipher = Cipher.getInstance("AES/CBC/PKCS5Padding");
        cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new IvParameterSpec(iv));
        return cipher.doFinal(data);
    }
}
