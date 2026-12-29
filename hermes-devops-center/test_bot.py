import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import bot


class HermesBotBlackboxTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.repo_dir = self.root / "repo"
        self.docs_dir = self.repo_dir / "docs"
        self.logs_dir = self.root / "logs"
        self.docs_dir.mkdir(parents=True)
        self.logs_dir.mkdir(parents=True)
        (self.docs_dir / "TEST_REPORT.md").write_text("# Test Report\nOK", encoding="utf-8")
        (self.repo_dir / ".env").write_text("SECRET=123", encoding="utf-8")
        (self.logs_dir / "hermes-state.json").write_text("{}", encoding="utf-8")
        backups = self.repo_dir / "backups"
        backups.mkdir()
        (backups / "hosts.bak").write_text("127.0.0.1", encoding="utf-8")

        self.state_file = self.logs_dir / "state.json"
        self.cfg = {
            "TELEGRAM_BOT_TOKEN": "dummy-token",
            "TELEGRAM_ADMIN_USER_ID": "123456789",
            "GITLAB_URL": "https://gitlab.example.local",
            "GITLAB_TOKEN": "dummy-gl",
            "GITLAB_NAMESPACE": "edonusa",
            "PROMETHEUS_URL": "http://127.0.0.1:9090",
            "REPO_DIR": self.repo_dir,
            "AGY_BIN": "/bin/true",
            "KUBECONFIG": "/tmp/nonexistent",
            "ALLOWED_FILE_ROOTS": [self.repo_dir, self.root],
        }

    def tearDown(self):
        self.tmpdir.cleanup()

    # BB-AUTH-01..04
    def test_auth_access_control(self):
        self.assertTrue(bot.is_authorized("123456789", "123456789"))
        self.assertTrue(bot.is_authorized(123456789, "123456789"))
        self.assertFalse(bot.is_authorized("999999999", "123456789"))
        self.assertFalse(bot.is_authorized(None, "123456789"))
        self.assertFalse(bot.is_authorized("", "123456789"))
        self.assertFalse(bot.is_authorized("", ""))

    # BB-CODE-01 & BB-CODE-02
    def test_code_empty_and_concurrency_lock(self):
        res_empty = bot.dispatch_message("123456789", 1, "/code   ", self.cfg, self.state_file)
        self.assertEqual(res_empty, "Format: /code <instruksi coding>")

        bot.Antigravity_LOCK.acquire()
        try:
            res_locked = bot.dispatch_message("123456789", 1, "/code buat script test", self.cfg, self.state_file)
            self.assertIn("concurrency=1", res_locked)
        finally:
            bot.Antigravity_LOCK.release()

    # BB-APPR-01
    def test_approve_unqueued_and_invalid(self):
        res1 = bot.dispatch_message("123456789", 1, "/approve push:ai/nonexistent", self.cfg, self.state_file)
        res2 = bot.dispatch_message("123456789", 1, "/approve hapus-semua", self.cfg, self.state_file)
        self.assertIn("tidak ditemukan", res1.lower())
        self.assertIn("tidak ditemukan", res2.lower())

    # BB-FILE-01..06
    def test_files_and_getfile_security(self):
        res_list = bot.dispatch_message("123456789", 1, "/files docs", self.cfg, self.state_file)
        self.assertIn("1. docs/TEST_REPORT.md", res_list)

        state = bot.load_state(self.state_file)
        sent = []
        res_by_path = bot.handle_getfile(["docs/TEST_REPORT.md"], 1, self.cfg, state, doc_sender=lambda c, p: sent.append(p.name))
        res_by_num = bot.handle_getfile(["1"], 1, self.cfg, state, doc_sender=lambda c, p: sent.append(p.name))
        res_file_uri = bot.handle_getfile([f"file://{self.repo_dir}/docs/TEST_REPORT.md"], 1, self.cfg, state, doc_sender=lambda c, p: sent.append(p.name))
        self.assertIn("TEST_REPORT.md", res_by_path)
        self.assertIn("TEST_REPORT.md", res_by_num)
        self.assertIn("TEST_REPORT.md", res_file_uri)
        self.assertEqual(sent, ["TEST_REPORT.md", "TEST_REPORT.md", "TEST_REPORT.md"])

        self.assertIn("Format:", bot.handle_getfile([], 1, self.cfg, state))
        self.assertIn("tidak ditemukan", bot.handle_getfile(["docs/tidak-ada.txt"], 1, self.cfg, state).lower())

        # Path traversal
        _, err_trav1 = bot.resolve_safe_path("../../etc/passwd", [self.repo_dir])
        _, err_trav2 = bot.resolve_safe_path("/etc/shadow", [self.repo_dir])
        self.assertIn("ditolak", err_trav1.lower())
        self.assertIn("ditolak", err_trav2.lower())

        # Secret denylist
        for secret_rel in [".env", "logs/hermes-state.json", "backups/hosts.bak"]:
            _, err_sec = bot.resolve_safe_path(secret_rel, [self.repo_dir, self.root])
            self.assertIn("denylist", err_sec.lower(), msg=f"Failed to block {secret_rel}")

        # Oversize > 20 MB
        big_file = self.repo_dir / "big.bin"
        big_file.write_bytes(b"0")
        real_stat = os.stat

        class FakeStat:
            st_size = 21 * 1024 * 1024
            st_mode = 0o100644

        with mock.patch.object(Path, "stat", return_value=FakeStat()):
            _, err_big = bot.resolve_safe_path("big.bin", [self.repo_dir])
            self.assertIn("20 mb", err_big.lower())

    # BB-GL-01..04
    def test_gitlab_commands_validation_and_gates(self):
        self.assertIn("tidak valid", bot.handle_newrepo(["Repo_Salah!"], self.cfg).lower())
        self.assertIn("Format:", bot.handle_newrepo([], self.cfg))
        self.assertIn("Nama project tidak valid", bot.handle_pipelines(["nama_salah!"], self.cfg))

        def fake_api_live(method, path, cfg, payload=None):
            if "pipelines?" in path:
                return 200, [{"id": 8109, "status": "success", "ref": "main", "web_url": "https://gl/8109"}]
            if "/jobs" in path:
                return 200, [{"id": 99, "name": "deploy-production", "status": "success"}]
            return 200, {}

        pipes_out = bot.handle_pipelines(["devops-webapp-ha"], self.cfg, api_fn=fake_api_live)
        self.assertIn("#8109 [SUCCESS]", pipes_out)

        prod_out = bot.handle_deploy_prod(["devops-webapp-ha"], self.cfg, api_fn=fake_api_live)
        self.assertIn("bukan status manual", prod_out.lower())

    # BB-HELP-01..03
    def test_help_and_unknown(self):
        for cmd in ["/start", "/help", " /help "]:
            res = bot.dispatch_message("123456789", 1, cmd, self.cfg, self.state_file)
            self.assertIn("Perintah tersedia:", res)
        for bad in ["/unknowncmd", "halo"]:
            res = bot.dispatch_message("123456789", 1, bad, self.cfg, self.state_file)
            self.assertIn("Perintah tidak dikenal", res)

    # BB-LOGS-01..04
    def test_logs_validation(self):
        self.assertEqual(bot.handle_logs([]), "Format: /logs <namespace> <deployment>")
        self.assertEqual(bot.handle_logs(["production"]), "Format: /logs <namespace> <deployment>")
        self.assertIn("tidak valid", bot.handle_logs(["default", "../etc/passwd"]).lower())
        with mock.patch("bot.run_cmd", return_value=(0, "nginx line 1", "")):
            self.assertEqual(bot.handle_logs(["production", "devops-webapp-ha"]), "nginx line 1")
        with mock.patch("bot.run_cmd", return_value=(1, "", 'deployments.apps "deploy-fiktif" not found')):
            self.assertIn("not found", bot.handle_logs(["dev", "deploy-fiktif"]).lower())

    # BB-MDL-01..03
    def test_model_selection(self):
        state = bot.default_state()
        listed = bot.handle_model([], state, self.state_file)
        self.assertIn("1. gemini-4-neon-medium (aktif)", listed)
        self.assertIn(bot.MODELS[0], bot.handle_model(["1"], state, self.state_file))
        self.assertIn(bot.MODELS[5], bot.handle_model(["6"], state, self.state_file))
        for bad in ["0", "7", "abc"]:
            self.assertIn("tidak valid", bot.handle_model([bad], state, self.state_file).lower())

    # BB-PODS-01..05
    def test_pods_validation_and_filter(self):
        with mock.patch("bot.run_cmd", return_value=(0, "dev pod-1 Running pod-muhammadridho-worker\nkube-system pod-x worker2", "")):
            out = bot.handle_pods([])
            self.assertIn("pod-1", out)
            self.assertNotIn("worker2", out)
        for bad in ["prod;rm", "PROD_UPPER", "--help"]:
            self.assertIn("tidak valid", bot.handle_pods([bad]).lower())

    # BB-RST-01..04
    def test_restart_allowlist_and_confirm(self):
        res_ask = bot.dispatch_message("123456789", 1, "/restart production devops-webapp-ha", self.cfg, self.state_file)
        self.assertIn("Balas 1", res_ask)
        res_cancel = bot.dispatch_message("123456789", 1, "2", self.cfg, self.state_file)
        self.assertEqual(res_cancel, "Aksi dibatalkan.")

        res_deny = bot.dispatch_message("123456789", 1, "/restart kube-system coredns", self.cfg, self.state_file)
        self.assertIn("tidak diizinkan", res_deny.lower())

        self.assertIn("Format:", bot.dispatch_message("123456789", 1, "/restart", self.cfg, self.state_file))
        self.assertIn("Format:", bot.dispatch_message("123456789", 1, "/restart dev a b", self.cfg, self.state_file))
        self.assertIn("Perintah tidak dikenal", bot.dispatch_message("123456789", 1, "/restartfoo production app", self.cfg, self.state_file))

    # BB-RES-01..04
    def test_resume_and_new(self):
        state = bot.default_state()
        self.assertIn("`last`", bot.handle_resume(["last"], state, self.state_file, sessions=[]))
        self.assertIn("`off`", bot.handle_new(state, self.state_file))
        uid = "1246cd55-4bee-4fb5-9ac5-ce166bc41b3e"
        self.assertIn(uid, bot.handle_resume([uid], state, self.state_file, sessions=[]))
        self.assertIn("tidak valid", bot.handle_resume(["0"], state, self.state_file, sessions=[uid]).lower())
        self.assertIn("tidak valid", bot.handle_resume(["999"], state, self.state_file, sessions=[uid]).lower())
        self.assertIn("tidak valid", bot.handle_resume(["¹"], state, self.state_file, sessions=[uid]).lower())

    # BB-STAT-01..02 & BB-ALRT-01..02
    def test_status_and_alerts(self):
        with mock.patch("bot.run_cmd", return_value=(0, "master Ready\nworker2 NotReady", "")):
            out = bot.handle_status([])
            self.assertIn("master Ready", out)
            self.assertNotIn("worker2", out)
        self.assertIn("Perintah tidak dikenal", bot.handle_status(["detail"]))

        class FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return json.dumps({"data": {"alerts": []}}).encode("utf-8")

        self.assertIn("Tidak ada alert aktif", bot.handle_alerts(self.cfg, opener=lambda r, timeout=8: FakeResp()))
        self.assertIn("Format: /alerts [test]", bot.handle_alerts(self.cfg, opener=lambda r, timeout=8: FakeResp(), args=["bad"]))

        class PostResp:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return b""

        test_cfg = dict(self.cfg, ALERTMANAGER_URL="http://127.0.0.1:9093")
        self.assertIn("ManualAlertTest", bot.handle_alerts(test_cfg, opener=lambda r, timeout=8: PostResp(), args=["test"]))

        def fail_open(r, timeout=8):
            raise urllib.error.URLError("connection refused")

        self.assertIn("Gagal menghubungi Prometheus", bot.handle_alerts(self.cfg, opener=fail_open))

    # BB-WEB-05 Message chunking
    def test_send_message_chunking(self):
        for length, expected in [(0, 1), (3900, 1), (3901, 2), (7805, 3)]:
            sent = []
            count = bot.send_message(1, "x" * length, token="t", sender_fn=lambda m, p: sent.append(p["text"]))
            self.assertEqual(count, expected)
            self.assertEqual(len(sent), expected)

    def test_natural_language_deploy_repo_and_cancel(self):
        msg = "tolong deploy ke server source code dari repo ini https://github.com/example-org/demo-app"
        res = bot.dispatch_message("123456789", 1, msg, self.cfg, self.state_file)
        self.assertIn("demo-app", res)
        self.assertIn("Balas 1", res)
        cancel = bot.dispatch_message("123456789", 1, "2", self.cfg, self.state_file)
        self.assertEqual(cancel, "Aksi dibatalkan.")


if __name__ == "__main__":
    unittest.main()
