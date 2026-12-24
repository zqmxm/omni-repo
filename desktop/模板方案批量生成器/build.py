"""一键打包 Windows 单文件 exe。

用法：python desktop/模板方案批量生成器/build.py
产物：desktop/模板方案批量生成器/dist/模板方案批量生成器.exe
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = ROOT / "模板方案批量生成器.spec"
NAME = "模板方案批量生成器"


def main() -> int:
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        str(SPEC),
    ]
    print("构建命令：", " ".join(cmd), flush=True)
    rc = subprocess.run(cmd, cwd=ROOT, check=False).returncode
    exe = ROOT / "dist" / f"{NAME}.exe"
    if rc == 0 and exe.exists():
        print(f"构建完成：{exe}（{exe.stat().st_size / 1024 / 1024:.1f} MB）")
        return 0
    print("构建失败，请检查上面的 PyInstaller 输出")
    return rc or 1


if __name__ == "__main__":
    raise SystemExit(main())
