package main

// ooxml.go —— 通用 OOXML 文本替换引擎（零第三方依赖）
//
// 设计要点：
//  1. 按"容器"聚合文本节点后替换，解决 Office 把一句话拆成多个 run 的问题
//  2. 只改写文本节点、保留其余原始 XML 字节，避免重新序列化破坏命名空间
//  3. 一套引擎支持多种 XML 方言：WordprocessingML、DrawingML、SpreadsheetML、SmartArt
//  4. 容器里若没有匹配内容，原样返回，不产生任何字节改动

import (
	"html"
	"regexp"
	"strings"
)

// textSpec 描述一种 XML 文本方言的容器与文本节点
type textSpec struct {
	container *regexp.Regexp // 容器（段落/单元格/字符串项），第 1 个捕获组是内容
	text      *regexp.Regexp // 文本节点：组2=开标签，组3=文本，组4=闭标签
	label     string         // 文本节点名称，用于 xml:space 处理
}

func newTextSpec(container, text, label string) textSpec {
	return textSpec{
		container: regexp.MustCompile(container),
		text:      regexp.MustCompile(text),
		label:     label,
	}
}

var (
	// WordprocessingML: <w:p><w:r><w:t>…</w:t></w:r></w:p>
	// 正文、表格、文本框(txbxContent)、页眉页脚、批注、脚注尾注都使用 w:p
	specWord = newTextSpec(
		`(?s)<w:p(?:\s[^>]*)?>(.*?)</w:p>`,
		`(?s)(<w:t(?:\s[^>]*)?>)(.*?)(</w:t>)`,
		"w:t",
	)

	// DrawingML: <a:p><a:r><a:t>…</a:t></a:r></a:p>
	// 图表标题/数据标签、形状文本框、主题中的文字
	specDrawing = newTextSpec(
		`(?s)<a:p(?:\s[^>]*)?>(.*?)</a:p>`,
		`(?s)(<a:t(?:\s[^>]*)?>)(.*?)(</a:t>)`,
		"a:t",
	)

	// SpreadsheetML 共享字符串: <si><t>…</t></si>
	specSheetSI = newTextSpec(
		`(?s)<si(?:\s[^>]*)?>(.*?)</si>`,
		`(?s)(<t(?:\s[^>]*)?>)(.*?)(</t>)`,
		"t",
	)

	// SpreadsheetML 内联字符串: <is><t>…</t></is>
	specSheetIS = newTextSpec(
		`(?s)<is(?:\s[^>]*)?>(.*?)</is>`,
		`(?s)(<t(?:\s[^>]*)?>)(.*?)(</t>)`,
		"t",
	)

	// SpreadsheetML 批注: <comment><text><t>…</t></text></comment>
	specSheetComment = newTextSpec(
		`(?s)<comment(?:\s[^>]*)?>(.*?)</comment>`,
		`(?s)(<t(?:\s[^>]*)?>)(.*?)(</t>)`,
		"t",
	)

	// SmartArt: <dgm:pt><dgm:t>…</dgm:t></dgm:pt>
	specDiagram = newTextSpec(
		`(?s)<dgm:pt(?:\s[^>]*)?>(.*?)</dgm:pt>`,
		`(?s)(<dgm:t(?:\s[^>]*)?>)(.*?)(</dgm:t>)`,
		"dgm:t",
	)

	// 文档属性: <dc:title>…</dc:title>、<cp:keywords>…</cp:keywords> 等
	// 这些元素各自独立，不需要段落聚合
	rePropText = regexp.MustCompile(`(?s)(<(?:dc|cp):[A-Za-z]+(?:\s[^>]*)?>)(.*?)(</(?:dc|cp):[A-Za-z]+>)`)
)

