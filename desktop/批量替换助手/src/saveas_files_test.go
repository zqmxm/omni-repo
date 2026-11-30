package main

// v3.3.1：拖入文件夹才输出文件夹；只拖入文件时结果必须平铺，
// 不能凭空多造一层输出目录。

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestNormalizeSaveAsDirForFilesNoSaveAsBox(t *testing.T) {
	src := filepath.Join(t.TempDir(), "BBBBAAAA")
	got := normalizeSaveAsDirForFiles(src, "")
	want := filepath.Dir(src)
	if got != want {
		t.Fatalf("未填另存目录时应直接用源文件所在文件夹的上一级：got %q want %q", got, want)
	}
}

func TestNormalizeSaveAsDirForFilesWithSaveAsBox(t *testing.T) {
	src := filepath.Join(t.TempDir(), "BBBBAAAA")
	custom := filepath.Join(t.TempDir(), "out")
	got := normalizeSaveAsDirForFiles(src, "  "+custom+"  ")
	if got != filepath.Clean(custom) {
		t.Fatalf("填了另存目录时应原样使用（不套子文件夹）：got %q want %q", got, custom)
	}
}

// 文件夹模式仍要按规则生成新文件夹，不能被 v3.3.1 改动影响。
func TestNormalizeSaveAsDirStillWrapsForFolderMode(t *testing.T) {
	base := t.TempDir()
	src := filepath.Join(base, "BBBBAAAA")
	if err := os.MkdirAll(src, 0755); err != nil {
		t.Fatal(err)
	}
	pairs := []Pair{{From: "AAAA", To: "1111"}, {From: "BBBB", To: "2222"}}
	got := normalizeSaveAsDir(src, base, pairs)
	want := filepath.Join(base, "22221111")
	if got != want {
		t.Fatalf("文件夹模式仍应输出按规则命名的新文件夹：got %q want %q", got, want)
	}
}

// 端到端：拖入单个文件 + 另存 → 结果文件直接出现在目标目录，没有子文件夹。
func TestFileDropSaveAsFlattensOutput(t *testing.T) {
	base := t.TempDir()
	srcDir := filepath.Join(base, "BBBBAAAA")
	if err := os.MkdirAll(srcDir, 0755); err != nil {
		t.Fatal(err)
	}
	src := filepath.Join(srcDir, "AAAA-单项工程送审资料确认单.xlsx")
	v322MakeXlsx(t, src, `<c r="B2" t="inlineStr"><is><t>AAAA</t></is></c>`)

	saveAs := normalizeSaveAsDirForFiles(srcDir, "")
	req := ReplaceReq{
		Dir:            srcDir,
		OnlyFiles:      []string{src},
		Recursive:      true,
		ReplaceContent: true,
		RenameFiles:    true,
		Numbers:        true,
		Pairs:          []Pair{{From: "AAAA", To: "1111"}, {From: "BBBB", To: "2222"}},
		SaveAs:         saveAs,
	}
	stats := ExecuteEx(req, func(Item) {})
	if stats.Done != 1 || stats.Failed != 0 {
		t.Fatalf("执行结果异常：%+v", stats)
	}

	out := filepath.Join(saveAs, "1111-单项工程送审资料确认单.xlsx")
	if _, err := os.Stat(out); err != nil {
		t.Fatalf("结果文件应平铺在目标目录：%s (%v)", out, err)
	}
	entries, err := os.ReadDir(saveAs)
	if err != nil {
		t.Fatal(err)
	}
	for _, e := range entries {
		if e.IsDir() && strings.Contains(e.Name(), "2222") {
			t.Fatalf("只拖入文件时不应再生成输出文件夹，实际看到：%s", e.Name())
		}
	}
}
