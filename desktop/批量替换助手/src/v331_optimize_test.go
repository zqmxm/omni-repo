package main

// v331_optimize_test.go —— 针对 v3.3.1 本次修复新增的回归测试。
// 全部为纯逻辑 / 临时文件用例，不依赖 Windows GUI，也不依赖外部样本。

import (
	"encoding/xml"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func assertWellFormed(t *testing.T, s string) {
	t.Helper()
	dec := xml.NewDecoder(strings.NewReader(s))
	for {
		_, err := dec.Token()
		if err == nil {
			continue
		}
		if err.Error() == "EOF" {
			return
		}
		t.Fatalf("生成的 XML 不合法: %v\n%s", err, s)
	}
}

// 损坏的 CLX 不应 panic，必须返回可读错误。
func TestParseCLXRejectsCorruptData(t *testing.T) {
	cases := [][]byte{
		{0x02, 0xFF, 0xFF, 0xFF, 0xFF},                     // lcb 巨大
		{0x02, 0x01, 0x00, 0x00, 0x00},                     // lcb < 16
		{0x01, 0xFF, 0xFF},                                 // RgPrc cb 为负 → 旧实现死循环
		{0x01, 0x10, 0x00},                                 // cb 越界
		{0x02, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00}, // PCD 数组截断
	}
	for i, c := range cases {
		func() {
			defer func() {
				if r := recover(); r != nil {
					t.Fatalf("用例 %d 触发 panic: %v", i, r)
				}
			}()
			if _, err := parseCLX(c); err == nil {
				t.Fatalf("用例 %d 应返回错误，却成功了", i)
			}
		}()
	}
}

func TestLeHelpersAreBoundsSafe(t *testing.T) {
	if got := le16([]byte{0x01}, 0); got != 0 {
		t.Fatalf("le16 越界应返回 0，得到 %d", got)
	}
	if got := le32([]byte{0x01, 0x02}, 0); got != 0 {
		t.Fatalf("le32 越界应返回 0，得到 %d", got)
	}
	if got := le16([]byte{0xEC, 0xA5}, 0); got != 0xA5EC {
		t.Fatalf("le16 正常读取错误: %X", got)
	}
}

func TestIsNumericCellAttrsQuotes(t *testing.T) {
	cases := []struct {
		attrs string
		want  bool
	}{
		{` r="A1" s="3"`, true},
		{` r="A1" t="n"`, true},
		{` r="A1" t='n'`, true},
		{` r="A1" t="s"`, false},  // 共享字符串索引
		{` r="A1" t='s'`, false},  // 旧实现会误判成 true
		{` r="A1" t="str"`, false},
		{` r="A1" t="inlineStr"`, false},
	}
	for _, c := range cases {
		if got := isNumericCellAttrs(c.attrs); got != c.want {
			t.Errorf("isNumericCellAttrs(%q) = %v, want %v", c.attrs, got, c.want)
		}
	}
}

// 链式规则在数值单元格上应与 applyPairs 一致。
func TestNumericCellChainedPairs(t *testing.T) {
	pairs := []Pair{{From: "1111", To: "2222"}, {From: "2222", To: "3333"}}
	cell, hits, ok := transformNumericCell(` r="A1"`, `<v>1111</v>`, pairs)
	if !ok || hits != 2 {
		t.Fatalf("应链式命中 2 次: ok=%v hits=%d", ok, hits)
	}
	if !strings.Contains(cell, `<v>3333</v>`) {
		t.Fatalf("链式最终结果错误: %s", cell)
	}
	assertWellFormed(t, `<worksheet>`+cell+`</worksheet>`)
}

// 精确等于：1111 不能误伤 11110。
func TestNumericCellExactMatchOnly(t *testing.T) {
	pairs := []Pair{{From: "1111", To: "XXXX"}}
	if _, _, ok := transformNumericCell(` r="B3"`, `<v>11110</v>`, pairs); ok {
		t.Fatal("11110 不应被 1111 命中")
	}
}

// 替换值带首尾空格时必须写 xml:space，且标签要有前导空格。
func TestNumericCellToTextPreservesSpaces(t *testing.T) {
	pairs := []Pair{{From: "1111", To: "  张三  "}}
	cell, hits, ok := transformNumericCell(` r="E4" s="19"`, `<v>1111</v>`, pairs)
	if !ok || hits != 1 {
		t.Fatalf("应命中 1 次: ok=%v hits=%d", ok, hits)
	}
	if strings.Contains(cell, `<cr=`) {
		t.Fatalf("标签缺少前导空格，Excel 会触发自动修复: %s", cell)
	}
	if !strings.Contains(cell, `t="inlineStr"`) ||
		!strings.Contains(cell, `xml:space="preserve"`) ||
		!strings.Contains(cell, `  张三  `) {
		t.Fatalf("inlineStr / 空格保留不正确: %s", cell)
	}
	assertWellFormed(t, `<worksheet>`+cell+`</worksheet>`)
}

// 单引号 t='s' 是共享字符串索引，绝不能被当成数值替换。
func TestNumericCellSkipsSingleQuotedSharedIndex(t *testing.T) {
	pairs := []Pair{{From: "3", To: "张三"}}
	if _, _, ok := transformNumericCell(` r='A1' t='s'`, `<v>3</v>`, pairs); ok {
		t.Fatal("共享字符串索引被误改，整表引用会错乱")
	}
}

// 公式单元格一律跳过。
func TestNumericCellSkipsFormula(t *testing.T) {
	pairs := []Pair{{From: "1111", To: "XXXX"}}
	if _, _, ok := transformNumericCell(` r="A1"`, `<f>SUM(B1)</f><v>1111</v>`, pairs); ok {
		t.Fatal("公式单元格不应被改动")
	}
}

// 撤销清单损坏时不得被静默覆盖。
func TestUpsertUndoOpDoesNotOverwriteCorruptManifest(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "undo.json")
	bad := []byte(`{"version":2,"ops":[ 这不是合法 JSON`)
	if err := os.WriteFile(path, bad, 0644); err != nil {
		t.Fatal(err)
	}
	op := UndoOp{ID: "test-1", Dir: dir,
		Entries: []UndoEntry{{Kind: "inplace", Original: "a", Produced: "a", Backup: "b"}}}
	if err := upsertUndoOp(path, op); err == nil {
		t.Fatal("清单损坏时 upsertUndoOp 应返回错误")
	}
	after, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(after) != string(bad) {
		t.Fatal("损坏的旧清单被覆盖了，历史撤销记录会丢失")
	}
	if err := appendUndoOp(path, op); err == nil {
		t.Fatal("清单损坏时 appendUndoOp 也应返回错误")
	}
}

// 清单正常时仍可正常追加 / 幂等更新。
func TestUpsertUndoOpNormal(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "undo.json")
	op := UndoOp{ID: "op-1", Dir: dir,
		Entries: []UndoEntry{{Kind: "saveas", Original: "a", Produced: "b"}}}
	if err := upsertUndoOp(path, op); err != nil {
		t.Fatal(err)
	}
	op.Entries = append(op.Entries, UndoEntry{Kind: "saveas", Original: "c", Produced: "d"})
	if err := upsertUndoOp(path, op); err != nil {
		t.Fatal(err)
	}
	m, err := loadManifest(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(m.Ops) != 1 || len(m.Ops[0].Entries) != 2 {
		t.Fatalf("按 ID 幂等更新失败: %+v", m.Ops)
	}
}
