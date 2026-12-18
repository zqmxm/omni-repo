import hashlib, struct, zlib, re, marshal
b = open('orig.exe','rb').read()
out = []
def w(s=''): out.append(s)
w('# 原版 exe 对照报告')
w()
w(f'- 大小：{len(b):,} B')
h = hashlib.sha256(b).hexdigest()
w(f'- sha256：`{h}`')
w('- 仓库登记 digest：`c87f72127584977e55346831b3f19b36cfbd409601341e1137c3818702b8fe9f`')
w(f'- digest 一致：**{"是" if h=="c87f72127584977e55346831b3f19b36cfbd409601341e1137c3818702b8fe9f" else "否"}**')
w(f'- 文件头：`{b[:2]}`；PE 签名偏移 0x{int.from_bytes(b[0x3c:0x40],"little"):x}')
MAGIC = b'MEI\014\013\012\013\016'
pos = b.rfind(MAGIC)
entries = []
pyz = None
if pos < 0:
    w('- PyInstaller cookie：**未找到**（可能不是 PyInstaller 打包）')
else:
    try:
        magic, pkglen, tocoff, toclen, pyvers, pylib = struct.unpack('!8sIIII64s', b[pos:pos+88])
        overlay = len(b) - pkglen
        toc = overlay + tocoff
        w(f'- PyInstaller CArchive：cookie@0x{pos:x}，包长 {pkglen:,}，TOC {toclen:,} 字节，Python 版本码 {pyvers}，库名 `{pylib.rstrip(bytes([0])).decode("utf-8","replace")}`')
        p, end = toc, toc + toclen
        while p < end:
            elen, off, clen, ulen, flag, typ = struct.unpack('!IIIIBc', b[p:p+18])
            if elen < 18: break
            name = b[p+18:p+elen].rstrip(bytes([0])).decode('utf-8','replace')
            entries.append((name, typ.decode('latin1'), off, clen, ulen, flag))
            p += elen
        w(f'- 归档条目数：**{len(entries)}**')
        w()
        w('## 归档条目（类型 / 压缩后 / 原始大小 / 名称）')
        w()
        w('```')
        for name, typ, off, clen, ulen, flag in entries:
            w(f'{typ}  {clen:>10,} {ulen:>10,}  {name}')
        w('```')
        for name, typ, off, clen, ulen, flag in entries:
            if typ == 'z' or name.endswith('.pyz'):
                raw = b[overlay+off:overlay+off+clen]
                if flag: raw = zlib.decompress(raw)
                pyz = raw
                break
    except Exception as e:
        w(f'- CArchive 解析异常：{type(e).__name__}: {e}')
# CArchive 里的脚本条目（主程序 watermark_app 就在这里）
texts = set()
script_text = ''
if pos >= 0:
    for name, typ, off, clen, ulen, flag in entries:
        if typ in ('s', 'm', 'M'):
            raw = b[overlay+off:overlay+off+clen]
            if flag:
                try: raw = zlib.decompress(raw)
                except Exception: continue
            if name == 'watermark_app':
                open('主脚本字节码.bin','wb').write(raw)
            t = raw.decode('utf-8', 'ignore')
            script_text += t
            for m in re.findall(r'[\u4e00-\u9fff]{2,}', t): texts.add(m)
if pyz:
    w()
    w(f'- PYZ 大小：{len(pyz):,} B，头 `{pyz[:8]}`')
    try:
        toff = struct.unpack('!I', pyz[8:12])[0]
        toc = marshal.loads(pyz[toff:])
        items = toc.items() if isinstance(toc, dict) else toc
        w(f'- PYZ 模块数：**{len(toc)}**')
        w()
        w('```')
        for it in items:
            k = it[0] if isinstance(it, (tuple, list)) else it
            w(str(k))
        w('```')
        hits = {}
        for it in items:
            try:
                k, v = it[0], it[1]
                typ, off, ln = v
                raw = zlib.decompress(pyz[off:off+ln])
                t = raw.decode('utf-8', 'ignore')
                for m in re.findall(r'[\u4e00-\u9fff]{2,}', t): texts.add(m)
            except Exception: pass
    except Exception as e:
        w(f'- PYZ TOC 解析异常：{type(e).__name__}: {e}')
# 全文件可见字符串里也搜一遍（未压缩部分）
for m in re.findall(r'[\u4e00-\u9fff]{2,}', b.decode('utf-8','ignore')): texts.add(m)
KW = ['批量照片水印','打卡相机风格','时间地点经纬度备注可改','批量自动处理','添加图片','添加文件夹',
      '移除选中','水印内容','可增删行','字段名','冒号','内容都可改','时间','地点','经纬度','备注','站址',
      '添加一行','样式','字号','越大越醒目','水印底色','越深越遮光','水印位置','预览里直接拖动',
      '显示右下角','今日水印','标识','批量与输出','输出目录','保留原文件名','已存在自动跳过','格式',
      '质量','批量添加水印','停止','拖拽导入','就绪','导入图片后显示预览','实时更新']
hit, miss = [], []
for k in KW:
    (hit if any(k in t or t in k for t in texts) else miss).append(k)
w()
w('## 界面文本对照（原版 exe 内字节码字符串 vs 新源码界面元素）')
w()
w(f'- 命中 **{len(hit)}/{len(KW)}**：' + '、'.join(hit))
w()
w('- 其中在主脚本字节码里直接出现的：' + '、'.join([k for k in KW if k in script_text]) if any(k in script_text for k in KW) else '- 主脚本字节码里未直接出现关键词（可能字符串被拆分或编码）')
w(f'- 未检出 **{len(miss)}/{len(KW)}**：' + '、'.join(miss))
w('- 注：字符串可能被拆分/拼接或压缩在其它编码路径，"未检出"不等于"原版没有"，仅作线索。')
w()
w('## 检出的中文片段（去重，最多 200 条）')
w()
w('```')
for t in sorted(texts)[:200]: w(t)
w('```')
open('原版对照报告.md','w',encoding='utf-8').write('\n'.join(out)+'\n')
print('\n'.join(out[:40]))
