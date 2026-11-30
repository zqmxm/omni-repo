package main

// v3.2.2：解释并修复用户截图里「有的替换了、有的没替换」——
// Word 里 1111 是 <w:t> 文本能替换；Excel 里 1111 是数值单元格 <v>，
// 旧版不处理，整表扫不到 → 文件被判「无改动」跳过。

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const v322SheetHead = `<?xml version="1.0" encoding="UTF-8"?>` +
	`<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>`

func v322MakeXlsx(t *testing.T, src, cells string) {
	t.Helper()
	makeZip(t, src, map[string]string{
		"xl/worksheets/sheet1.xml": v322SheetHead + cells + `</sheetData></worksheet>`,
	})
}

func v322SheetOut(t *testing.T, dst string) string {
	t.Helper()
	return readEntry(t, dst, "xl/worksheets/sheet1.xml")
}

func TestV322NumericCellToNumber(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	v322MakeXlsx(t, src, `<c r="B2" s="3"><v>1111</v></c>`)

	hits, err := ReplaceXlsxEx(src, dst, []Pair{{From: "1111", To: "2222"}}, true)
	if err != nil {
		t.Fatal(err)
	}
	if hits != 1 {
		t.Fatalf("应命中 1 处，实际 %d", hits)
	}
	out := v322SheetOut(t, dst)
	if !strings.Contains(out, `<v>2222</v>`) {
		t.Errorf("数值未被替换：%s", out)
	}
	if !strings.Contains(out, `s="3"`) || !strings.Contains(out, `r="B2"`) {
		t.Errorf("单元格样式/坐标丢失：%s", out)
	}
	if strings.Contains(out, "inlineStr") {
		t.Errorf("替换成数字却改成了文本类型：%s", out)
	}
}

func TestV322NumericCellToText(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	v322MakeXlsx(t, src, `<c r="B2" s="3"><v>1111</v></c>`)

	hits, err := ReplaceXlsxEx(src, dst, []Pair{{From: "1111", To: "aaaa"}}, true)
	if err != nil {
		t.Fatal(err)
	}
	if hits != 1 {
		t.Fatalf("应命中 1 处，实际 %d", hits)
	}
	out := v322SheetOut(t, dst)
	if !strings.Contains(out, `t="inlineStr"`) ||
		!strings.Contains(out, `<is><t>aaaa</t></is>`) {
		t.Errorf("数字→文字应转成内联字符串：%s", out)
	}
	if !strings.Contains(out, `s="3"`) || !strings.Contains(out, `r="B2"`) {
		t.Errorf("样式/坐标丢失：%s", out)
	}
	if strings.Contains(out, `<v>1111</v>`) {
		t.Errorf("旧值残留：%s", out)
	}
}

func TestV322NumericExactMatchOnly(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	// 1111 不能误伤 11110 / 12345 / 1111.5 / 共享字符串索引
	v322MakeXlsx(t, src,
		`<c r="A1"><v>1111</v></c><c r="A2"><v>11110</v></c>`+
			`<c r="A3"><v>12345</v></c><c r="A4"><v>1111.5</v></c><c r="A5" t="s"><v>0</v></c>`)

	hits, err := ReplaceXlsxEx(src, dst, []Pair{{From: "1111", To: "aaaa"}}, true)
	if err != nil {
		t.Fatal(err)
	}
	if hits != 1 {
		t.Fatalf("只应命中 1 个单元格，实际 %d", hits)
	}
	out := v322SheetOut(t, dst)
	if !strings.Contains(out, `<v>11110</v>`) || !strings.Contains(out, `<v>12345</v>`) ||
		!strings.Contains(out, `<v>1111.5</v>`) {
		t.Errorf("相邻数字被误伤：%s", out)
	}
	if !strings.Contains(out, `<c r="A5" t="s"><v>0</v></c>`) {
		t.Errorf("共享字符串索引单元格被破坏：%s", out)
	}
}

func TestV322FormulaCellNeverTouched(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	v322MakeXlsx(t, src, `<c r="C3"><f>SUM(A1:A2)</f><v>1111</v></c>`)

	hits, err := ReplaceXlsxEx(src, dst, []Pair{{From: "1111", To: "aaaa"}}, true)
	if err != nil {
		t.Fatal(err)
	}
	if hits != 0 {
		t.Fatalf("公式单元格不应命中，实际 %d", hits)
	}
	out := v322SheetOut(t, dst)
	if !strings.Contains(out, `<f>SUM(A1:A2)</f>`) || !strings.Contains(out, `<v>1111</v>`) {
		t.Errorf("公式或缓存值被改：%s", out)
	}
}

