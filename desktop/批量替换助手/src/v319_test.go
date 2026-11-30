package main

// v3.1.9 回归测试：
//  1. 正文里「2026 年 08 月 15 日」要能匹配规则「2026年08月15日」
//  2. 文件名/文件夹名的 applyPairs 仍保持精确匹配，不被宽松化
//  3. 段落里嵌文本框（触发降级）时，被拆成多个 run 的日期仍要能命中
//  4. 输出目录重名时改叫 (1)(2)…，不再叫 _新版

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestV319LooseWhitespaceInText(t *testing.T) {
	pairs := []Pair{{From: "2026年08月15日", To: "EEEE"}}
	cases := []string{
		"完工日期：2026年08月15日",              // 精确
		"完工日期：2026 年 08 月 15 日",         // 半角空格
		"完工日期：2026\u3000年08月15日",        // 全角空格
		"完工日期：2026\u00a0年08月15日",        // 不换行空格
		"完工日期：2 0 2 6 年 0 8 月 1 5 日", // 逐字拆开
	}
	for _, s := range cases {
		got, hits := applyPairsText(s, pairs)
		if hits != 1 || !strings.Contains(got, "EEEE") || strings.Contains(got, "2026") {
			t.Errorf("宽松匹配失败：输入 %q → %q, hits=%d", s, got, hits)
		}
	}
}

func TestV319ExactNamesUnchanged(t *testing.T) {
	pairs := []Pair{{From: "2026年08月15日", To: "EEEE"}}
	// applyPairs（文件名/文件夹名专用）仍应完全精确，带空格不命中
	got, hits := applyPairs("2026 年 08 月 15 日", pairs)
	if hits != 0 || got != "2026 年 08 月 15 日" {
		t.Fatalf("文件名替换被意外宽松化：%q hits=%d", got, hits)
	}
}

func TestV319ExactStillWinsInText(t *testing.T) {
	pairs := []Pair{{From: "AAAA", To: "1111"}}
	got, hits := applyPairsText("AAAA 和 A A A A", pairs)
	// 精确命中 1 次；宽松通道只在「精确一次都没命中」时才启用
	if hits != 1 || !strings.HasPrefix(got, "1111") {
		t.Fatalf("精确优先失效：%q hits=%d", got, hits)
	}
}

func TestV319ReplaceFlatCrossRunDate(t *testing.T) {
	// 段落里嵌了 txbxContent → replaceInContainer 降级到 replaceFlat。
	// 日期被拆成 7 个 run，旧实现逐节点替换一个都命中不了。
	body := `<w:r><w:t>完工日期：</w:t></w:r>` +
		`<w:r><w:t>2026</w:t></w:r>` +
		`<w:r><w:t xml:space="preserve"> 年 </w:t></w:r>` +
		`<w:r><w:t>08</w:t></w:r>` +
		`<w:r><w:t xml:space="preserve"> 月 </w:t></w:r>` +
		`<w:r><w:t>15</w:t></w:r>` +
		`<w:r><w:t xml:space="preserve"> 日</w:t></w:r>` +
		`<w:txbxContent><w:p><w:r><w:t>框内文字AAAA</w:t></w:r></w:p></w:txbxContent>`
	pairs := []Pair{{From: "2026年08月15日", To: "EEEE"}}
	got, hits := replaceInContainer(body, pairs, specWord.text)
	if hits != 1 {
		t.Fatalf("跨 run 日期未命中：hits=%d\n%s", hits, got)
	}
	if !strings.Contains(got, "EEEE") {
		t.Fatalf("结果里没有 EEEE：\n%s", got)
	}
	if !strings.Contains(got, "框内文字AAAA") {
		t.Fatalf("窗口聚合误吞了文本框内容（结构边界没生效）：\n%s", got)
	}
}

func TestV319NormalAggregationWithSpaces(t *testing.T) {
	// 不嵌子段落的正常聚合路径，也要能处理带空格日期
	body := `<w:r><w:t>完工日期：2026 年 08 月 15 日</w:t></w:r>`
	pairs := []Pair{{From: "2026年08月15日", To: "EEEE"}}
	got, hits := replaceInContainer(body, pairs, specWord.text)
	if hits != 1 || !strings.Contains(got, "EEEE") {
		t.Fatalf("正常聚合路径未命中：hits=%d %s", hits, got)
	}
}

func TestV319UniqueOutDir(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "BBBBAAAA")
	if err := os.Mkdir(src, 0o755); err != nil {
		t.Fatal(err)
	}
	// 规则没命中文件夹名 → 不再叫 BBBBAAAA_新版，而是 BBBBAAAA(1)
	got := normalizeSaveAsDir(src, root, nil)
	if filepath.Base(got) != "BBBBAAAA(1)" {
		t.Fatalf("第一次输出目录应为 BBBBAAAA(1)，实际 %q", got)
	}
	if strings.Contains(got, "_新版") {
		t.Fatalf("仍出现 _新版：%q", got)
	}
	// 建出 (1) 后再跑 → (2)，绝不覆盖
	if err := os.Mkdir(got, 0o755); err != nil {
		t.Fatal(err)
	}
	got2 := normalizeSaveAsDir(src, root, nil)
	if filepath.Base(got2) != "BBBBAAAA(2)" {
		t.Fatalf("第二次输出目录应为 BBBBAAAA(2)，实际 %q", got2)
	}
}

func TestV319UniqueOutDirWhenRuleHits(t *testing.T) {
	root := t.TempDir()
	src := filepath.Join(root, "BBBBAAAA")
	if err := os.Mkdir(src, 0o755); err != nil {
		t.Fatal(err)
	}
	pairs := []Pair{{From: "AAAA", To: "1111"}, {From: "BBBB", To: "2222"}}
	got := normalizeSaveAsDir(src, root, pairs)
	if filepath.Base(got) != "22221111" {
		t.Fatalf("规则命中时应叫 22221111，实际 %q", got)
	}
	if err := os.Mkdir(got, 0o755); err != nil {
		t.Fatal(err)
	}
	got2 := normalizeSaveAsDir(src, root, pairs)
	if filepath.Base(got2) != "22221111(1)" {
		t.Fatalf("重名时应叫 22221111(1)，实际 %q", got2)
	}
}

func TestV319DollarInReplacementIsLiteral(t *testing.T) {
	// 「替换为」里带 $ 不能被正则当成捕获组引用
	got, hits := applyPairsText("完工日期：2026 年 08 月 15 日",
		[]Pair{{From: "2026年08月15日", To: "$1-EEE"}})
	if hits != 1 || !strings.Contains(got, "$1-EEE") {
		t.Fatalf("$ 被误当成捕获组：%q hits=%d", got, hits)
	}
}
