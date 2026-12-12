"""一键打包 Windows 单文件 exe。

用法：python desktop/一键视频下载电脑版/build.py
产物：desktop/一键视频下载电脑版/dist/一键视频下载电脑版.exe
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
ENTRY = SRC / "main.py"
APP_NAME = "一键视频下载电脑版"


def main() -> int:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        "--paths",
        str(SRC),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT / "build"),
        "--hidden-import",
        "Cryptodome.Cipher.AES",
        str(ENTRY),
    ]
    print("构建命令：", " ".join(command), flush=True)
    completed = subprocess.run(command, cwd=ROOT, check=False)
    exe = ROOT / "dist" / f"{APP_NAME}.exe"
    if completed.returncode == 0 and exe.exists():
        print(f"构建完成：{exe}（{exe.stat().st_size / 1024 / 1024:.1f} MB）")
        return 0
    print("构建失败，请检查上面的 PyInstaller 输出")
    return completed.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
