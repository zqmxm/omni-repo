//go:build windows

package main

// uipi.go —— v3.2.1：「以管理员身份运行」也必须能拖放，不管什么用户都行。
//
// Windows 的 UIPI（用户界面特权隔离）规定：
//   High IL（右键「以管理员身份运行」/ UAC 关闭的内置 Administrator）
//   默认收不到 Medium IL（普通资源管理器）发来的窗口消息，
//   WM_DROPFILES 会被静默丢弃。
//
// 三层保证，从轻到重，全部打开：
//
//   ① per-window 放行（修 v3.2.0 的真实 bug）
//      ChangeWindowMessageFilterEx 是【按窗口】生效的。上一版只给主窗口调了一次，
//      但输入框/日志框/标签被子类化后是它们自己先收到 WM_DROPFILES，
//      这些子窗口没放行 → 拖到输入框上仍会被 UIPI 丢掉。
//      现在主窗口 + 每一个子控件都逐个放行。
//
//   ② 全局放行兜底
//      ChangeWindowMessageFilter（Win7 / 某些 Ex 失效的环境）是进程全局的，
//      对同一组消息再放行一次；API 不存在就跳过。
//
//   ③ 管理员自动降权重启（硬保证）
//      检测到自己是 High/System IL，就借 explorer.exe 的令牌，
//      用 CreateProcessWithTokenW 重启一个 Medium IL 的自己，然后本进程退出。
//      Medium IL 进程与资源管理器同级，拖放天然可用，不依赖任何消息过滤。
//      找不到 shell 窗口、没有 SeImpersonate、调用失败 → 安静回退到 ①②，不卡死。
//
// 防循环：子进程是 Medium IL 时 shouldRelaunchAtMediumIL 自然返回 false；
// 另外显式传带标记的环境块，双重保险（万一 explorer 本身也是 High IL）。

