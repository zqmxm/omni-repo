package main

// v3.2.7 审查修复的回归测试。

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestParseRuleColumnsSkipsWhitespaceOnlyTo(t *testing.T) {
	// 从 Excel 粘贴时右框空单元格可能带空格，不能当成有效替换值（等同删内容）
	got := parseRuleColumns("AAAA\r\nBBBB\r\nCCCC\r\n", "  1111 \r\n   \r\n2222\r\n")
	if len(got) != 2 || got[0] != (Pair{From: "AAAA", To: "  1111 "}) ||
		got[1] != (Pair{From: "CCCC", To: "2222"}) {
		t.Fatalf("纯空格替换值应跳过，非纯空格保留原样：%+v", got)
	}
}

func TestCleanPairsConsistent(t *testing.T) {
	in := []Pair{
		{From: " AAAA ", To: "1111"},
		{From: "BBBB", To: "   "}, // 纯空格替换值会被 validateReq 丢弃？此处 cleanPairs 只丢空串
		{From: "CCCC", To: "CCCC"},
		{From: " DDDD ", To: "2222"},
	}
	got := cleanPairs(in, true)
	// cleanPairs 只丢空串/替换成自己；纯空格由 GUI 入口 parseRuleColumns 拦截
	if len(got) != 3 || got[0].From != "AAAA" || got[2].From != "DDDD" || !got[0].IgnoreCase {
		t.Fatalf("cleanPairs 规范化不对：%+v", got)
	}
}

func TestNormalizeSaveAsDirShortSourceName(t *testing.T) {
	// 源目录名很短时，子串匹配会把 Backup 误判成「带源名」，改成 Xackup
	base := t.TempDir()
	src := filepath.Join(base, "A")
	if err := os.MkdirAll(src, 0755); err != nil {
		t.Fatal(err)
	}
	pairs := []Pair{{From: "B", To: "X"}}
	out := normalizeSaveAsDir(src, filepath.Join(base, "Backup"), pairs)
	if filepath.Base(out) != "A" {
		t.Fatalf("用户指定 Backup 时不应改名为 Xackup，实际 %q", out)
	}
}

func TestHasNonBodyStories(t *testing.T) {
	// 只有正文分片 → 可安全替换
	bodyOnly := &docInfo{
		ccpText: 10,
		pieces:  []docPiece{{cpStart: 0, cpEnd: 10}},
	}
	if hasNonBodyStories(bodyOnly) {
		t.Fatal("纯正文文档不应判定为含非正文内容")
	}

	// 页眉页脚分片在 ccpText 之后 → 必须拒绝，否则会丢内容
	withHeader := &docInfo{
		ccpText: 10,
		pieces: []docPiece{
			{cpStart: 0, cpEnd: 10},
			{cpStart: 10, cpEnd: 20},
		},
	}
	if !hasNonBodyStories(withHeader) {
		t.Fatal("含页眉页脚分片的文档应判定为含非正文内容")
	}

	// 跨边界的分片同样要拒绝
	crossing := &docInfo{
		ccpText: 10,
		pieces:  []docPiece{{cpStart: 0, cpEnd: 30}},
	}
	if !hasNonBodyStories(crossing) {
		t.Fatal("跨正文边界的分片应判定为含非正文内容")
	}
}

func TestSamePathPlatformBehavior(t *testing.T) {
	// Windows 下大小写不敏感；其他平台区分大小写
	parent := t.TempDir()
	a, b := filepath.Join(parent, "AAA"), filepath.Join(parent, "aaa")
	got := samePath(a, b)
	if runtime.GOOS == "windows" && !got {
		t.Fatal("Windows 下应视为同一路径")
	}
	if runtime.GOOS != "windows" && got {
		t.Fatal("非 Windows 下不应视为同一路径")
	}
}

func TestSaveAsOverwriteBackupUndo(t *testing.T) {
	// 端到端：另存覆盖已有文件时，撤销必须还原旧文件内容
	dir := t.TempDir()
	srcDir := filepath.Join(dir, "src")
	outDir := filepath.Join(dir, "out")
	if err := os.MkdirAll(srcDir, 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(outDir, 0755); err != nil {
		t.Fatal(err)
	}
	src := filepath.Join(srcDir, "确认单.docx")
	makeZip(t, src, map[string]string{
		"word/document.xml": `<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>AAAA 内容</w:t></w:r></w:p></w:body></w:document>`,
	})
	target := filepath.Join(outDir, "确认单.docx")
	oldContent := "这是用户原有的重要文件，不能被永久删除"
	if err := os.WriteFile(target, []byte(oldContent), 0644); err != nil {
		t.Fatal(err)
	}

	state := filepath.Join(dir, "undo.json")
	req := ReplaceReq{
		Dir:            srcDir,
		Pairs:          []Pair{{From: "AAAA", To: "1111"}},
		ReplaceContent: true,
		SaveAs:         outDir,
		Overwrite:      true,
		StatePath:      state,
	}
	if st := ExecuteEx(req, func(Item) {}); st.Failed > 0 {
		t.Fatalf("另存失败：%+v", st)
	}
	data, err := os.ReadFile(target)
	if err != nil || string(data) == oldContent {
		t.Fatalf("另存应覆盖目标：%q err=%v", data, err)
	}

	res, _, err := UndoLast(state)
	if err != nil {
		t.Fatalf("撤销失败：%v", err)
	}
	data, err = os.ReadFile(target)
	if err != nil {
		t.Fatalf("撤销后目标文件应存在：%v", err)
	}
	if string(data) != oldContent {
		t.Fatalf("撤销后应还原被覆盖的旧文件，得到 %q", data)
	}
	ok := false
	for _, r := range res {
		if r.OK && strings.Contains(r.Message, "还原") {
			ok = true
		}
	}
	if !ok {
		t.Fatalf("撤销结果应提示已还原旧文件：%+v", res)
	}
}
