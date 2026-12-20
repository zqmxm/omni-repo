from __future__ import annotations

import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import requests

from ..core.config import APP_VERSION, writable_root

ALLOWED_PREFIXES = ("src/", "rules/", "config/", "flows/")


@dataclass
class UpdateInfo:
    version: str
    package_url: str
    sha256: str
    notes: str = ""
    source: str = ""


def version_tuple(value: str) -> tuple[int, int, int]:
    parts = [int(x) for x in str(value).strip().lstrip("v").split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Updater:
    def __init__(self, config: dict, logger=None):
        self.config = config
        self.logger = logger
        self.root = writable_root()

    def _log(self, level: str, event: str, **data) -> None:
        if self.logger:
            self.logger.log(level, event, **data)

    def check(self) -> UpdateInfo | None:
        candidates: list[UpdateInfo] = []
        try:
            info = self._check_github()
            if info:
                candidates.append(info)
        except Exception as exc:
            self._log("WARN", "update_check_github_failed", error=str(exc))
        try:
            info = self._check_custom()
            if info:
                candidates.append(info)
        except Exception as exc:
            self._log("WARN", "update_check_custom_failed", error=str(exc))
        newer = [x for x in candidates if version_tuple(x.version) > version_tuple(APP_VERSION)]
        if not newer:
            return None
        return max(newer, key=lambda x: version_tuple(x.version))

    def _check_github(self) -> UpdateInfo | None:
        repo = str(self.config.get("github_repo") or "").strip()
        app = str(self.config.get("github_app_name") or "").strip()
        if not repo or not app:
            return None
        url = f"https://api.github.com/repos/{repo}/releases?per_page=30"
        releases = requests.get(url, timeout=10).json()
        prefix = f"{app}-v"
        for release in releases:
            tag = str(release.get("tag_name") or "")
            if not tag.startswith(prefix):
                continue
            version = tag[len(prefix):].split("-")[0]
            assets = release.get("assets", [])
            manifest = next((a for a in assets if a["name"].endswith("manifest.json")), None)
            package = next((a for a in assets if a["name"].endswith(".zip")), None)
            if not manifest or not package:
                continue
            info = UpdateInfo(version=version, package_url=package["browser_download_url"],
                              sha256="", notes=str(release.get("body") or "")[:500], source="github")
            return info
        return None

    def _check_custom(self) -> UpdateInfo | None:
        base = str(self.config.get("custom_patch_url") or "").strip().rstrip("/")
        if not base:
            return None
        manifest_url = base + "/manifest.json" if not base.endswith("manifest.json") else base
        data = requests.get(manifest_url, timeout=8).json()
        package = str(data.get("package") or "")
        if not package:
            return None
        package_url = package if package.startswith("http") else base.rsplit("/", 1)[0] + "/" + package
        return UpdateInfo(
            version=str(data.get("version") or "0.0.0"),
            package_url=package_url,
            sha256=str(data.get("sha256") or ""),
            notes=str(data.get("notes") or ""),
            source="custom",
        )

    def maybe_auto_update(self, force: bool = False) -> dict | None:
        if not force and not self.config.get("auto_update", True):
            return None
        info = self.check()
        if not info:
            return None
        if not force and not self.config.get("unattended", True):
            return {"pending": True, "version": info.version, "notes": info.notes}
        return self.apply(info)

    def apply(self, info: UpdateInfo) -> dict:
        self._log("INFO", "update_download_start", version=info.version, source=info.source)
        resp = requests.get(info.package_url, timeout=60)
        resp.raise_for_status()
        data = resp.content
        if info.sha256 and sha256_bytes(data).lower() != info.sha256.lower():
            raise RuntimeError("补丁包 SHA256 不匹配，已拒绝应用")

        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            if "manifest.json" not in names:
                raise RuntimeError("补丁包缺少 manifest.json")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            manifest_hash = str(manifest.get("sha256") or "")
            if manifest_hash and sha256_bytes(data).lower() != manifest_hash.lower():
                raise RuntimeError("manifest 校验值不匹配，已拒绝应用")
            files = manifest.get("files", [])
            safe_files = self._safe_files(files, names)
            if not safe_files:
                raise RuntimeError("补丁包没有可应用的白名单文件")

            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup_dir = self.root / "backups" / stamp
            applied: list[Path] = []
            try:
                for rel in safe_files:
                    target = self.root / rel
                    if target.exists():
                        backup = backup_dir / rel
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, backup)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(rel))
                    applied.append(target)
                    expected = next((f.get("sha256") for f in files if f.get("path") == rel), "")
                    if expected and sha256_bytes(target.read_bytes()).lower() != str(expected).lower():
                        raise RuntimeError(f"文件校验失败：{rel}")
                    if rel.endswith(".py"):
                        compile(target.read_text(encoding="utf-8"), rel, "exec")
                self._stage_exe(zf, manifest)
                (backup_dir / "applied.json").write_text(
                    json.dumps({"version": info.version, "files": safe_files}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception as exc:
                for target in reversed(applied):
                    backup = backup_dir / target.relative_to(self.root)
                    if backup.exists():
                        shutil.copy2(backup, target)
                    else:
                        target.unlink(missing_ok=True)
                self._log("ERROR", "update_rollback", error=str(exc))
                raise RuntimeError(f"补丁应用失败，已回滚：{exc}")

        self._log("INFO", "update_applied", version=info.version, files=safe_files)
        return {"ok": True, "version": info.version, "files": safe_files, "backup": str(backup_dir)}

    @staticmethod
    def _safe_files(files: list[dict], zip_names: list[str]) -> list[str]:
        safe = []
        for item in files:
            rel = str(item.get("path") or "").replace("\\", "/").lstrip("./")
            if not rel.startswith(ALLOWED_PREFIXES):
                continue
            if ".." in rel.split("/") or rel not in zip_names:
                continue
            safe.append(rel)
        return safe

    def _stage_exe(self, zf: zipfile.ZipFile, manifest: dict) -> None:
        exe_name = str(manifest.get("exe") or "")
        if not exe_name or exe_name not in zf.namelist():
            return
        pending = self.root / "pending"
        pending.mkdir(parents=True, exist_ok=True)
        target = pending / Path(exe_name).name
        target.write_bytes(zf.read(exe_name))
        (pending / "pending_update.json").write_text(
            json.dumps({"exe": target.name, "version": manifest.get("version", "")},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