// transformSpec 按 spec 的容器结构聚合文本节点并替换
func transformSpec(content string, pairs []Pair, spec textSpec) (string, int) {
	total := 0
	var out strings.Builder
	last := 0
	for _, loc := range spec.container.FindAllStringSubmatchIndex(content, -1) {
		wholeStart, wholeEnd := loc[0], loc[1]
		bodyStart, bodyEnd := loc[2], loc[3]
		out.WriteString(content[last:wholeStart])
		body := content[bodyStart:bodyEnd]
		newBody, hits := replaceInContainer(body, pairs, spec.text)
		total += hits
		out.WriteString(content[wholeStart:bodyStart]) // 保留容器开标签
		out.WriteString(newBody)
		out.WriteString(content[bodyEnd:wholeEnd]) // 保留容器闭标签
		last = wholeEnd
	}
	out.WriteString(content[last:])
	return out.String(), total
}

// replaceInContainer 聚合容器内所有文本节点，替换后写回第一个节点、清空其余。
// 这样即使一句话被拆进多个 run，也能整句匹配；样式标签原样保留。
func replaceInContainer(body string, pairs []Pair, re *regexp.Regexp) (string, int) {
	// v3.1.6：段落里若还嵌着子段落（文本框 txbxContent / 形状文字 / SmartArt），
	// 形如 (.*?)</w:p> 的正则会提前在内层 </w:p> 收尾，把正文和框内文字聚到一起，
	// 替换后其余 run 被清空 → 格式归并、内容丢失。
	// 这时降级为逐节点替换：不聚合、不清空其余 run，宁可跨 run 不命中也不毁格式。
	if strings.Contains(body, "<w:p") || strings.Contains(body, "<a:p") ||
		strings.Contains(body, "<w:txbxContent") {
		return replaceFlat(body, pairs, re)
	}
	locs := re.FindAllStringSubmatchIndex(body, -1)
	if len(locs) == 0 {
		return body, 0
	}
	texts := make([]string, 0, len(locs))
	for _, loc := range locs {
		texts = append(texts, html.UnescapeString(body[loc[4]:loc[5]]))
	}
	combined := strings.Join(texts, "")
	newText, hits := applyPairsText(combined, pairs)
	if hits == 0 {
		return body, 0
	}

	var sb strings.Builder
	sb.Grow(len(body) + len(newText))
	last := 0
	for i, loc := range locs {
		sb.WriteString(body[last:loc[0]])
		openTag := body[loc[2]:loc[3]]
		if i == 0 {
			// 写回完整替换结果，并确保 xml:space="preserve" 保留首尾空格
			if !strings.Contains(openTag, "xml:space") {
				openTag = strings.TrimSuffix(openTag, ">") + ` xml:space="preserve">`
			}
			sb.WriteString(openTag)
			sb.WriteString(xmlEscape(newText))
		} else {
			// 其余节点清空内容，保留标签与样式
			sb.WriteString(openTag)
		}
		sb.WriteString(body[loc[6]:loc[7]])
		last = loc[1]
	}
	sb.WriteString(body[last:])
	return sb.String(), hits
}

// v3.1.9：降级路径（段落里嵌了子段落/文本框/表格）不再「逐节点各改各的」。
// 原来的 replaceFlat 在日期被拆成多个 run 时一个都命中不了，这正是
// 「规则里填了 2026年08月15日，文档里却没被替换」的第二个成因。
// 现在改成「相邻文本节点有限窗口聚合」：只在同一个段落 / 同一个表格单元格
// 内部把连续 run 拼起来试，遇到结构边界立即停，绝不把正文和框内文字混在一起。
var structuralBoundaries = []string{
	`</w:p>`, `<w:p`, `</a:p>`, `<a:p`, `txbxContent`,
	`</w:tc>`, `<w:tc`, `</w:tr>`, `<w:tr`,
}

func crossedBoundary(s string) bool {
	for _, k := range structuralBoundaries {
		if strings.Contains(s, k) {
			return true
		}
	}
	return false
}

type nodeEdit struct {
	start int
	end   int
	text  string
	hits  int
}

