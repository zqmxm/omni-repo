import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import APP_VERSION
from diagnostics import export_diagnostics, redact_url


class DiagnosticsTests(unittest.TestCase):
    def test_redact_url(self):
        self.assertEqual(
            redact_url("https://user:pass@example.com/hook?token=abc123"),
            "https://***@example.com/hook?token=***",
        )

    def test_export_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "config").mkdir()
            (root / "rules").mkdir()
            (root / "flows").mkdir()

            (root / "logs" / "run_20261217.jsonl").write_text(
                json.dumps({"time": "2026-12-17T23:00:00", "level": "INFO",
                            "event": "app_start", "data": {"version": "1.0.2"}}) + "\n" +
                json.dumps({"time": "2026-12-17T23:01:00", "level": "ERROR",
                            "event": "step_failed", "data": {"error": "未找到元素"}}) + "\n",
                encoding="utf-8",
            )
            (root / "config" / "user.json").write_text(
                json.dumps({
                    "webhook_url": "https://user:pass@example.com/hook?token=abc123",
                    "custom_patch_url": "https://patch.example.com/p?key=mysecret",
                    "debug_port": 9222,
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "rules" / "errors.json").write_text("{}", encoding="utf-8")
            (root / "flows" / "最近教学.json").write_text("{}", encoding="utf-8")

            target = export_diagnostics(
                {"debug_port": 9222}, root=root, dest=root / "diag.zip")

            self.assertTrue(target.is_file())
            with zipfile.ZipFile(target) as zf:
                names = zf.namelist()
                self.assertIn("manifest.json", names)
                self.assertIn("运行日志.txt", names)
                self.assertIn("错误日志.txt", names)
                self.assertIn("诊断摘要.txt", names)
                self.assertIn("logs/run_20261217.jsonl", names)

                run_text = zf.read("运行日志.txt").decode("utf-8")
                self.assertIn("app_start", run_text)
                self.assertIn("step_failed", run_text)

                error_text = zf.read("错误日志.txt").decode("utf-8")
                self.assertIn("step_failed", error_text)
                self.assertNotIn("app_start", error_text)

                manifest = json.loads(zf.read("manifest.json"))
                self.assertEqual(manifest["error_count"], 1)
                self.assertEqual(manifest["version"], APP_VERSION)

                summary = zf.read("诊断摘要.txt").decode("utf-8")
                self.assertIn("step_failed", summary)

                config_text = zf.read("config/user.json").decode("utf-8")
                self.assertNotIn("pass@example.com", config_text)
                self.assertNotIn("abc123", config_text)
                self.assertNotIn("mysecret", config_text)
                self.assertIn("***", config_text)


if __name__ == "__main__":
    unittest.main()
