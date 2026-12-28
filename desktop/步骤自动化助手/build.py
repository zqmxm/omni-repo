"""一键打包「步骤自动化助手」Windows 单文件 exe（本地 / CI 通用）。

用法：python desktop/步骤自动化助手/build.py
产物：desktop/步骤自动化助手/dist/步骤自动化助手.exe

说明：
- 官方 Python 3.11 自带 tkinter，CI（windows-latest + setup-python）可直接构建。
- 本机若用拼装环境，脚本会自动探测 tcl/tk 库并通过环境变量传给 PyInstaller。
- 不依赖任何硬编码绝对路径，换机器 / 换 CI 都能跑。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
ENTRY = SRC / "main.py"
APP_NAME = "步骤自动化助手"
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def find_tcl_tk() -> tuple[str | None, str | None]:
    """探测 tcl/tk 库目录，供 PyInstaller 分析 tkinter 用（找不到返回 None，用系统默认）。"""
    candidates = [
        (Path(sys.base_prefix) / "tcl" / "tcl8.6", Path(sys.base_prefix) / "tcl" / "tk8.6"),
        (Path(sys.base_prefix) / "Library" / "lib" / "tcl8.6", Path(sys.base_prefix) / "Library" / "lib" / "tk8.6"),
    ]
    for tcl, tk in candidates:
        if (tcl / "init.tcl").exists() and (tk / "tk.tcl").exists():
            return str(tcl), str(tk)
    return None, None


def main() -> int:
    if not ENTRY.exists():
        print(f"错误：找不到入口文件 {ENTRY}")
        return 1

    # 清理旧产物，避免 PyInstaller --clean 在部分环境触发回收站权限问题
    if BUILD.exists():
        shutil.rmtree(BUILD, ignore_errors=True)
    exe_old = DIST / f"{APP_NAME}.exe"
    if exe_old.exists():
        try:
            exe_old.unlink()
        except OSError:
            pass
    DIST.mkdir(parents=True, exist_ok=True)

    tcl, tk = find_tcl_tk()
    if tcl and tk:
        os.environ["TCL_LIBRARY"] = tcl
        os.environ["TK_LIBRARY"] = tk
        print(f"使用 tcl/tk：{tcl} | {tk}")
    else:
        print("未找到独立 tcl/tk 库，使用系统默认（官方 Python 自带 tkinter）")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", APP_NAME,
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--hidden-import", "pyautogui",
        "--hidden-import", "pyscreeze",
        "--hidden-import", "PIL",
        "--hidden-import", "pyperclip",
        "--hidden-import", "cv2",
        "--hidden-import", "numpy",
        "--hidden-import", "tkinter",
        "--hidden-import", "runlog",
        "--hidden-import", "diagnose",
        "--hidden-import", "input_sheet",
        "--hidden-import", "openpyxl",
        "--hidden-import", "comtypes.client",
        "--hidden-import", "comtypes.gen.UIAutomationClient",
        str(ENTRY),
    ]
    # 运行时钩子：处理冻结后的路径问题
    hook = ROOT / "runtime_hook.py"
    if hook.exists():
        cmd += ["--runtime-hook", str(hook)]

    print("打包命令：", " ".join(cmd))
    ret = subprocess.run(cmd, cwd=str(ROOT)).returncode
    if ret != 0:
        print(f"打包失败，退出码 {ret}")
        return ret

    exe = DIST / f"{APP_NAME}.exe"
    if not exe.exists():
        print(f"打包结束但未找到产物：{exe}")
        return 1
    print(f"✅ 打包成功：{exe}（{exe.stat().st_size / 1024 / 1024:.1f} MB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
