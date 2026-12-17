"""一键FTP服务器 · 核心逻辑（纯标准库）。

配置校验、端口可用性探测、局域网地址提示；真正起服务用可选 pyftpdlib。
不写死任何本机绝对路径，根目录由用户选。
"""
from __future__ import annotations

import socket
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    root: str = ""
    port: int = 2121
    user: str = "guest"
    password: str = ""
    readonly: bool = True

    def validate(self) -> list[str]:
        errs = []
        if not self.root or not Path(self.root).is_dir():
            errs.append("共享文件夹不存在，请重新选择")
        if not (1 <= self.port <= 65535):
            errs.append("端口要在 1~65535 之间")
        if self.port < 1024:
            errs.append("1024 以下端口需要管理员权限，建议用 2121")
        if not self.user:
            errs.append("账号不能为空")
        return errs

    def perm(self) -> str:
        """pyftpdlib 权限串：只读 elradfmw（不含写），读写再加 adMw。"""
        return "elradfmw" if self.readonly else "elradfmwMTadw"


def port_free(port: int, host: str = "0.0.0.0") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def pick_port(preferred: int = 2121, tries: int = 20) -> int | None:
    for p in range(preferred, preferred + tries):
        if port_free(p):
            return p
    return None


def lan_ip() -> str:
    """查本机局域网 IP（UDP connect 不发包），失败退回 127.0.0.1。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("223.5.5.5", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def client_hint(cfg: Config) -> str:
    return f"ftp://{lan_ip()}:{cfg.port}/  （账号 {cfg.user}，{'只读' if cfg.readonly else '可上传'}）"

