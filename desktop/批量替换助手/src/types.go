package main

// types.go —— 批量替换助手的公共数据结构（纯逻辑，无 Windows 依赖）

import (
	"fmt"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
)

// Pair 一组替换规则：把 From 全部替换成 To
type Pair struct {
	From string `json:"from"`
	To   string `json:"to"`

	// IgnoreCase 由 ReplaceReq.IgnoreCase 统一注入，不对外暴露。
	// 单独调用 Pair 时默认 false，保持历史行为完全一致。
	IgnoreCase bool `json:"-"`
}

// ReplaceReq 一次执行请求
type ReplaceReq struct {
	Dir            string `json:"dir"`
	Pairs          []Pair `json:"pairs"`
	Recursive      bool   `json:"recursive"`
	ReplaceContent bool   `json:"replaceContent"`
	RenameFiles    bool   `json:"renameFiles"`

	// v3.2.2：是否替换 Excel 数值单元格（默认开，界面可取消）。
	Numbers bool `json:"numbers,omitempty"`

	// 新增：所有规则统一忽略英文大小写（默认关，严格匹配）。
	IgnoreCase bool `json:"ignoreCase,omitempty"`

	// v3.2.0：GUI 拖入文件时只处理这些文件；为空表示处理整个文件夹。
	// CLI 不设置该字段，行为完全不变。
	OnlyFiles []string `json:"onlyFiles,omitempty"`

	// SaveAs 非空表示「另存」：结果写到该目录，源文件完全不动。
	// 为空表示「原地替换」（默认，即不勾选另存时在原文件上改）。
	SaveAs string `json:"saveAs,omitempty"`

	// DryRun 只预览会改动哪些文件，不写入、不生成撤销记录。
	DryRun bool `json:"dryRun,omitempty"`

	// Overwrite 允许另存时覆盖目标目录里已存在的同名文件（默认跳过不覆盖）。
	Overwrite bool `json:"overwrite,omitempty"`

	// StatePath 指定撤销清单路径；为空则用程序同目录（或用户配置目录）的默认位置。
	// 命令行与测试可显式指定以便隔离。
	StatePath string `json:"statePath,omitempty"`
}

// Item 一个文件/一次改名的处理结果
type Item struct {
	Path     string `json:"path"`
	Kind     string `json:"kind"`   // docx | xlsx | legacy-doc | legacy-xls | rename | saveas | skip | error
	Status   string `json:"status"` // ok | skipped | failed
	Message  string `json:"message"`
	Hits     int    `json:"hits"`
	FromName string `json:"fromName,omitempty"`
	ToName   string `json:"toName,omitempty"`
	Output   string `json:"output,omitempty"`
}

// withIgnoreCase 把全局「忽略大小写」开关写入每一条规则。
// 下游所有替换函数只认 Pair.IgnoreCase，不必到处传参。
func withIgnoreCase(pairs []Pair, on bool) []Pair {
	out := make([]Pair, len(pairs))
	for i, p := range pairs {
		p.IgnoreCase = on
		out[i] = p
	}
	return out
}

// literalPattern 为字面量构造忽略大小写的正则；QuoteMeta 保证 . * ( ) 等按普通字符处理。
func literalPattern(from string) *regexp.Regexp {
	return regexp.MustCompile(`(?i)` + regexp.QuoteMeta(from))
}

// equalLiteral 判断两个字面量是否相等，大小写策略由 ignoreCase 决定。
func equalLiteral(a, b string, ignoreCase bool) bool {
	if ignoreCase {
		return strings.EqualFold(a, b)
	}
	return a == b
}

// containsLiteral 判断 s 中是否包含 from。
func containsLiteral(s, from string, ignoreCase bool) bool {
	if from == "" {
		return false
	}
	if !ignoreCase {
		return strings.Contains(s, from)
	}
	return literalPattern(from).MatchString(s)
}

// replaceLiteral 按字面量替换。忽略大小写时用 ReplaceAllStringFunc，
// 避免「替换为」里的 $1 被当成正则捕获组引用。
func replaceLiteral(s, from, to string, ignoreCase bool) (string, int) {
	if from == "" {
		return s, 0
	}
	if !ignoreCase {
		n := strings.Count(s, from)
		if n == 0 {
			return s, 0
		}
		return strings.ReplaceAll(s, from, to), n
	}
	re := literalPattern(from)
	locs := re.FindAllStringIndex(s, -1)
	if len(locs) == 0 {
		return s, 0
	}
	return re.ReplaceAllStringFunc(s, func(string) string { return to }), len(locs)
}