import (
	"fmt"
	"os"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

const (
	tokenQuery                    = 0x0008
	tokenDuplicate                = 0x0002
	processQueryLimitedInfo       = 0x1000
	maximumAllowed                = 0x02000000
	securityImpersonation         = 2
	tokenPrimary                  = 1
	tokenIntegrityLevelClass      = 25
	createUnicodeEnvironment      = 0x00000400
	msgfltAdd                     = 1
)

var (
	advapi32 = syscall.NewLazyDLL("advapi32.dll")

	pOpenProcessToken          = advapi32.NewProc("OpenProcessToken")
	pGetTokenInformation       = advapi32.NewProc("GetTokenInformation")
	pDuplicateTokenEx          = advapi32.NewProc("DuplicateTokenEx")
	pCreateProcessWithTokenW   = advapi32.NewProc("CreateProcessWithTokenW")
	pGetShellWindow            = u32.NewProc("GetShellWindow")
	pGetWindowThreadProcessId  = u32.NewProc("GetWindowThreadProcessId")
	pChangeWndMsgFilter        = u32.NewProc("ChangeWindowMessageFilter")
	pOpenProcess               = k32.NewProc("OpenProcess")
	pGetCommandLineW           = k32.NewProc("GetCommandLineW")
	pGetModuleFileNameW        = k32.NewProc("GetModuleFileNameW")
	pSetEnvironmentVariableW   = k32.NewProc("SetEnvironmentVariableW")
)

var globalFilterOnce bool

// allowDropMessages 对【这一个窗口】放行拖放相关消息。
// 主窗口与每个子控件都要调一次（UIPI 过滤是 per-window，不是 per-process）。
func allowDropMessages(hwnd uintptr) {
	if hwnd == 0 {
		return
	}
	msgs := dropUIPIMessages()

	// ① Vista+ per-window 版本
	if pChangeWndMsgFilterEx.Find() == nil {
		for _, m := range msgs {
			pChangeWndMsgFilterEx.Call(hwnd, m, msgfltAllow, 0)
		}
	}
	// ② Win7 / Ex 不可用时，进程全局版本补一次（重复 ADD 无害）
	if !globalFilterOnce && pChangeWndMsgFilter.Find() == nil {
		globalFilterOnce = true
		for _, m := range msgs {
			pChangeWndMsgFilter.Call(m, msgfltAdd, 0)
		}
	}
}

// currentIntegrityRID 读当前进程令牌的完整性级别 RID。
// Medium=0x2000、MediumPlus=0x2100、High=0x3000、System=0x4000。
func currentIntegrityRID() (uint32, bool) {
	var hToken uintptr
	// GetCurrentProcess() 是伪句柄 (HANDLE)-1，OpenProcessToken 直接接受
	r, _, _ := pOpenProcessToken.Call(^uintptr(0), tokenQuery, uintptr(unsafe.Pointer(&hToken)))
	if r == 0 || hToken == 0 {
		return 0, false
	}
	defer pCloseHandle.Call(hToken)

	// TOKEN_MANDATORY_LABEL { LABEL_AND_ATTRIBUTES { PSID Sid; DWORD Attributes; } }
	var label [8]uintptr // 64 字节，足够
	var retLen uint32
	r, _, _ = pGetTokenInformation.Call(
		hToken, tokenIntegrityLevelClass,
		uintptr(unsafe.Pointer(&label[0])), unsafe.Sizeof(label),
		uintptr(unsafe.Pointer(&retLen)))
	if r == 0 || label[0] == 0 {
		return 0, false
	}
	sid := label[0]
	// SID = Revision(1) | SubAuthorityCount(1) | IdentifierAuthority(6) | SubAuthority[n] (uint32 LE)
	cnt := *(*byte)(unsafe.Pointer(sid + 1))
	if cnt == 0 || cnt > 15 {
		return 0, false
	}
	rid := *(*uint32)(unsafe.Pointer(sid + 8 + uintptr(cnt-1)*4))
	return rid, true
}

// buildMediumILEnv 构造带防循环标记的 Unicode 环境块。
func buildMediumILEnv() []uint16 {
	env := append(os.Environ(), envMediumIL+"=1")
	var b []uint16
	for _, e := range env {
		for _, u := range utf16.Encode([]rune(e)) {
			b = append(b, u)
		}
		b = append(b, 0)
	}
	b = append(b, 0) // 双 NUL 结尾
	return b
}

// relaunchAtMediumIL 借 explorer.exe 的令牌重启自己为 Medium IL。
// 成功返回 true，调用方应立即 os.Exit(0)。任一步失败都安静返回 false。
func relaunchAtMediumIL() bool {
	hShell, _, _ := pGetShellWindow.Call()
	if hShell == 0 {
		return false // 无桌面 shell（服务/远程会话）
	}
	var pid uintptr
	pGetWindowThreadProcessId.Call(hShell, uintptr(unsafe.Pointer(&pid)))
	if pid == 0 {
		return false
	}
	hProc, _, _ := pOpenProcess.Call(processQueryLimitedInfo, 0, pid)
	if hProc == 0 {
		return false
	}
	defer pCloseHandle.Call(hProc)

	var hShellToken uintptr
	r, _, _ := pOpenProcessToken.Call(hProc, tokenQuery|tokenDuplicate,
		uintptr(unsafe.Pointer(&hShellToken)))
	if r == 0 || hShellToken == 0 {
		return false
	}
	defer pCloseHandle.Call(hShellToken)

	var hDup uintptr
	r, _, _ = pDuplicateTokenEx.Call(hShellToken, maximumAllowed, 0,
		securityImpersonation, tokenPrimary, uintptr(unsafe.Pointer(&hDup)))
	if r == 0 || hDup == 0 {
		return false
	}
	defer pCloseHandle.Call(hDup)

	// 模块路径用绝对路径，命令行原样保留（用户可能带了参数）
	exeBuf := make([]uint16, 32768)
	n, _, _ := pGetModuleFileNameW.Call(0, uintptr(unsafe.Pointer(&exeBuf[0])), uintptr(len(exeBuf)))
	if n == 0 {
		return false
	}
	exePtr := unsafe.Pointer(&exeBuf[0])

	pCmd, _, _ := pGetCommandLineW.Call()
	if pCmd == 0 {
		return false
	}
	clen := 0
	for *(*uint16)(unsafe.Pointer(pCmd + uintptr(clen)*2)) != 0 {
		clen++
		if clen > 32767 {
			return false
		}
	}
	cmd := append([]uint16(nil), unsafe.Slice((*uint16)(unsafe.Pointer(pCmd)), clen+1)...)
	cmd[clen] = 0 // 系统可能改写命令行，必须给一份可写副本

	env := buildMediumILEnv()
	if len(env) == 0 {
		return false
	}
	// STARTUPINFOW 在 x64 上是 104 字节；cb 放低 32 位，其余全零
	var si [13]uintptr
	si[0] = 104
	var pi [4]uintptr

	// 同时设标记到本进程环境（日志可读性），显式环境块才是真正传给子进程的
	pSetEnvironmentVariableW.Call(uintptr(unsafe.Pointer(utf16ptr(envMediumIL))),
		uintptr(unsafe.Pointer(utf16ptr("1"))))

	r, _, _ = pCreateProcessWithTokenW.Call(
		hDup, 0, // LOGON_WITH_PROFILE=0：不加载用户配置，更快也更少失败点
		uintptr(exePtr),
		uintptr(unsafe.Pointer(&cmd[0])),
		createUnicodeEnvironment,
		0,
		uintptr(unsafe.Pointer(&env[0])),
		0,
		uintptr(unsafe.Pointer(&si[0])),
		uintptr(unsafe.Pointer(&pi[0])))
	if r == 0 {
		return false
	}
	if pi[0] != 0 {
		pCloseHandle.Call(pi[0]) // hProcess
	}
	if pi[1] != 0 {
		pCloseHandle.Call(pi[1]) // hThread
	}
	return true
}

// maybeRelaunchMediumIL 在 runApp 最开始调用。
// 标准用户（Medium IL）：不动，走 ①② 消息放行。
// 管理员 / SYSTEM（High+ IL）：降权重启为 Medium，本进程退出。
func maybeRelaunchMediumIL() {
	already := os.Getenv(envMediumIL) == "1"
	rid, ok := currentIntegrityRID()
	if !ok {
		startupLog("完整性级别：读取失败，按 UIPI 消息放行兜底")
		return
	}
	if !shouldRelaunchAtMediumIL(rid, already) {
		startupLog(fmt.Sprintf("完整性级别：0x%X（无需降权），按窗口逐个放行 UIPI 消息", rid))
		return
	}
	startupLog(fmt.Sprintf("完整性级别：0x%X（管理员/高权限），尝试降权重启为 Medium IL", rid))
	if relaunchAtMediumIL() {
		startupLog("降权重启成功，本进程退出；新窗口由 Medium IL 副本接管")
		os.Exit(0)
	}
	startupLog("降权重启不可用（无桌面 shell 或缺少权限），回退：主窗口+子控件逐个放行 UIPI 消息")
}
