package main

// saveas_dir.go —— 另存目录归一化（v3.1.5 / v3.1.9）
//
// 用户诉求演进：
//   v3.1.4「输出放文件夹里，和源文件夹一样」→ 自动建 <源文件夹名>_新版
//   v3.1.5「源文件夹也要替换名字」→ 输出文件夹名本身也要过同一套替换规则
//
// 例如源文件夹 BBBBAAAA，规则 AAAA→1111、BBBB→2222（链式），
// 输出文件夹就叫 22221111（源文件夹 BBBBAAAA 本身永远不动）。
// v3.1.9：若规则没命中、或目标名已存在，改用 Windows 习惯的 (1)(2)… 递增，
// 不再出现 "_新版" 后缀；每次跑都是新增目录，绝不覆盖上一次的输出。

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// winIllegal 把 Windows 文件名非法字符换成下划线，防止用户填的规则里带 / : * ? 等。
var winIllegal = strings.NewReplacer(
	`<`, `_`, `>`, `_`, `:`, `_`, `"`, `_`, `/`, `_`, `\`, `_`, `|`, `_`, `?`, `_`, `*`, `_`,
)

func cleanFolderName(s string) string {
	return strings.TrimSpace(winIllegal.Replace(s))
}

// uniqueOutDir 返回一个尚不存在的目录：名字可用就直接用，
// 已被占用（源文件夹本身、或上一次跑的输出）就依次试 name(1)、name(2)…
// 这样「重复的」目录不会互相覆盖，也不再显示 _新版。
func uniqueOutDir(parent, name string) string {
	candidate := filepath.Join(parent, name)
	if _, err := os.Stat(candidate); os.IsNotExist(err) {
		return candidate
	}
	for i := 1; ; i++ {
		candidate = filepath.Join(parent, fmt.Sprintf("%s(%d)", name, i))
		if _, err := os.Stat(candidate); os.IsNotExist(err) {
			return candidate
		}
	}
}

// normalizeSaveAsDirForFiles 是「只拖入文件、没拖入文件夹」时的另存目录。
//
// v3.3.1：用户诉求——「带文件夹转换就输出文件夹，没加文件夹转换就输出不要带文件夹」。
// 既然交给软件的只是几个文件，就不该凭空再造一个输出文件夹；结果文件
// 直接平铺到另存目录（未指定「另存到…」时，用源文件所在文件夹的上一级，
// 也就是原来那个新文件夹的父目录）。
func normalizeSaveAsDirForFiles(dir, saveAs string) string {
	base := filepath.Clean(dir)
	saveAs = strings.TrimSpace(saveAs)
	if saveAs == "" {
		saveAs = filepath.Dir(base)
	}
	return filepath.Clean(saveAs)
}

// normalizeSaveAsDir 返回真正使用的另存目录。
// pairs 与文件内容/文件名替换用的是同一套规则，顺序链式生效。
func normalizeSaveAsDir(dir, saveAs string, pairs []Pair) string {
	if strings.TrimSpace(saveAs) == "" {
		return saveAs // 原地模式
	}
	srcDir := filepath.Clean(dir)
	out := filepath.Clean(saveAs)
	// v3.3.0：与 validateReq 用同一套同源判定（Windows 大小写不敏感、其他平台敏感）
	if samePath(out, srcDir) {
		return out // 交给 validateReq 明确报错
	}
	srcName := filepath.Base(srcDir)
	if srcName == "" || srcName == "." || srcName == string(filepath.Separator) {
		return out
	}

	// 输出文件夹名 = 源文件夹名过一遍同样的规则
	newName, hits := applyPairs(srcName, pairs)
	newName = cleanFolderName(newName)
	if hits == 0 || newName == "" {
		newName = srcName
	}
	// 统一交给 uniqueOutDir：与源文件夹同名、或与上次输出重名，都会自动加 (1)(2)…

	outName := filepath.Base(out)
	// v3.2.7：用户指定的目录名恰好就是源名或替换后的名字 → 不套娃，
	// 并把名字里的规则原文替换掉。
	// 之前用 strings.Contains 子串匹配，源名很短时（如 A）会把
	// Backup 误判成「带源名」，进而被规则改成 Xackup。
	if strings.EqualFold(outName, srcName) || strings.EqualFold(outName, newName) {
		renamed, _ := applyPairs(outName, pairs)
		renamed = cleanFolderName(renamed)
		if renamed == "" {
			renamed = outName
		}
		return uniqueOutDir(filepath.Dir(out), renamed)
	}
	return uniqueOutDir(out, newName)
}