// applyPairs 按规则顺序依次替换（规则链式生效）
func applyPairs(s string, pairs []Pair) (string, int) {
	total := 0
	for _, p := range pairs {
		if p.From == "" || p.From == p.To {
			continue // 空规则 / 替换成自己：不产生任何字节改动
		}
		ns, n := replaceLiteral(s, p.From, p.To, p.IgnoreCase)
		s, total = ns, total+n
	}
	return s, total
}

// v3.1.9：文档正文里的日期/编号常被 Word/WPS 写成「2026 年 08 月 15 日」
// 这种带空格的形式，或被拆进多个 run；用户填规则时却写成「2026年08月15日」。
// 精确匹配会整个漏掉，所以正文专用一个「忽略空白差异」的兜底通道。
//
//  1. 每条规则先做原来的精确替换（文件名/文件夹名行为完全不变）
//  2. 精确一次都没命中时，才用宽松正则再试：把规则原文的空白剥掉，
//     在每个非空白字符之间允许任意空白（半角/全角/不换行/零宽空格）
//  3. 用 ReplaceAllStringFunc，避免「替换为」里的 $ 被当成捕获组引用
//
// 只用于文档内容；文件名、文件夹名仍走 applyPairs 精确匹配。
var reWhitespace = regexp.MustCompile(`[\s\x{3000}\x{a0}\x{200b}]+`)

func loosePattern(from string, ignoreCase bool) *regexp.Regexp {
	rs := []rune(reWhitespace.ReplaceAllString(from, ""))
	if len(rs) == 0 {
		return nil
	}
	var b strings.Builder
	if ignoreCase {
		b.WriteString(`(?i)`)
	}
	for i, r := range rs {
		if i > 0 {
			b.WriteString(`[\s\x{3000}\x{a0}\x{200b}]*`)
		}
		b.WriteString(regexp.QuoteMeta(string(r)))
	}
	return regexp.MustCompile(b.String())
}

func applyPairsText(s string, pairs []Pair) (string, int) {
	total := 0
	for _, p := range pairs {
		if p.From == "" || p.From == p.To {
			continue
		}
		// 1) 精确优先（大小写策略随全局开关）
		if ns, n := replaceLiteral(s, p.From, p.To, p.IgnoreCase); n > 0 {
			s, total = ns, total+n
			continue
		}
		// 2) 空白不敏感兜底
		re := loosePattern(p.From, p.IgnoreCase)
		if re == nil {
			continue
		}
		locs := re.FindAllStringIndex(s, -1)
		if len(locs) == 0 {
			continue
		}
		s = re.ReplaceAllStringFunc(s, func(string) string { return p.To })
		total += len(locs)
	}
	return s, total
}

// parseRuleLines 解析多行规则框：每行一条「原内容=替换为」。
// 空行、# / // 注释行忽略；「替换为」含 = 时按第一个 = 拆分，右侧原样保留（包括空格）。
// 返回 (规则, 格式不对的行数)，便于界面提示用户哪几行没生效。
func parseRuleLines(s string) ([]Pair, int) {
	pairs := make([]Pair, 0, 8)
	invalid := 0
	for _, line := range strings.Split(strings.ReplaceAll(s, "\r\n", "\n"), "\n") {
		line = strings.TrimSuffix(line, "\r")
		trimmed := strings.TrimSpace(line)
		if trimmed == "" || strings.HasPrefix(trimmed, "#") || strings.HasPrefix(trimmed, "//") {
			continue
		}
		i := strings.Index(line, "=")
		if i < 1 {
			invalid++
			continue
		}
		from := strings.TrimSpace(line[:i])
		// 「替换为」右侧原样保留，包括有意保留的前后空格
		to := line[i+1:]
		if from == "" || to == "" {
			invalid++
			continue
		}
		pairs = append(pairs, Pair{From: from, To: to})
	}
	return pairs, invalid
}