func TestV322SelfClosingCellDoesNotSwallowNext(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	// 手写扫描器不能把 <c r="A1"/> 和后面那个单元格吞成一段
	v322MakeXlsx(t, src, `<c r="A1"/><c r="A2"><v>1111</v></c><c r="A3" t="s"><v>7</v></c>`)

	hits, err := ReplaceXlsxEx(src, dst, []Pair{{From: "1111", To: "aaaa"}}, true)
	if err != nil {
		t.Fatal(err)
	}
	if hits != 1 {
		t.Fatalf("应命中 1 处，实际 %d", hits)
	}
	out := v322SheetOut(t, dst)
	for _, want := range []string{`<c r="A1"/>`, `<c r="A3" t="s"><v>7</v></c>`, `aaaa`} {
		if !strings.Contains(out, want) {
			t.Errorf("结构被破坏，缺少 %q：%s", want, out)
		}
	}
}

func TestV322DisabledKeepsOldBehavior(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "a.xlsx")
	dst := filepath.Join(dir, "b.xlsx")
	v322MakeXlsx(t, src, `<c r="B2"><v>1111</v></c>`)

	// 旧签名 ReplaceXlsx 与 numbers=false 都必须保持「不动数字单元格」
	hits, err := ReplaceXlsx(src, dst, []Pair{{From: "1111", To: "aaaa"}})
	if err != nil {
		t.Fatal(err)
	}
	if hits != 0 || !strings.Contains(v322SheetOut(t, dst), `<v>1111</v>`) {
		t.Errorf("取消勾选后仍被改动：hits=%d", hits)
	}

	dst2 := filepath.Join(dir, "c.xlsx")
	hits2, err := ReplaceXlsxEx(src, dst2, []Pair{{From: "1111", To: "aaaa"}}, false)
	if err != nil {
		t.Fatal(err)
	}
	if hits2 != 0 || !strings.Contains(v322SheetOut(t, dst2), `<v>1111</v>`) {
		t.Errorf("numbers=false 仍被改动：hits=%d", hits2)
	}
}

func TestV322MixedDocxAndXlsxBothReplaced(t *testing.T) {
	// 用户截图的真实场景：同一次运行里 docx 是文本（能替换），
	// xlsx 是数字单元格（旧版漏掉）。这版两边都要成功。
	root := t.TempDir()
	srcDir := filepath.Join(root, "BBBBAAAA")
	outDir := filepath.Join(root, "输出")
	if err := os.MkdirAll(srcDir, 0o755); err != nil {
		t.Fatal(err)
	}

	writeDocx320(t, filepath.Join(srcDir, "AAAA-竣工技术资料.docx"), "编号 1111 完工")
	v322MakeXlsx(t, filepath.Join(srcDir, "AAAA-送审确认单.xlsx"), `<c r="B2"><v>1111</v></c>`)

	req := ReplaceReq{
		Dir:            srcDir,
		SaveAs:         outDir,
		Pairs:          []Pair{{From: "1111", To: "aaaa"}},
		Recursive:      true,
		ReplaceContent: true,
		RenameFiles:    true,
		Numbers:        true,
		StatePath:      filepath.Join(root, "undo322.json"),
	}
	st := ExecuteEx(req, func(Item) {})
	if st.Failed != 0 || st.Done != 2 {
		t.Fatalf("两个文件都应成功：%+v", st)
	}

	docxOut := filepath.Join(outDir, "AAAA-竣工技术资料.docx")
	docXML := readEntry(t, docxOut, "word/document.xml")
	if !strings.Contains(docXML, "aaaa") {
		t.Errorf("docx 文本没替换：%s", docXML)
	}
	xlsxOut := filepath.Join(outDir, "AAAA-送审确认单.xlsx")
	sheet := readEntry(t, xlsxOut, "xl/worksheets/sheet1.xml")
	if !strings.Contains(sheet, "aaaa") || strings.Contains(sheet, `<v>1111</v>`) {
		t.Errorf("xlsx 数字单元格没替换：%s", sheet)
	}
}

func TestV322NoMatchHintForSpreadsheet(t *testing.T) {
	req := ReplaceReq{Pairs: []Pair{{From: "1111", To: "aaaa"}}, Numbers: false}
	msg := noMatchMessage("C:\\桌面\\AAAA-送审确认单.xlsx", req, "没有找到匹配内容")
	if !strings.Contains(msg, "替换表格里的数字") {
		t.Errorf("未给出可操作提示：%s", msg)
	}
	msg2 := noMatchMessage("C:\\桌面\\AAAA-竣工技术资料.docx", req, "没有找到匹配内容")
	if strings.Contains(msg2, "替换表格里的数字") {
		t.Errorf("Word 文档不该提示表格数字：%s", msg2)
	}
}
