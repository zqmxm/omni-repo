"""AES-128 解密工具（HLS 标准加密）。

从 Android 版 Crypto.java 移植。只实现规范的 AES-128-CBC 解密，用于播放/下载
公开流里的标准加密分段；不破解任何私有 DRM。
依赖 pycryptodomex（模块名 Cryptodome），同时兼容 pycryptodome（模块名 Crypto）。
"""
from __future__ import annotations


def _get_aes():
    try:
        from Cryptodome.Cipher import AES  # pycryptodomex
        return AES
    except ImportError:
        from Crypto.Cipher import AES  # pycryptodome
        return AES


def hex_to_bytes(hex_text: str | None) -> bytes | None:
    """把十六进制字符串转成字节数组，容忍 0x 前缀和空白。"""
    if hex_text is None:
        return None
    value = hex_text.strip()
    if value.lower().startswith("0x"):
        value = value[2:]
    value = re_sub_whitespace(value)
    if len(value) % 2:
        value = "0" + value
    try:
        return bytes.fromhex(value)
    except ValueError:
        return None


def re_sub_whitespace(text: str) -> str:
    """去掉字符串里所有空白字符。"""
    return "".join(text.split())


def iv_from_sequence(sequence: int) -> bytes:
    """HLS 默认 IV：用分段序号的大端 128 位表示（序号写入低 8 字节）。"""
    iv = bytearray(16)
    seq = sequence & 0xFFFFFFFFFFFFFFFF
    for i in range(8):
        iv[15 - i] = seq & 0xFF
        seq >>= 8
    return bytes(iv)


def decrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
    """AES-128-CBC 解密；HLS 使用 PKCS7 填充。

    部分源站的加密分段不带填充（明文恰好是 16 的倍数），这里做兼容处理：
    仅当最后 padding 字节合法时才去掉填充，否则原样返回明文。
    """
    if key is None or len(key) != 16:
        raise ValueError("密钥必须是 16 字节")
    if iv is None or len(iv) != 16:
        raise ValueError("IV 必须是 16 字节")
    AES = _get_aes()
    cipher = AES.new(key, AES.MODE_CBC, iv)
    plain = cipher.decrypt(data)
    pad = plain[-1] if plain else 0
    if 1 <= pad <= 16 and len(plain) >= pad and plain[-pad:] == bytes([pad]) * pad:
        return plain[:-pad]
    return plain
