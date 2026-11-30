package main

// drop_plan.go —— 拖入路径的决策逻辑（平台无关，可单测）
//
// v3.2.0：用户可以直接把文件夹或文件从资源管理器拖到软件窗口。
// 语义：
//   - 拖入文件夹 → 整个文件夹作为处理目录（多个只取第一个）
//   - 拖入文件   → 取所在文件夹作为处理目录，但【只处理拖进来的那几个文件】，
//                  不误伤同目录其他文档；点「浏览…」重新选目录即恢复整目录处理
//
// Win32 侧（ui_win.go）只负责 DragQueryFileW 取路径、DragFinish、写控件；
// 决策放这里，Linux 也能跑测试。

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// planDrop 返回：处理目录、仅处理的文件清单、被忽略的条目数、给用户看的说明。
func planDrop(paths []string) (dir string, onlyFiles []string, ignored int, note string) {
	var folders, files []string
	for _, raw := range paths {
		p := filepath.Clean(strings.TrimSpace(raw))
		if p == "" || p == "." {
			ignored++
			continue
		}
		fi, err := os.Stat(p)
		if err != nil {
			ignored++
			continue
		}
		if fi.IsDir() {
			folders = append(folders, p)
		} else {
			files = append(files, p)
		}
	}

	if len(folders) > 0 {
		dir = folders[0]
		var notes []string
		if len(folders) > 1 {
			ignored += len(folders) - 1
			notes = append(notes, fmt.Sprintf("拖入了 %d 个文件夹，只取第一个（软件一次处理一个文件夹）", len(folders)))
		}
		if len(files) > 0 {
			ignored += len(files)
			notes = append(notes, fmt.Sprintf("同时拖入的 %d 个文件已忽略", len(files)))
		}
		return dir, nil, ignored, strings.Join(notes, "；")
	}

	if len(files) == 0 {
		return "", nil, ignored, "没识别到可用的文件夹或文件"
	}

	dir = filepath.Dir(files[0])
	for _, f := range files {
		if samePath(filepath.Dir(f), dir) {
			onlyFiles = append(onlyFiles, f)
		} else {
			ignored++
		}
	}
	note = fmt.Sprintf("拖入 %d 个文件，只处理这些（所在文件夹：%s）", len(onlyFiles), dir)
	if ignored > 0 {
		note += fmt.Sprintf("；另有 %d 个不在同一文件夹或无法访问，已忽略", ignored)
	}
	return dir, onlyFiles, ignored, note
}

// ---------- v3.2.1：UIPI 相关的平台无关部分（Win32 侧实现见 uipi.go）----------

const (
	// Windows 完整性级别 RID（SECURITY_MANDATORY_*_RID）
	ilMedium     = uint32(0x2000)
	ilMediumPlus = uint32(0x2100)
	ilHigh       = uint32(0x3000)
	ilSystem     = uint32(0x4000)

	// 降权重启后写到子进程环境块里的标记，防止极端情况下循环重启
	envMediumIL = "BATCHREPLACE_MEDIUM_IL"
)

// dropUIPIMessages 是必须逐窗口放行的消息：
//   WM_DROPFILES(0x0233)        拖放本体
//   WM_COPYGLOBALDATA(0x0049)   系统跨完整性级别复制 HDROP 全局内存句柄
//   WM_COPYDATA(0x004A)         某些 shell 扩展/旧版资源管理器走这条
func dropUIPIMessages() []uintptr {
	return []uintptr{0x0233, 0x0049, 0x004A}
}

// shouldRelaunchAtMediumIL 决定要不要「借 explorer 令牌降权重启」。
// High/System IL 且尚未重启过 → 需要；标准用户(Medium) 或已重启 → 不需要。
// 抽成纯函数，Linux 上也能跑回归测试。
func shouldRelaunchAtMediumIL(rid uint32, alreadyRelaunched bool) bool {
	if alreadyRelaunched {
		return false
	}
	return rid >= ilHigh
}

// integrityLabel 只用于日志显示，避免把十六进制直接甩给用户。
func integrityLabel(rid uint32) string {
	switch {
	case rid >= ilSystem:
		return "System"
	case rid >= ilHigh:
		return "管理员(High)"
	case rid >= ilMediumPlus:
		return "MediumPlus"
	case rid >= ilMedium:
		return "标准用户(Medium)"
	default:
		return "Low/Untrusted"
	}
}
