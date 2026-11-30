package main

// xlsx.go —— Excel 工作簿内容替换
//
// 覆盖部件：
//   - 共享字符串 xl/sharedStrings.xml（<si><t>，含富文本拆分）
//   - 内联字符串 xl/worksheets/*.xml（<is><t>）
//   - 批注 xl/comments*.xml、线程批注 xl/threadedComments/*.xml
//   - 图表标题/数据标签 xl/charts/*.xml（a:t，DrawingML）
//   - 数据透视表缓存 xl/pivotCache/*.xml
//   - 文档属性 docProps/*.xml
//
// v3.2.2：数值单元格 <v> 默认也参与精确替换（见 xlsx_numbers.go），
// 界面可取消「替换表格里的数字」，命令行用 --no-numbers 关闭。
// 一个共享字符串被多个单元格引用时，替换会同时影响所有引用位置。

import "strings"

// ReplaceXlsx 保持旧行为：只改文本节点，不动数值单元格。
// 现有回归测试直接调用它，行为必须不变。
func ReplaceXlsx(src, dst string, pairs []Pair) (int, error) {
	return ReplaceXlsxEx(src, dst, pairs, false)
}

// ReplaceXlsxEx：numbers=true 时连数值单元格一起替换。
func ReplaceXlsxEx(src, dst string, pairs []Pair, numbers bool) (int, error) {
	return rewriteZipDynamic(src, dst, func(name string) transformFunc {
		n := normalizeEntryName(name)
		switch {
		case n == "xl/sharedstrings.xml":
			return func(s string) (string, int) { return transformSpec(s, pairs, specSheetSI) }

		case strings.HasPrefix(n, "xl/worksheets/") && isXMLPart(n):
			return func(s string) (string, int) {
				s1, h1 := transformSpec(s, pairs, specSheetIS) // 内联字符串 <is><t>
				if !numbers {
					return s1, h1
				}
				s2, h2 := transformSheetNumbers(s1, pairs) // v3.2.2 数值单元格 <v>
				return s2, h1 + h2
			}

		// 批注（含线程批注）
		case strings.HasPrefix(n, "xl/comments") && isXMLPart(n),
			strings.HasPrefix(n, "xl/threadedcomments/") && isXMLPart(n):
			return func(s string) (string, int) { return transformSpec(s, pairs, specSheetComment) }

		// 图表
		case strings.HasPrefix(n, "xl/charts/") && isXMLPart(n):
			return func(s string) (string, int) { return transformSpec(s, pairs, specDrawing) }

		// 数据透视表缓存里的字符串项
		case strings.HasPrefix(n, "xl/pivotcache/") && isXMLPart(n):
			return func(s string) (string, int) { return transformSpec(s, pairs, specSheetSI) }

		// 文档属性
		case n == "docprops/core.xml" || n == "docprops/app.xml" || n == "docprops/custom.xml":
			return func(s string) (string, int) { return replaceFlatNoAggregate(s, pairs, rePropText) }
		}
		return nil
	})
}
