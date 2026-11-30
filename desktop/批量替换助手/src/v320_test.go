package main

// v3.2.0 拖入文件夹/文件到窗口的回归测试。
// Win32 侧（DragQueryFileW / 子类化转发）在 Linux 测不了，
// 但「拖入后该怎么决策」和「只处理拖入文件」是平台无关逻辑，全部覆盖。

import (
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"archive/zip"
)

func writeDocx320(t *testing.T, path, text string) {
	t.Helper()
	ct := (`<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">` +
		`<Default Extension="xml" ContentType="application/xml"/>` +
		`<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>`)
	rels := `<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>`
	doc := (`<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">` +
		`<w:body><w:p><w:r><w:t>` + text + `</w:t></w:r></w:p></w:body></w:document>`)
	f, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	zw := zip.NewWriter(f)
	for name, body := range map[string]string{
		"[Content_Types].xml": ct,
		"_rels/.rels":         rels,
		"word/document.xml":   doc,
	} {
		w, err := zw.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := w.Write([]byte(body)); err != nil {
			t.Fatal(err)
		}
	}
	if err := zw.Close(); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestV320PlanDropSingleFolder(t *testing.T) {
	dir := t.TempDir()
	sub := filepath.Join(dir, "BBBBAAAA")
	if err := os.Mkdir(sub, 0o755); err != nil {
		t.Fatal(err)
	}
	gotDir, only, ignored, note := planDrop([]string{sub})
	if gotDir != sub || len(only) != 0 || ignored != 0 {
		t.Fatalf("单文件夹：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
}

func TestV320PlanDropMultiFolderTakesFirst(t *testing.T) {
	root := t.TempDir()
	a := filepath.Join(root, "A")
	b := filepath.Join(root, "B")
	os.Mkdir(a, 0o755)
	os.Mkdir(b, 0o755)
	gotDir, only, ignored, note := planDrop([]string{a, b})
	if gotDir != a || len(only) != 0 || ignored != 1 || !strings.Contains(note, "只取第一个") {
		t.Fatalf("多文件夹：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
}

func TestV320PlanDropFolderWinsOverFiles(t *testing.T) {
	root := t.TempDir()
	sub := filepath.Join(root, "DIR")
	os.Mkdir(sub, 0o755)
	f := filepath.Join(root, "a.docx")
	os.WriteFile(f, []byte("x"), 0o644)
	gotDir, only, ignored, note := planDrop([]string{f, sub})
	if gotDir != sub || len(only) != 0 || ignored != 1 || !strings.Contains(note, "已忽略") {
		t.Fatalf("混合：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
}

func TestV320PlanDropSingleFile(t *testing.T) {
	root := t.TempDir()
	f := filepath.Join(root, "AAAA-竣工技术资料.docx")
	os.WriteFile(f, []byte("x"), 0o644)
	gotDir, only, ignored, note := planDrop([]string{f})
	if gotDir != root || len(only) != 1 || only[0] != f || ignored != 0 {
		t.Fatalf("单文件：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
	if !strings.Contains(note, "只处理这些") {
		t.Fatalf("说明没写清：%q", note)
	}
}

func TestV320PlanDropMultiFilesSameDir(t *testing.T) {
	root := t.TempDir()
	var fs []string
	for _, n := range []string{"a.docx", "b.xlsx", "c.docx"} {
		p := filepath.Join(root, n)
		os.WriteFile(p, []byte("x"), 0o644)
		fs = append(fs, p)
	}
	gotDir, only, ignored, _ := planDrop(fs)
	if gotDir != root || len(only) != 3 || ignored != 0 {
		t.Fatalf("同目录多文件：dir=%q only=%v ignored=%d", gotDir, only, ignored)
	}
}

func TestV320PlanDropFilesFromDifferentDirs(t *testing.T) {
	root := t.TempDir()
	d1 := filepath.Join(root, "d1")
	d2 := filepath.Join(root, "d2")
	os.Mkdir(d1, 0o755)
	os.Mkdir(d2, 0o755)
	f1 := filepath.Join(d1, "a.docx")
	f2 := filepath.Join(d2, "b.docx")
	os.WriteFile(f1, []byte("x"), 0o644)
	os.WriteFile(f2, []byte("x"), 0o644)
	gotDir, only, ignored, note := planDrop([]string{f1, f2})
	if gotDir != d1 || len(only) != 1 || ignored != 1 || !strings.Contains(note, "已忽略") {
		t.Fatalf("跨目录：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
}

func TestV320PlanDropMissingPaths(t *testing.T) {
	root := t.TempDir()
	missing := filepath.Join(root, "不存在.docx")
	gotDir, only, ignored, note := planDrop([]string{missing, ""})
	if gotDir != "" || len(only) != 0 || ignored < 1 || !strings.Contains(note, "没识别到") {
		t.Fatalf("全无效：dir=%q only=%v ignored=%d note=%q", gotDir, only, ignored, note)
	}
}

func TestV320OnlyFilesLimitsExecution(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "BBBBAAAA")
	out := filepath.Join(root, "输出")
	if err := os.Mkdir(src, 0o755); err != nil {
		t.Fatal(err)
	}
	names := []string{"AAAA-一.docx", "AAAA-二.docx", "AAAA-三.docx"}
	for _, n := range names {
		writeDocx320(t, filepath.Join(src, n), "AAAA 内容")
	}
	// 只「拖入」前两个
	only := []string{filepath.Join(src, names[0]), filepath.Join(src, names[1])}
	req := ReplaceReq{
		Dir:            src,
		SaveAs:         out,
		Pairs:          []Pair{{From: "AAAA", To: "1111"}},
		Recursive:      true,
		ReplaceContent: true,
		RenameFiles:    true,
		OnlyFiles:      only,
		StatePath:      filepath.Join(root, "undo320.json"),
	}
	done, failed := Execute(req, func(Item) {})
	if failed != 0 {
		t.Fatalf("有失败项 done=%d failed=%d", done, failed)
	}
	var got []string
	if entries, err := os.ReadDir(out); err == nil {
		for _, e := range entries {
			got = append(got, e.Name())
		}
	}
	sort.Strings(got)
	if len(got) != 2 {
		t.Fatalf("只应输出 2 个文件，实际 %d 个：%v", len(got), got)
	}
	for _, g := range got {
		if strings.Contains(g, "三") {
			t.Fatalf("没拖入的「三」被误处理了：%v", got)
		}
		if !strings.Contains(g, "1111") {
			t.Fatalf("文件名替换没生效：%v", got)
		}
	}
	// 源目录三个文件都还在（另存不改动源文件）
	for _, n := range names {
		if _, err := os.Stat(filepath.Join(src, n)); err != nil {
			t.Fatalf("源文件被动了：%s", n)
		}
	}
}

func TestV320EmptyOnlyFilesProcessesWholeDir(t *testing.T) {
	// OnlyFiles 为空 = 点「浏览…」/ 命令行，恢复整目录处理
	root := t.TempDir()
	src := filepath.Join(root, "BBBBAAAA")
	out := filepath.Join(root, "输出")
	os.Mkdir(src, 0o755)
	for _, n := range []string{"AAAA-一.docx", "AAAA-二.docx", "AAAA-三.docx"} {
		writeDocx320(t, filepath.Join(src, n), "AAAA 内容")
	}
	req := ReplaceReq{
		Dir:            src,
		SaveAs:         out,
		Pairs:          []Pair{{From: "AAAA", To: "1111"}},
		Recursive:      true,
		ReplaceContent: true,
		RenameFiles:    true,
		StatePath:      filepath.Join(root, "undo320b.json"),
	}
	_, failed := Execute(req, func(Item) {})
	if failed != 0 {
		t.Fatalf("failed=%d", failed)
	}
	entries, err := os.ReadDir(out)
	if err != nil || len(entries) != 3 {
		t.Fatalf("整目录应输出 3 个，实际 %v err=%v", entries, err)
	}
}
