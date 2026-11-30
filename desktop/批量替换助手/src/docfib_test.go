package main

// v3.3.0：.doc 的 ccpText 偏移回归测试。
// 用 buildOleContainer 构造一个最小 Word Binary 文档，FIB 里把
// reserved1(0x44) 设成一个干扰值、ccpText 按 MS-DOC 规范放在 0x4C，
// 验证 extractText 与 replaceDocText 都读/写正确的偏移。

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"unicode/utf16"
)

// buildMinimalDoc 构造一个仅含正文的最小 .doc：
// WordDocument 流 = 512 字节 FIB 头 + UTF-16LE 正文；
// 0Table 流 = 一个 CLX 单分片，指向正文起始处。
// fibFlags 的 fWhichTblStm(bit9) 置 0 → 优先选 0Table。
func buildMinimalDoc(t *testing.T, text string) string {
	t.Helper()

	u := utf16.Encode([]rune(text))
	body := make([]byte, 0, len(u)*2)
	for _, ch := range u {
		body = append(body, byte(ch), byte(ch>>8))
	}

	// FIB 至少 512 字节
	wd := make([]byte, 512)
	binary.LittleEndian.PutUint16(wd[0:2], 0xA5EC) // wIdent
	binary.LittleEndian.PutUint16(wd[2:4], 0x00C1) // nFib = Word97
	// fWhichTblStm bit9 保持 0 → 0Table
	textStart := uint32(len(wd))
	binary.LittleEndian.PutUint32(wd[24:28], textStart)                 // fcMin
	binary.LittleEndian.PutUint32(wd[28:32], textStart+uint32(len(body))) // fcMac
	binary.LittleEndian.PutUint32(wd[0x40:0x44], textStart+uint32(len(body))) // cbMac
	// 0x44/0x48 是 reserved1/reserved2：填干扰值，确保代码没有误读这里
	binary.LittleEndian.PutUint32(wd[0x44:0x48], 0xDEADBEEF)
	binary.LittleEndian.PutUint32(wd[0x48:0x4C], 0x12345678)
	binary.LittleEndian.PutUint32(wd[0x4C:0x50], uint32(len(u))) // ccpText（真正的正文长度）

	// fcClx / lcbClx 在 fibRgFcLcb97[33] → 154 + 33*8
	clx := buildSinglePieceCLX(uint32(len(u)), textStart)
	clxOff := uint32(512)
	binary.LittleEndian.PutUint32(wd[154+33*8:154+33*8+4], clxOff)
	binary.LittleEndian.PutUint32(wd[154+33*8+4:154+33*8+8], uint32(len(clx)))

	tb := append(make([]byte, clxOff), clx...)

	wd = append(wd, body...)

	path := filepath.Join(t.TempDir(), "min.doc")
	out, err := buildOleContainer([]*oleEntry{
		{name: "WordDocument", data: wd},
		{name: "0Table", data: tb},
	})
	if err != nil {
		t.Fatalf("buildOleContainer: %v", err)
	}
	if err := os.WriteFile(path, out, 0644); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestDocCcpTextOffsetRead(t *testing.T) {
	path := buildMinimalDoc(t, "AAAA测试")
	info, err := parseDocInfo(path)
	if err != nil {
		t.Fatalf("parseDocInfo: %v", err)
	}
	if info.ccpText != 6 { // AAAA(4) + 测试(2) = 6 个 UTF-16 代码单元
		t.Fatalf("ccpText 应为 6（从 0x4C 读），实际 %d——疑似又读回 0x44", info.ccpText)
	}
	text, err := extractText(info)
	if err != nil {
		t.Fatalf("extractText: %v", err)
	}
	if text != "AAAA测试" {
		t.Fatalf("提取正文错误：%q", text)
	}
}

// v3.3.0：docProps 里相邻属性不得跨节点聚合（否则标题/作者串位）
func TestDocPropsNoCrossPropertyAggregate(t *testing.T) {
	core := `<cp:coreProperties xmlns:dc="x" xmlns:cp="y">` +
		`<dc:title>报告</dc:title><dc:creator>张三</dc:creator>` +
		`<cp:keywords>测试</cp:keywords></cp:coreProperties>`
	got, hits := replaceFlatNoAggregate(core, []Pair{{From: "张三", To: "李四"}}, rePropText)
	if hits != 1 {
		t.Fatalf("应命中 1 处，实际 %d", hits)
	}
	if !strings.Contains(got, "<dc:title>报告</dc:title>") ||
		!strings.Contains(got, ">李四</dc:creator>") ||
		!strings.Contains(got, "<cp:keywords>测试</cp:keywords>") {
		t.Fatalf("属性串位了：%s", got)
	}
	// 关键：标题不能被写进作者，作者属性不能被清空
	if strings.Contains(got, "报告李四") || strings.Contains(got, "<dc:creator></dc:creator>") {
		t.Fatalf("发生跨属性聚合：%s", got)
	}
}

// v3.3.0：单条超长共享字符串必须报错，不能写出损坏的 xls
func TestEncodeSSTRejectsOversizeString(t *testing.T) {
	long := strings.Repeat("长", 5000) // UTF-16 后 10000 字节 > 8224
	_, err := encodeSST([]sstString{{text: long}}, 1)
	if err == nil {
		t.Fatal("超长字符串应返回错误，而不是写出损坏的 BIFF 记录")
	}
}

// v3.3.0：拖入文件后手动改目录，过期白名单必须丢弃
func TestOnlyFilesUnder(t *testing.T) {
	dir := t.TempDir()
	inDir := filepath.Join(dir, "a.doc")
	subDir := filepath.Join(dir, "sub", "b.doc")
	other := filepath.Join(t.TempDir(), "c.doc")

	if got := onlyFilesUnder([]string{inDir, subDir}, dir); len(got) != 2 {
		t.Fatalf("同目录/子目录文件应保留：%v", got)
	}
	if got := onlyFilesUnder([]string{inDir, other}, dir); got != nil {
		t.Fatalf("含其他目录文件应整体丢弃：%v", got)
	}
}

// v3.3.0：多个源映射到同一产出名要自动去重，不能互相覆盖
func TestUniqueOutFile(t *testing.T) {
	used := map[string]bool{}
	a := uniqueOutFile(filepath.Join(t.TempDir(), "X.docx"), used)
	used[strings.ToLower(a)] = true
	b := uniqueOutFile(a, used)
	if a == b || !strings.Contains(b, "(1)") {
		t.Fatalf("重名产出应加 (1) 后缀：%q vs %q", a, b)
	}
}

func TestDocReplaceWritesCorrectCcpText(t *testing.T) {
	path := buildMinimalDoc(t, "AAAA测试")
	hits, err := replaceDocText(path, []Pair{{From: "AAAA", To: "BBBB"}})
	if err != nil {
		t.Fatalf("replaceDocText: %v", err)
	}
	if hits != 1 {
		t.Fatalf("应命中 1 处，实际 %d", hits)
	}
	info, err := parseDocInfo(path)
	if err != nil {
		t.Fatalf("替换后 parseDocInfo: %v", err)
	}
	text, err := extractText(info)
	if err != nil {
		t.Fatalf("替换后 extractText: %v", err)
	}
	if text != "BBBB测试" {
		t.Fatalf("替换后正文错误：%q", text)
	}
	// cbMac(0x40) 必须覆盖新追加的文本
	cbMac := binary.LittleEndian.Uint32(info.word[0x40:0x44])
	if int(cbMac) > len(info.word) || cbMac == 0 {
		t.Fatalf("cbMac 异常：%d（流长 %d）", cbMac, len(info.word))
	}
}
