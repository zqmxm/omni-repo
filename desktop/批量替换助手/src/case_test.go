package main

// 新增能力回归：规则区多行粘贴 + 全局忽略大小写 + 数字占位符提示。

import (
	"encoding/xml"
	"path/filepath"
	"strings"
	"testing"
)

func TestIgnoreCaseExactPairs(t *testing.T) {
	base := []Pair{{From: "abc", To: "X"}}

	got, hits := applyPairs("ABC abc AbC", base)
	if got != "ABC X AbC" || hits != 1 {
		t.Fatalf("默认应严格区分大小写，得到 %q hits=%d", got, hits)
	}

	got, hits = applyPairs("ABC abc AbC", withIgnoreCase(base, true))
	if got != "X X X" || hits != 3 {
		t.Fatalf("忽略大小写应命中 3 处，得到 %q hits=%d", got, hits)
	}
}

func TestIgnoreCaseWithWhitespaceFallback(t *testing.T) {
	pairs := withIgnoreCase([]Pair{{From: "aaa", To: "Z"}}, true)
	// 没有精确命中时才走空白兜底（这是既有设计：精确优先）
	got, hits := applyPairsText("A A A", pairs)
	if got != "Z" || hits != 1 {
		t.Fatalf("空白兜底 + 忽略大小写结果不对：%q hits=%d", got, hits)
	}
}

func TestIgnoreCaseKeepsDollarLiteral(t *testing.T) {
	pairs := withIgnoreCase([]Pair{{From: "abc", To: "$1-价格"}}, true)
	got, hits := applyPairs("ABC", pairs)
	if got != "$1-价格" || hits != 1 {
		t.Fatalf("替换为里的 $ 不能被当成正则捕获组：%q hits=%d", got, hits)
	}
}

func TestParseRuleLines(t *testing.T) {
	text := "北京=上海\r\n# 注释\r\nA=B=C\r\n坏行\r\n=空左边\r\nX=\r\n"
	pairs, invalid := parseRuleLines(text)
	if invalid != 3 {
		t.Fatalf("应有 3 行格式错误，实际 %d", invalid)
	}
	if len(pairs) != 2 || pairs[0] != (Pair{From: "北京", To: "上海"}) ||
		pairs[1] != (Pair{From: "A", To: "B=C"}) {
		t.Fatalf("解析结果不对：%+v", pairs)
	}
}

func TestParseRuleColumns(t *testing.T) {
	from := "北京\r\n# 注释\r\nAAAA\r\nBBBB\r\nCCCC\r\n"
	to := "上海\r\n随便写\r\n1111\r\n  2222  \r\n" // 最后一行缺 CCCC
	pairs := parseRuleColumns(from, to)
	want := []Pair{
		{From: "北京", To: "上海"},
		{From: "AAAA", To: "1111"},
		{From: "BBBB", To: "  2222  "}, // 右框内容原样保留
	}
	if len(pairs) != len(want) {
		t.Fatalf("应有 %d 条规则，实际 %d：%+v", len(want), len(pairs), pairs)
	}
	for i := range want {
		if pairs[i] != want[i] {
			t.Fatalf("第 %d 条规则不对：got %+v want %+v", i+1, pairs[i], want[i])
		}
	}

	// 左框有内容但右框对应行为空：静默跳过，不把原内容删掉、也不刷警告
	pairs = parseRuleColumns("A\nB\nC\n", "X\n\nZ\n")
	if len(pairs) != 2 || pairs[0] != (Pair{From: "A", To: "X"}) ||
		pairs[1] != (Pair{From: "C", To: "Z"}) {
		t.Fatalf("右框空行处理不对：%+v", pairs)
	}
}

// 数字单元格替换为文字时，生成的 <c> 标签必须是合法 XML。
// 曾经因为 TrimSpace 把 attrs 开头的空格去掉，拼出 <cr="E4" ...>，
// Excel 打开时「自动修复」并把后面的表格内容整段丢掉。
func TestNumericCellToTextKeepsValidXML(t *testing.T) {
	pairs := []Pair{{From: "3333", To: "CCCC"}}
	cell, n, ok := transformNumericCell(` r="E4" s="19"`, `<v>3333</v>`, pairs)
	if !ok || n != 1 {
		t.Fatalf("应命中数值单元格：ok=%v n=%d cell=%q", ok, n, cell)
	}
	if strings.Contains(cell, "<cr=") || !strings.HasPrefix(cell, `<c r="E4" s="19" t="inlineStr">`) {
		t.Fatalf("<c> 标签拼接错误（Excel 会判定文件损坏）：%q", cell)
	}
	var parsed struct{ XMLName xml.Name }
	if err := xml.Unmarshal([]byte(cell), &parsed); err != nil {
		t.Fatalf("生成的单元格不是合法 XML：%v，cell=%q", err, cell)
	}
	if parsed.XMLName.Local != "c" {
		t.Fatalf("根节点应为 c，实际 %q", parsed.XMLName.Local)
	}

	// attrs 万一没有前导空格，也要补上
	cell, _, ok = transformNumericCell(`r="E5"`, `<v>3333</v>`, pairs)
	if !ok || !strings.HasPrefix(cell, `<c r="E5" t="inlineStr">`) {
		t.Fatalf("无前导空格的 attrs 拼接错误：%q", cell)
	}

	// 数字换成数字：保持原数值单元格形态
	cell, _, ok = transformNumericCell(` r="B4" s="3"`, `<v>2222</v>`, []Pair{{From: "2222", To: "4444"}})
	if !ok || cell != `<c r="B4" s="3"><v>4444</v></c>` {
		t.Fatalf("数值→数值的单元格改写不对：%q", cell)
	}
}

func TestNumericHintForWrongRule(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "确认单.xlsx")
	makeZip(t, src, map[string]string{
		"xl/worksheets/sheet1.xml": v322SheetHead +
			`<c r="B4"><v>2222</v></c><c r="E4"><v>3333</v></c>` +
			`</sheetData></worksheet>`,
	})

	hints := numericHintsIn(src)
	if len(hints) != 2 || !strings.Contains(strings.Join(hints, ","), "2222") ||
		!strings.Contains(strings.Join(hints, ","), "3333") {
		t.Fatalf("应列出表内真实数字：%v", hints)
	}

	// 用户在规则里填 1111，但表里只有 2222/3333 —— 日志要明确指出。
	req := ReplaceReq{
		Pairs:          []Pair{{From: "1111", To: "xxxx"}},
		Numbers:        true,
		RenameFiles:    true,
	}
	msg := noMatchMessage(src, req, "没有找到匹配内容")
	if !strings.Contains(msg, "2222") || !strings.Contains(msg, "3333") {
		t.Fatalf("提示里应带上真实数字：%s", msg)
	}
}
