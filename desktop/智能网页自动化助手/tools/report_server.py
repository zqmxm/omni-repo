#!/usr/bin/env python3
"""可选自建日志上报 / 补丁分发服务。

用法：python tools/report_server.py 18761
端点：
  POST /log                 接收 JSON 日志并写入 logs/server_YYYYMMDD.jsonl
  GET  /health              健康检查
  GET  /patch/manifest.json 返回补丁清单
  GET  /patch/<文件名>      返回 patches 目录下的文件
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
PATCH_DIR = ROOT / "patches"


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self._json(200, {"ok": True, "time": datetime.now().isoformat(timespec="seconds")})
            return
        if path.startswith("/patch/"):
            name = unquote(path[len("/patch/"):])
            target = (PATCH_DIR / name).resolve()
            if not str(target).startswith(str(PATCH_DIR.resolve())) or not target.is_file():
                self._json(404, {"error": "not found"})
                return
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        if path != "/log":
            self._json(404, {"error": "not found"})
            return
        size = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(size)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            self._json(400, {"error": f"invalid json: {exc}"})
            return
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        target = LOG_DIR / f"server_{datetime.now():%Y%m%d}.jsonl"
        with target.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._json(200, {"ok": True})

    def log_message(self, fmt, *args):  # noqa: A002
        return


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18761
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"日志/补丁服务已启动：http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
