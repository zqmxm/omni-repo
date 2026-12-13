"""一键打包 Windows 单文件 exe。

用法：python desktop/一键视频下载电脑版/build.py
产物：desktop/一键视频下载电脑版/dist/一键视频下载电脑版.exe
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
APP_NAME = "一键视频下载电脑版"
FFMPEG = ROOT / "tools" / "ffmpeg.exe"


def prepare_ffmpeg() -> Path | None:
    """定位一个名为 ffmpeg.exe 的文件用于内置。

    优先级：① 项目 tools/ffmpeg.exe（本地手工放置）；
    ② 已安装的 imageio-ffmpeg 包自带的 exe（CI 通过 requirements 安装）；
    复制到 .ffmpeg_stage/ffmpeg.exe（不能放 build/ 下，会被 --clean 清掉），
    保证 add-binary 后运行时名字是 ffmpeg.exe。
    返回 None 表示找不到（此时打包一个不支持 mp4 封装的降级版）。
    """
    src: Path | None = None
    if FFMPEG.exists():
        src = FFMPEG
    else:
        try:
            import imageio_ffmpeg
            src = Path(imageio_ffmpeg.get_ffmpeg_exe())
        except Exception:  # noqa: BLE001
            src = None
    if not src or not src.exists():
        return None

    staged_dir = ROOT / ".ffmpeg_stage"
    staged_dir.mkdir(parents=True, exist_ok=True)
    staged = staged_dir / "ffmpeg.exe"
    if src.resolve() != staged.resolve():
        shutil.copy2(src, staged)
    return staged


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
    ]
    # 内置 ffmpeg：把合并好的 TS 无损封装成 mp4/mkv/mov/flv。
    # 单文件 exe 运行时解压到 sys._MEIPASS，format_util 从那里读取。
    ffmpeg = prepare_ffmpeg()
    if ffmpeg:
        command += ["--add-binary", f"{ffmpeg}{os.pathsep}."]
        print(f"内置 ffmpeg：{ffmpeg}（{ffmpeg.stat().st_size / 1024 / 1024:.1f} MB）", flush=True)
    else:
        print("⚠ 未找到 ffmpeg：将打包一个仅支持 TS 的降级版本（pip install imageio-ffmpeg 后可支持 mp4）", flush=True)
    command.append(str(ENTRY))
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
