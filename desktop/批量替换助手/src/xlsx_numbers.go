package main

// xlsx_numbers.go —— v3.2.2：让 Excel「数字单元格」也能被规则替换。
//
// 之前 xlsx.go 只处理共享字符串 / 内联字符串里的 <t> 文本，
// 而 WPS/Excel 把纯数字占位符（1111、2222、3333…）存成
//
//	<c r="B2" s="3"><v>1111</v></c>
//
// 没有 <t> 节点，于是在表格里永远扫不到；同样一批占位符在 Word 里是
// <w:t> 文本，能替换 —— 这就是「有的替换了、有的没替换」的根因。
//
// 设计原则（安全优先）：
//   - 只做【精确等于】匹配：规则 1111→aaaa 不会误伤 11110、12345 或金额 1111.5
//   - 跳过共享字符串(t="s")、内联字符串、布尔、错误、日期单元格 —— 它们由原有逻辑处理
//   - 跳过含 <f> 的公式单元格，绝不破坏公式
//   - 「替换为」仍是纯数字 → 直接改 <v>，单元格保持数值类型、样式 r/s 原样
//   - 「替换为」含文字   → 改写成 <c t="inlineStr"><is><t>…</t></is></c>，
//     保留 r / s / cm / vm 等样式属性，只把 t 换成 inlineStr
//   - 默认开启，但界面可取消（「替换表格里的数字」），CLI 用 --no-numbers 关闭

