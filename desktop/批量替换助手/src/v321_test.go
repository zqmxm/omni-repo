package main

// v3.2.1：UIPI 决策的纯逻辑回归测试（平台无关，Linux 也能跑）。
// Win32 侧的 ChangeWindowMessageFilterEx / CreateProcessWithTokenW 无法在 Linux 实跑，
// 但「放行哪些消息」「什么情况下要降权」「防循环」这些决策全部可测。

import (
	"strings"
	"testing"
)

func TestV321DropUIPIMessages(t *testing.T) {
	got := dropUIPIMessages()
	if len(got) != 3 {
		t.Fatalf("应放行 3 条消息，实际 %d: %v", len(got), got)
	}
	want := []uintptr{0x0233, 0x0049, 0x004A}
	for i, w := range want {
		if got[i] != w {
			t.Errorf("第 %d 条应为 0x%04X，实际 0x%04X", i+1, w, got[i])
		}
	}
	seen := map[uintptr]bool{}
	for _, m := range got {
		if seen[m] {
			t.Errorf("消息 0x%04X 重复", m)
		}
		seen[m] = true
	}
	if !seen[0x0233] {
		t.Error("漏了 WM_DROPFILES，拖放本体进不来")
	}
	if !seen[0x0049] {
		t.Error("漏了 WM_COPYGLOBALDATA，HDROP 全局句柄跨完整性级别会被拦")
	}
}

func TestV321ShouldRelaunchAtMediumIL(t *testing.T) {
	cases := []struct {
		name    string
		rid     uint32
		already bool
		want    bool
	}{
		{"标准用户 Medium", ilMedium, false, false},
		{"MediumPlus", ilMediumPlus, false, false},
		{"管理员 High 必须降权", ilHigh, false, true},
		{"System 必须降权", ilSystem, false, true},
		{"高于 System 也必须降权", 0x5000, false, true},
		{"Low/Untrusted 不动", 0x1000, false, false},
		{"High 但已经重启过 → 防循环", ilHigh, true, false},
		{"System 但已经重启过 → 防循环", ilSystem, true, false},
		{"Medium 且已重启 → 不动", ilMedium, true, false},
	}
	for _, c := range cases {
		if got := shouldRelaunchAtMediumIL(c.rid, c.already); got != c.want {
			t.Errorf("%s: want %v got %v", c.name, c.want, got)
		}
	}
}

func TestV321NoRelaunchLoop(t *testing.T) {
	// 模拟两次启动：第一次 High 降权，第二次（子进程）即使仍是 High，
	// 环境标记也会挡住，绝不无限重启。
	first := shouldRelaunchAtMediumIL(ilHigh, false)
	second := shouldRelaunchAtMediumIL(ilHigh, true)
	if !first || second {
		t.Fatalf("降权循环保护失效：first=%v second=%v", first, second)
	}
}

func TestV321IntegrityLabel(t *testing.T) {
	cases := []struct {
		rid  uint32
		want string
	}{
		{ilMedium, "标准用户"},
		{ilMediumPlus, "MediumPlus"},
		{ilHigh, "管理员"},
		{ilSystem, "System"},
		{0x1000, "Low"},
	}
	for _, c := range cases {
		if got := integrityLabel(c.rid); !strings.Contains(got, c.want) {
			t.Errorf("0x%X 标签应含 %q，实际 %q", c.rid, c.want, got)
		}
	}
}

func TestV321EnvMarker(t *testing.T) {
	if envMediumIL == "" {
		t.Fatal("环境标记为空")
	}
	if strings.ContainsAny(envMediumIL, "= \t\r\n") {
		t.Fatalf("环境标记不能含等号或空白：%q", envMediumIL)
	}
	if !strings.HasPrefix(envMediumIL, "BATCHREPLACE_") {
		t.Fatalf("环境标记应有产品前缀，避免与别的程序冲突：%q", envMediumIL)
	}
}

func TestV321OldDropBehaviorUnchanged(t *testing.T) {
	// v3.2.0 的拖入决策不能被 UIPI 改动影响
	root := t.TempDir()
	dir, only, ignored, note := planDrop([]string{root})
	if dir != root || len(only) != 0 || ignored != 0 {
		t.Fatalf("拖入单个文件夹回归失败：dir=%q only=%v ignored=%d note=%q",
			dir, only, ignored, note)
	}
}