// parseRuleColumns 解析 GUI 的两个多行规则框：
// 左框每行一条「原内容」，右框同一行是「被替换内容」，按行号一一对应。
// 这样可以分别整段粘贴两列（例如从 Excel 复制两列），不必写 A=B 语法。
// 左框行 trim 后为空或以 # / // 开头会跳过；右框对应行原样保留（含前后空格）。
// 右框缺行或该行为空时静默跳过（与「替换为留空则不替换」一致，避免误删），
// 不报格式错误——左框默认有 5 条预置，用户只填其中几行是正常用法。
func parseRuleColumns(fromText, toText string) []Pair {
	fromLines := splitRuleLines(fromText)
	toLines := splitRuleLines(toText)
	pairs := make([]Pair, 0, len(fromLines))
	for i, line := range fromLines {
		from := strings.TrimSpace(line)
		if from == "" || strings.HasPrefix(from, "#") || strings.HasPrefix(from, "//") {
			continue
		}
		if i >= len(toLines) {
			continue
		}
		to := toLines[i] // 右框原样保留，不 TrimSpace
		// v3.2.7：从 Excel 复制的空单元格常带来纯空格，若当成有效替换值，
		// 会把命中内容替换成一串空格（等同删除），与「空则跳过」的承诺相悖。
		if strings.TrimSpace(to) == "" {
			continue
		}
		pairs = append(pairs, Pair{From: from, To: to})
	}
	return pairs
}

func splitRuleLines(s string) []string {
	parts := strings.Split(strings.ReplaceAll(s, "\r\n", "\n"), "\n")
	for i := range parts {
		parts[i] = strings.TrimSuffix(parts[i], "\r")
	}
	return parts
}

// cleanPairs 规范化规则：去空白、丢空规则/替换成自己，并注入大小写策略。
// CLI 算另存目录名、GUI 算规则条数都用它，保证各处对规则的理解完全一致。
func cleanPairs(in []Pair, ignoreCase bool) []Pair {
	out := make([]Pair, 0, len(in))
	for _, p := range in {
		p.From = strings.TrimSpace(p.From)
		if p.From == "" || p.To == "" || p.From == p.To {
			continue
		}
		p.IgnoreCase = ignoreCase
		out = append(out, p)
	}
	return out
}

// validateReq 校验请求，返回中文错误说明
func validateReq(req *ReplaceReq) error {
	dir := strings.TrimSpace(req.Dir)
	if dir == "" {
		return fmt.Errorf("请先填写文件夹路径")
	}
	absDir, err := filepath.Abs(dir)
	if err != nil {
		return fmt.Errorf("文件夹路径无法识别：%w", err)
	}
	req.Dir = absDir

	if !req.ReplaceContent && !req.RenameFiles {
		return fmt.Errorf("请至少选择「替换文档内容」或「替换文件名」中的一项")
	}

	if s := strings.TrimSpace(req.SaveAs); s != "" {
		absSave, err := filepath.Abs(s)
		if err != nil {
			return fmt.Errorf("另存目录路径无法识别：%w", err)
		}
		if samePath(absSave, absDir) {
			return fmt.Errorf("另存目录不能与源文件夹相同；不勾选另存即为在原文件上修改")
		}
		req.SaveAs = absSave
	} else {
		req.SaveAs = ""
	}

	clean := cleanPairs(req.Pairs, req.IgnoreCase)
	if len(clean) == 0 {
		return fmt.Errorf("请至少填写一组有效的替换规则（原内容不能为空，且与原内容不同）")
	}
	req.Pairs = clean
	return nil
}

// samePath 跨平台比较路径是否指向同一位置。
// Windows 文件系统大小写不敏感；Linux/macOS（默认）区分大小写，
// 一律 EqualFold 会误判 /data/A 与 /data/a 为同一目录，导致漏文件或误拒绝另存。
func samePath(a, b string) bool {
	a = filepath.Clean(a)
	b = filepath.Clean(b)
	if runtime.GOOS == "windows" {
		return strings.EqualFold(a, b)
	}
	return a == b
}

// kindOfFile 按扩展名判断文件类型
func kindOfFile(name string) string {
	switch strings.ToLower(filepath.Ext(name)) {
	case ".docx", ".docm", ".dotx", ".dotm":
		return "docx" // 基于 OOXML（ZIP）
	case ".xlsx", ".xlsm", ".xltx", ".xltm":
		return "xlsx" // 基于 OOXML（ZIP）
	case ".doc":
		return "legacy-doc" // OLE2 二进制
	case ".xls":
		return "legacy-xls" // OLE2 二进制
	default:
		return ""
	}
}