import (
	"archive/zip"
	"html"
	"io"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

// isSpreadsheetPath 供 noMatchMessage 判断「要不要提示数字单元格」。
func isSpreadsheetPath(name string) bool {
	switch strings.ToLower(filepath.Ext(name)) {
	case ".xlsx", ".xlsm", ".xltx", ".xltm", ".xls":
		return true
	}
	return false
}

var (
	// t 属性同时支持双引号与单引号（XML 允许单引号，部分生成器会写 t='s'）。
	reCellTypeAttr = regexp.MustCompile(`\s+t\s*=\s*(?:"[^"]*"|'[^']*')`)
	reCellTValue   = regexp.MustCompile(`(?i)(?:\s|^)t\s*=\s*(?:"([^"]*)"|'([^']*)')`)
	reCellV        = regexp.MustCompile(`(?s)<v>(.*?)</v>`)
	rePureNumber   = regexp.MustCompile(`^-?\d+(?:\.\d+)?$`)
)

// isNumericCellAttrs 判断 <c> 的属性是否属于「数值单元格」。
// t 缺失或 t=n 都是数值；其余类型一律不碰。
// 旧实现只认 t=" 双引号：遇到 t='s'（共享字符串索引）会因为没有 `t="`
// 而误判成数值单元格，把索引当成数字改掉，整张表引用错乱。
func isNumericCellAttrs(attrs string) bool {
	m := reCellTValue.FindStringSubmatch(attrs)
	if m == nil {
		return true
	}
	v := m[1]
	if v == "" {
		v = m[2]
	}
	return strings.EqualFold(strings.TrimSpace(v), "n")
}

// transformNumericCell 尝试把一个数值单元格按规则改写。
// 返回 (完整单元格字符串, 命中数, 是否改写)。
func transformNumericCell(attrs, body string, pairs []Pair) (string, int, bool) {
	if !isNumericCellAttrs(attrs) || strings.Contains(body, "<f") {
		return "", 0, false
	}
	vm := reCellV.FindStringSubmatch(body)
	if len(vm) < 2 {
		return "", 0, false
	}
	raw := vm[1]
	val := strings.TrimSpace(html.UnescapeString(raw))

	// 与 applyPairs 保持一致：规则按顺序【链式生效】。
	// 旧实现命中第一条规则就 return，导致 Word 里 1111→2222→3333 得到 3333，
	// 而 Excel 数值单元格只得到 2222，同一个文件里出现两种结果。
	curVal := val
	hits := 0
	for _, p := range pairs {
		if p.From == "" || !equalLiteral(p.From, curVal, p.IgnoreCase) {
			continue
		}
		curVal = p.To
		hits++
	}
	if hits == 0 || curVal == val {
		return "", 0, false
	}

	oldV := "<v>" + raw + "</v>"
	if rePureNumber.MatchString(curVal) {
		newBody := strings.Replace(body, oldV, "<v>"+html.EscapeString(curVal)+"</v>", 1)
		return "<c" + attrs + ">" + newBody + "</c>", hits, true
	}
	// 转成 inlineStr：用替换而非重建 body，保留单元格里除 <v> 外的其余字节。
	// xml:space 按需添加：普通值保持 <t>aaaa</t>（与既有行为一致），
	// 只有替换值首尾带空白时才加，避免 Excel 把「 张三 」trim 成「张三」，
	// 与 ooxml.go 的处理保持一致。
	tAttr := ""
	if curVal != strings.TrimSpace(curVal) {
		tAttr = ` xml:space="preserve"`
	}
	is := `<is><t` + tAttr + `>` + html.EscapeString(curVal) + `</t></is>`
	newBody := strings.Replace(body, oldV, is, 1)
	// 关键：attrs 以空格开头（如 ` r="E4" s="19"`）。
	// 这里绝不能 TrimSpace —— 拼上 "<c" 后会变成 `<cr="E4"`，
	// 这是非法 XML，Excel 打开时会自作主张「修复」，把后面的内容整段丢掉。
	newAttrs := reCellTypeAttr.ReplaceAllString(attrs, "")
	if newAttrs != "" && !strings.HasPrefix(newAttrs, " ") {
		newAttrs = " " + newAttrs // 保险：attrs 万一没带前导空格也补上
	}
	cell := "<c" + newAttrs + ` t="inlineStr">` + newBody + "</c>"
	return cell, hits, true
}

// transformSheetNumbers 扫描一张工作表的 XML，逐个处理数值单元格。
// 手写扫描而不是大正则：xlsx 里常有自闭合 <c r="A1"/>，
// 用非贪婪正则会跨界吞掉相邻单元格，这里按 <c …> … </c> 精确配对，
// 未命中的字节原样保留，绝不丢内容。
func transformSheetNumbers(s string, pairs []Pair) (string, int) {
	var out strings.Builder
	last := 0
	hits := 0
	i := 0
	for i < len(s) {
		rel := strings.Index(s[i:], "<c")
		if rel < 0 {
			break
		}
		start := i + rel
		// 必须是真正的 <c> 标签，别把 <col>、<customSheetViews>、<calcChain> 当成单元格
		if start+2 >= len(s) {
			break
		}
		c := s[start+2]
		if c != ' ' && c != '>' && c != '/' && c != '\r' && c != '\n' && c != '\t' {
			i = start + 2
			continue
		}
		gtRel := strings.IndexByte(s[start:], '>')
		if gtRel < 0 {
			break
		}
		tagEnd := start + gtRel + 1
		attrs := s[start+2 : start+gtRel]
		if strings.HasSuffix(strings.TrimSpace(attrs), "/") { // 自闭合单元格，无值
			i = tagEnd
			continue
		}
		closeRel := strings.Index(s[tagEnd:], "</c>")
		if closeRel < 0 {
			break
		}
		bodyEnd := tagEnd + closeRel
		body := s[tagEnd:bodyEnd]
		if cell, n, ok := transformNumericCell(attrs, body, pairs); ok && n > 0 {
			out.WriteString(s[last:start])
			out.WriteString(cell)
			last = bodyEnd + len("</c>")
			hits += n
		}
		i = bodyEnd + len("</c>")
	}
	if hits == 0 {
		return s, 0
	}
	out.WriteString(s[last:])
	return out.String(), hits
}

// reShortDigits 识别「像占位符」的数字：1~6 位纯数字，不含小数/负号。
// 只用于「没命中时给提示」，不参与任何实际替换。
var reShortDigits = regexp.MustCompile(`^\d{1,6}$`)

// collectNumericValues 用与 transformSheetNumbers 相同的手写扫描器收集数值单元格的值。
func collectNumericValues(s string) map[string]int {
	seen := make(map[string]int)
	i := 0
	for i < len(s) {
		rel := strings.Index(s[i:], "<c")
		if rel < 0 {
			break
		}
		start := i + rel
		if start+2 >= len(s) {
			break
		}
		c := s[start+2]
		if c != ' ' && c != '>' && c != '/' && c != '\r' && c != '\n' && c != '\t' {
			i = start + 2
			continue
		}
		gtRel := strings.IndexByte(s[start:], '>')
		if gtRel < 0 {
			break
		}
		tagEnd := start + gtRel + 1
		attrs := s[start+2 : start+gtRel]
		if strings.HasSuffix(strings.TrimSpace(attrs), "/") {
			i = tagEnd
			continue
		}
		closeRel := strings.Index(s[tagEnd:], "</c>")
		if closeRel < 0 {
			break
		}
		bodyEnd := tagEnd + closeRel
		body := s[tagEnd:bodyEnd]
		if isNumericCellAttrs(attrs) && !strings.Contains(body, "<f") {
			if vm := reCellV.FindStringSubmatch(body); len(vm) >= 2 {
				v := strings.TrimSpace(vm[1])
				if reShortDigits.MatchString(v) {
					seen[v]++
				}
			}
		}
		i = bodyEnd + len("</c>")
	}
	return seen
}

// numericHintsIn 读取 xlsx 里出现过的短数字，供「没有找到匹配内容」时给出可操作提示。
// 只读、不改动文件；出错时静默返回 nil。
func numericHintsIn(path string) []string {
	if !strings.EqualFold(filepath.Ext(path), ".xlsx") &&
		!strings.EqualFold(filepath.Ext(path), ".xlsm") &&
		!strings.EqualFold(filepath.Ext(path), ".xltx") &&
		!strings.EqualFold(filepath.Ext(path), ".xltm") {
		return nil
	}
	r, err := zip.OpenReader(path)
	if err != nil {
		return nil
	}
	defer r.Close()

	seen := make(map[string]int)
	for _, f := range r.File {
		n := normalizeEntryName(f.Name)
		if !strings.HasPrefix(n, "xl/worksheets/") || !strings.HasSuffix(n, ".xml") {
			continue
		}
		rc, err := f.Open()
		if err != nil {
			continue
		}
		data, err := io.ReadAll(rc)
		rc.Close()
		if err != nil {
			continue
		}
		for v, cnt := range collectNumericValues(string(data)) {
			seen[v] += cnt
		}
	}
	type hint struct {
		value string
		count int
	}
	list := make([]hint, 0, len(seen))
	for v, cnt := range seen {
		list = append(list, hint{v, cnt})
	}
	sort.Slice(list, func(i, j int) bool {
		if list[i].count != list[j].count {
			return list[i].count > list[j].count
		}
		return list[i].value < list[j].value
	})
	if len(list) > 6 {
		list = list[:6]
	}
	out := make([]string, 0, len(list))
	for _, h := range list {
		out = append(out, h.value)
	}
	return out
}