// replaceFlat 逐节点替换 + 同结构内的相邻节点窗口聚合。
func replaceFlat(content string, pairs []Pair, re *regexp.Regexp) (string, int) {
	locs := re.FindAllStringSubmatchIndex(content, -1)
	if len(locs) == 0 {
		return content, 0
	}
	const maxWindow = 8 // 别把整篇文档拼成一个窗口
	texts := make([]string, len(locs))
	for i, loc := range locs {
		texts[i] = html.UnescapeString(content[loc[4]:loc[5]])
	}
	edits := make([]nodeEdit, 0)
	for i := 0; i < len(locs); {
		bestEnd, bestText, bestHits := -1, "", 0
		var sb strings.Builder
		for j := i; j < len(locs) && j < i+maxWindow; j++ {
			if j > i && crossedBoundary(content[locs[j-1][1]:locs[j][0]]) {
				break // 跨段落 / 跨单元格 / 进文本框：不合并
			}
			sb.WriteString(texts[j])
			nt, hits := applyPairsText(sb.String(), pairs)
			if hits > bestHits {
				bestEnd, bestText, bestHits = j, nt, hits
			}
		}
		if bestEnd >= 0 && bestHits > 0 {
			edits = append(edits, nodeEdit{i, bestEnd, bestText, bestHits})
			i = bestEnd + 1
		} else {
			i++
		}
	}
	if len(edits) == 0 {
		return content, 0
	}

	// 默认保留每个节点的原始 XML 文本（含实体），只改写命中的那一组
	outText := make([]string, len(locs))
	changed := make([]bool, len(locs))
	for i, loc := range locs {
		outText[i] = content[loc[4]:loc[5]]
	}
	total := 0
	for _, e := range edits {
		total += e.hits
		for j := e.start; j <= e.end; j++ {
			changed[j] = true
			if j == e.start {
				outText[j] = xmlEscape(e.text)
			} else {
				outText[j] = ""
			}
		}
	}

	var out strings.Builder
	last := 0
	for i, loc := range locs {
		out.WriteString(content[last:loc[0]])
		openTag := content[loc[2]:loc[3]]
		if changed[i] && !strings.Contains(openTag, "xml:space") {
			openTag = strings.TrimSuffix(openTag, ">") + ` xml:space="preserve">`
		}
		out.WriteString(openTag)
		out.WriteString(outText[i])
		out.WriteString(content[loc[6]:loc[7]])
		last = loc[1]
	}
	out.WriteString(content[last:])
	return out.String(), total
}

// replaceFlatNoAggregate 逐节点独立替换，绝不跨节点聚合。
// v3.3.0：docProps（core.xml/app.xml）里 dc:title、dc:creator、cp:keywords
// 等是彼此独立的属性，replaceFlat 的窗口聚合会把相邻两节点拼起来匹配，
// 命中后把结果写进第一个节点、清空第二个 —— 作者名跑进标题、标题变空。
// 这里每个节点各自替换、各自写回，互不影响。
func replaceFlatNoAggregate(content string, pairs []Pair, re *regexp.Regexp) (string, int) {
	locs := re.FindAllStringSubmatchIndex(content, -1)
	if len(locs) == 0 {
		return content, 0
	}
	var out strings.Builder
	last, total := 0, 0
	for _, loc := range locs {
		out.WriteString(content[last:loc[0]])
		orig := html.UnescapeString(content[loc[4]:loc[5]])
		newText, hits := applyPairsText(orig, pairs)
		total += hits
		openTag := content[loc[2]:loc[3]]
		if hits > 0 && !strings.Contains(openTag, "xml:space") {
			openTag = strings.TrimSuffix(openTag, ">") + ` xml:space="preserve">`
		}
		out.WriteString(openTag)
		if hits > 0 {
			out.WriteString(xmlEscape(newText))
		} else {
			out.WriteString(content[loc[4]:loc[5]]) // 未命中：原样保留实体
		}
		out.WriteString(content[loc[6]:loc[7]])
		last = loc[1]
	}
	out.WriteString(content[last:])
	return out.String(), total
}

// xmlEscape / xmlUnescape 处理 XML 实体（&amp; &lt; &#21271; 等）
func xmlEscape(s string) string {
	r := strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;")
	return r.Replace(s)
}

func xmlUnescape(s string) string {
	// html.UnescapeString 同时处理命名实体与数字字符实体
	return html.UnescapeString(s)
}

// isXMLPart 判断是否为需要处理的 XML 部件（排除关系文件等）
func isXMLPart(name string) bool {
	return strings.HasSuffix(name, ".xml") && !strings.Contains(name, "_rels/")
}
