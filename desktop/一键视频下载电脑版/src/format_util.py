"""输出格式定义与无损封装（remux）工具。

下载阶段始终把分段按序拼成 MPEG-TS（扩展名 .ts）——这是 m3u8 分段最稳、
最快的合并方式。若用户选了别的容器（mp4/mkv/mov/flv），再用 ffmpeg 做
「无损重新封装」：只换容器、不重新编码，所以画质零损失、速度极快
（通常几秒），并且生成的是标准 mp4，能被手机/车机/微信等广泛识别。

ffmpeg 的查找顺序：
1. PyInstaller 打包后的内置 ffmpeg（sys._MEIPASS/ffmpeg.exe）
2. 开发环境项目里的 tools/ffmpeg.exe
3. 系统 PATH 里的 ffmpeg
4. imageio-ffmpeg 包自带的 ffmpeg（构建/开发期）
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# 格式 -> 展示名 / 扩展名 / ffmpeg muxer 名 / 封装参数（args None 表示无需封装）
FORMATS: dict[str, dict] = {
    "ts": {
        "label": "TS 原始分段（最快，无需转换）",
        "ext": "ts",
        "muxer": "mpegts",
        "args": None,
    },
    "mp4": {
        "label": "MP4（通用，推荐）",
        "ext": "mp4",
        "muxer": "mp4",
        # -bsf:a aac_adtstoasc：TS 里的 AAC 是 ADTS 头，mp4 需要 ASC 头
        # -movflags +faststart：把 moov 移到文件头，便于拖动/在线播放
        "args": ["-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart"],
    },
    "mkv": {
        "label": "MKV",
        "ext": "mkv",
        "muxer": "matroska",  # ffmpeg 的 MKV muxer 名是 matroska
        "args": ["-c", "copy"],
    },
    "mov": {
        "label": "MOV（苹果设备）",
        "ext": "mov",
        "muxer": "mov",
        "args": ["-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart"],
    },
    "flv": {
        "label": "FLV",
        "ext": "flv",
        "muxer": "flv",
        "args": ["-c", "copy", "-bsf:a", "aac_adtstoasc"],
    },
}

FORMAT_ORDER = ["mp4", "ts", "mkv", "mov", "flv"]


def normalize_format(value: str | None) -> str:
    """把用户输入/后缀归一到支持的格式键；未知的一律按 ts 处理。"""
    if not value:
        return "ts"
    key = str(value).strip().lower().lstrip(".")
    return key if key in FORMATS else "ts"


def need_remux(fmt: str) -> bool:
    """该格式是否需要调用 ffmpeg 重新封装。"""
    return FORMATS[normalize_format(fmt)]["args"] is not None


def find_ffmpeg() -> str | None:
    """按优先级定位 ffmpeg 可执行文件，找不到返回 None。"""
    meipass = getattr(sys, "_MEIPASS", None)  # PyInstaller 单文件运行时解压目录
    if meipass:
        p = Path(meipass) / "ffmpeg.exe"
        if p.exists():
            return str(p)

    tools = Path(__file__).resolve().parent.parent / "tools" / "ffmpeg.exe"
    if tools.exists():
        return str(tools)

    found = shutil.which("ffmpeg")
    if found:
        return found

    try:  # 开发/构建期兜底
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 - 没有就是没有
        return None


def remux(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    fmt: str,
    token=None,
    on_status=None,
) -> str:
    """把 src（MPEG-TS）无损封装成 dst（目标格式），返回 dst 绝对路径。

    失败时抛出 RuntimeError（附带 ffmpeg 的错误输出），不会留下半成品 dst。
    """
    fmt = normalize_format(fmt)
    if not need_remux(fmt):
        raise ValueError(f"格式 {fmt} 无需重新封装")

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError(
            "当前版本缺少内置的视频封装组件，无法生成 "
            f"{fmt.upper()}。请把格式改成「TS 原始分段」，或重新安装最新版 exe。"
        )

    if token:
        token.check()
    if on_status:
        on_status(f"正在封装为 {fmt.upper()} 格式（无损，不重新编码）…")

    src_path = Path(src)
    dst_path = Path(dst)
    dst_tmp = dst_path.with_name(dst_path.stem + ".remuxing" + dst_path.suffix)
    if dst_tmp.exists():
        dst_tmp.unlink()

    base_args = list(FORMATS[fmt]["args"])  # type: ignore[index]
    # aac_adtstoasc 只对 AAC 音轨有效；遇到 mp2/mp3/无音轨等会失败。
    # 备用参数去掉该 bsf，保证非 AAC 的流也能封装成功（真实 m3u8 几乎都是 AAC）。
    fallback_args = [a for a in base_args if a not in ("aac_adtstoasc", "-bsf:a")]
    attempts = [base_args]
    if fallback_args != base_args:
        attempts.append(fallback_args)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    last_detail = ""
    ok = False
    for extra_args in attempts:
        if token:
            token.check()
        if dst_tmp.exists():
            dst_tmp.unlink()
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_path)]
        cmd += extra_args
        cmd += ["-f", FORMATS[fmt]["muxer"], str(dst_tmp)]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags,
                check=False,
            )
        except OSError as exc:
            raise RuntimeError(f"启动视频封装组件失败：{exc}") from exc
        if proc.returncode == 0 and dst_tmp.exists() and dst_tmp.stat().st_size > 0:
            ok = True
            break
        last_detail = proc.stderr.decode("utf-8", "replace").strip()[-500:]

    if token:
        token.check()
    if not ok:
        if dst_tmp.exists():
            dst_tmp.unlink(missing_ok=True)
        raise RuntimeError(f"封装为 {fmt.upper()} 失败：{last_detail or 'ffmpeg 封装失败'}")

    if dst_path.exists():
        dst_path.unlink()
    dst_tmp.replace(dst_path)
    return str(dst_path.resolve())


def remux_any(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    fmt: str,
    token=None,
    on_status=None,
) -> str:
    """把已成型的视频文件（如直链 mp4）无损换成目标容器。

    与 remux() 的区别：输入不一定是 TS，因此不加 aac_adtstoasc，
    只用 -c copy 做通用封装；mp4/mov 额外加 faststart 便于拖动播放。
    """
    fmt = normalize_format(fmt)
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError(
            "当前版本缺少内置的视频封装组件，无法生成 "
            f"{fmt.upper()}。请把格式改成「TS 原始分段」，或重新安装最新版 exe。"
        )

    if token:
        token.check()
    if on_status:
        on_status(f"正在封装为 {fmt.upper()} 格式（无损，不重新编码）…")

    src_path = Path(src)
    dst_path = Path(dst)
    dst_tmp = dst_path.with_name(dst_path.stem + ".remuxing" + dst_path.suffix)
    if dst_tmp.exists():
        dst_tmp.unlink()

    args = ["-c", "copy"]
    if fmt in ("mp4", "mov"):
        args += ["-movflags", "+faststart"]
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_path)]
    cmd += args
    cmd += ["-f", FORMATS[fmt]["muxer"], str(dst_tmp)]

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags,
            check=False,
        )
    except OSError as exc:
        raise RuntimeError(f"启动视频封装组件失败：{exc}") from exc

    detail = proc.stderr.decode("utf-8", "replace").strip()[-500:]
    ok = proc.returncode == 0 and dst_tmp.exists() and dst_tmp.stat().st_size > 0
    if not ok:
        dst_tmp.unlink(missing_ok=True)
        raise RuntimeError(f"封装为 {fmt.upper()} 失败：{detail or 'ffmpeg 封装失败'}")

    if token:
        token.check()
    if dst_path.exists():
        dst_path.unlink()
    dst_tmp.replace(dst_path)
    return str(dst_path.resolve())
