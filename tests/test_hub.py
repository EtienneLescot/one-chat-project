import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import hub  # noqa: E402


def run_hub(argv: list[str], env_overrides: dict[str, str] | None = None) -> tuple[int, str, str]:
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    old_env = {}
    if env_overrides is not None:
        for k, v in env_overrides.items():
            old_env[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    try:
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            code = hub.main(argv)
    finally:
        if env_overrides is not None:
            for k, old_val in old_env.items():
                if old_val is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old_val
    return code, stdout_buf.getvalue(), stderr_buf.getvalue()


class HubTests(unittest.TestCase):
    def test_init_creates_expected_files_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_hub(
                ["init", "--root", tmp, "--name", "Alpha", "--icon", "🚀", "--harness", "codex"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("Alpha", out)

            sdir = Path(tmp) / ".one-chat"
            for fname in ("project.json", "threads.json", "MEMORY.md", "DASHBOARD.md", "dashboard.html"):
                self.assertTrue((sdir / fname).exists(), f"Missing {fname}")

            # Add a thread, then re-run init without --force: thread must be preserved.
            run_hub(["thread-add", "--root", tmp, "--title", "Keep me"])
            code2, _, err2 = run_hub(["init", "--root", tmp, "--name", "Alpha v2"])
            self.assertEqual(code2, 0, err2)

            threads_data = json.loads((sdir / "threads.json").read_text(encoding="utf-8"))
            self.assertEqual(len(threads_data["threads"]), 1)
            self.assertEqual(threads_data["threads"][0]["title"], "Keep me")
            proj_data = json.loads((sdir / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(proj_data["name"], "Alpha v2")

    def test_thread_add_sequential_and_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "Beta", "--harness", "antigravity"])
            code1, out1, _ = run_hub(
                [
                    "thread-add",
                    "--root",
                    tmp,
                    "--title",
                    "Fix UTF-8 emoji",
                    "--icon",
                    "🐛",
                    "--harness-id",
                    "conv-123",
                    "--workspace",
                    "share",
                    "--scope",
                    "src/cli.py",
                ]
            )
            self.assertEqual(code1, 0)
            t1 = json.loads(out1)
            self.assertEqual(t1["id"], "T-001")

            code2, out2, _ = run_hub(["thread-add", "--root", tmp, "--title", "Add docs", "--icon", "📝"])
            self.assertEqual(code2, 0)
            t2 = json.loads(out2)
            self.assertEqual(t2["id"], "T-002")

            code_upd, out_upd, _ = run_hub(
                [
                    "thread-update",
                    "T-001",
                    "--root",
                    tmp,
                    "--status",
                    "done",
                    "--pin",
                    "--summary",
                    "All fixed & verified.",
                ]
            )
            self.assertEqual(code_upd, 0)
            updated = json.loads(out_upd)
            self.assertEqual(updated["status"], "done")
            self.assertTrue(updated["pinned"])
            self.assertEqual(updated["summary"], "All fixed & verified.")

            code_missing, _, err_missing = run_hub(["thread-update", "T-999", "--root", tmp, "--status", "done"])
            self.assertEqual(code_missing, 1)
            self.assertIn("T-999", err_missing)

    def test_remember_appends_and_deduplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "Gamma"])
            c1, out1, _ = run_hub(
                [
                    "remember",
                    "--root",
                    tmp,
                    "--section",
                    "decisions",
                    "--text",
                    "Use stdlib only for hub.py",
                    "--source",
                    "T-001",
                ]
            )
            self.assertEqual(c1, 0)
            self.assertIn("Architecture Decisions", out1)

            c2, out2, _ = run_hub(
                [
                    "remember",
                    "--root",
                    tmp,
                    "--section",
                    "decisions",
                    "--text",
                    "Use   stdlib only for hub.py",
                    "--source",
                    "T-002",
                ]
            )
            self.assertEqual(c2, 0)
            self.assertIn("skipped duplicate", out2)

            mem = (Path(tmp) / ".one-chat" / "MEMORY.md").read_text(encoding="utf-8")
            self.assertEqual(mem.count("Use stdlib only for hub.py"), 1)

    def test_status_json_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "Delta"])
            run_hub(["thread-add", "--root", tmp, "--title", "Build API", "--pinned"])

            c_json, out_json, _ = run_hub(["status", "--root", tmp, "--json"])
            self.assertEqual(c_json, 0)
            parsed = json.loads(out_json)
            self.assertEqual(parsed["project"]["name"], "Delta")
            self.assertEqual(len(parsed["threads"]), 1)

            c_txt, out_txt, _ = run_hub(["status", "--root", tmp])
            self.assertEqual(c_txt, 0)
            self.assertIn("T-001", out_txt)
            self.assertIn("Build API", out_txt)

    def test_dashboard_escapes_html_and_links_antigravity_threads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "XSS <script>alert(1)</script>", "--harness", "antigravity"])
            run_hub(
                [
                    "thread-add",
                    "--root",
                    tmp,
                    "--title",
                    "Safe <img src=x onerror=alert(1)>",
                    "--harness-id",
                    "abc-conv-id",
                    "--summary",
                    "Tested <b>escaping</b>",
                ]
            )
            html_text = (Path(tmp) / ".one-chat" / "dashboard.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertNotIn("<img src=x onerror=alert(1)>", html_text)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)
            self.assertIn("conversation://abc-conv-id", html_text)

            md_text = (Path(tmp) / ".one-chat" / "DASHBOARD.md").read_text(encoding="utf-8")
            self.assertIn("(conversation://abc-conv-id)", md_text)

    def test_pin_antigravity_missing_env_and_mock_http(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "PinApp", "--icon", "🧭", "--harness", "antigravity"])
            code_miss, _, err_miss = run_hub(
                ["pin-antigravity", "--root", tmp],
                env_overrides={
                    "ANTIGRAVITY_LS_ADDRESS": None,
                    "ANTIGRAVITY_CSRF_TOKEN": None,
                    "ANTIGRAVITY_CONVERSATION_ID": None,
                },
            )
            self.assertEqual(code_miss, 1)
            self.assertIn("ANTIGRAVITY_LS_ADDRESS", err_miss)

            captured: dict[str, object] = {}

            class MockResp:
                status = 200

                def __enter__(self) -> "MockResp":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

                def read(self) -> bytes:
                    return b'{"conversation":{"id":"conv-hub-1"}}'

            def fake_urlopen(req: object, timeout: int = 5) -> MockResp:
                captured["url"] = req.full_url
                captured["method"] = req.get_method()
                captured["csrf"] = req.get_header("X-antigravity-csrf-token")
                captured["proto"] = req.get_header("Connect-protocol-version")
                captured["body"] = json.loads(req.data.decode("utf-8"))
                captured["timeout"] = timeout
                return MockResp()

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                code_ok, out_ok, err_ok = run_hub(
                    ["pin-antigravity", "--root", tmp],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:43210",
                        "ANTIGRAVITY_CSRF_TOKEN": "secret-token",
                        "ANTIGRAVITY_CONVERSATION_ID": "conv-hub-1",
                    },
                )

            self.assertEqual(code_ok, 0, err_ok)
            self.assertIn("Pinned & titled", out_ok)
            self.assertEqual(
                captured["url"],
                "http://127.0.0.1:43210/product.v1.ConversationService/UpdateConversation",
            )
            self.assertEqual(captured["method"], "POST")
            self.assertEqual(captured["csrf"], "secret-token")
            self.assertEqual(captured["proto"], "1")
            body = captured["body"]
            self.assertEqual(body["conversationId"], "conv-hub-1")
            self.assertTrue(body["annotations"]["pinned"])
            self.assertTrue(body["annotations"]["starred"])
            self.assertEqual(body["annotations"]["title"], "🧭 PinApp — Hub")
            self.assertEqual(body["annotations"]["tags"], ["one-chat-project", "coordinator"])

    def test_sync_git_worktrees_real_repo(self) -> None:
        with tempfile.TemporaryDirectory() as parent:
            repo = Path(parent) / "repo"
            wt_dir = Path(parent) / "wt-perf"
            repo.mkdir()

            def git(cwd: Path, *args: str) -> None:
                res = subprocess.run(
                    ["git", "-C", str(cwd), *args],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                self.assertEqual(res.returncode, 0, f"git {' '.join(args)} failed: {res.stderr}")

            git(repo, "init", "-b", "main")
            git(repo, "config", "user.name", "Test User")
            git(repo, "config", "user.email", "test@example.com")
            (repo / "README.md").write_text("hello\n", encoding="utf-8")
            git(repo, "add", "README.md")
            git(repo, "commit", "-m", "Initial commit")
            git(repo, "worktree", "add", str(wt_dir), "-b", "feat/perf-3d")
            (wt_dir / "shader.hlsl").write_text("// WIP\n", encoding="utf-8")

            run_hub(["init", "--root", str(repo), "--name", "PlanetEngine", "--harness", "codex"])
            code, out, err = run_hub(["sync", "--root", str(repo), "--sources", "git"])
            self.assertEqual(code, 0, err)
            self.assertIn("1 added", out)

            threads_data = json.loads((repo / ".one-chat" / "threads.json").read_text(encoding="utf-8"))
            self.assertEqual(len(threads_data["threads"]), 1)
            t1 = threads_data["threads"][0]
            self.assertEqual(t1["id"], "T-001")
            self.assertEqual(t1["origin"], "git-worktree")
            self.assertEqual(t1["icon"], "🌿")
            self.assertEqual(t1["status"], "active")
            self.assertEqual(t1["scope"], "feat/perf-3d")
            self.assertIn("1 uncommitted", t1["summary"])

            # Re-sync must update idempotently without duplicating.
            code2, out2, err2 = run_hub(["sync", "--root", str(repo), "--sources", "git"])
            self.assertEqual(code2, 0, err2)
            self.assertIn("0 added, 1 updated", out2)
            threads_data2 = json.loads((repo / ".one-chat" / "threads.json").read_text(encoding="utf-8"))
            self.assertEqual(len(threads_data2["threads"]), 1)

    def test_sync_antigravity_mock_and_sandbox_graceful_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(
                [
                    "init",
                    "--root",
                    tmp,
                    "--name",
                    "SyncApp",
                    "--harness",
                    "antigravity",
                    "--coordinator-id",
                    "coord-self",
                ]
            )

            class MockListResp:
                status = 200

                def __enter__(self) -> "MockListResp":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

                def read(self) -> bytes:
                    payload = {
                        "conversations": [
                            {
                                "id": "coord-self",
                                "annotations": {"title": "Hub"},
                                "state": {"summary": "Self", "runState": "RUN_STATE_RUNNING"},
                            },
                            {
                                "id": "conv-3d",
                                "annotations": {"title": "3D Perf", "pinned": True},
                                "state": {
                                    "summary": "Optimizing HLSL shaders",
                                    "runState": "RUN_STATE_RUNNING",
                                    "updateTime": "2026-12-11T12:00:00Z",
                                },
                            },
                            {
                                "id": "conv-old",
                                "annotations": {"archived": True},
                                "state": {"summary": "Old migration", "runState": "RUN_STATE_IDLE"},
                            },
                        ]
                    }
                    return json.dumps(payload).encode("utf-8")

            with mock.patch("urllib.request.urlopen", return_value=MockListResp()):
                code, out, err = run_hub(
                    ["sync", "--root", tmp, "--sources", "harness"],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:53671",
                        "ANTIGRAVITY_CSRF_TOKEN": "tok",
                        "ANTIGRAVITY_PROJECT_ID": "proj-1",
                        "ANTIGRAVITY_CONVERSATION_ID": "coord-self",
                    },
                )
                self.assertEqual(code, 0, err)
                self.assertIn("2 added", out)

                # Re-sync must not duplicate.
                code2, out2, _ = run_hub(
                    ["sync", "--root", tmp, "--sources", "harness"],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:53671",
                        "ANTIGRAVITY_CSRF_TOKEN": "tok",
                        "ANTIGRAVITY_PROJECT_ID": "proj-1",
                        "ANTIGRAVITY_CONVERSATION_ID": "coord-self",
                    },
                )
                self.assertEqual(code2, 0)
                self.assertIn("0 added, 2 updated", out2)

            threads = json.loads((Path(tmp) / ".one-chat" / "threads.json").read_text(encoding="utf-8"))["threads"]
            self.assertEqual(len(threads), 2)
            self.assertEqual(threads[0]["harness_thread_id"], "conv-3d")
            self.assertEqual(threads[0]["status"], "running")
            self.assertEqual(threads[0]["origin"], "sidebar-sync")
            self.assertEqual(threads[1]["status"], "archived")

            html_text = (Path(tmp) / ".one-chat" / "dashboard.html").read_text(encoding="utf-8")
            self.assertIn("conversation://conv-3d", html_text)
            self.assertIn("💬 Observed", html_text)

            # Now simulate Terminal Sandbox HTTP 403 error.
            def raise_403(req: object, timeout: int = 5) -> None:
                raise urllib.error.HTTPError(
                    req.full_url,
                    403,
                    "Forbidden",
                    hdrs=None,
                    fp=io.BytesIO(b"Port 53671 not allowed for HTTP"),
                )

            with mock.patch("urllib.request.urlopen", side_effect=raise_403):
                c_hard, _, e_hard = run_hub(
                    ["sync", "--root", tmp, "--sources", "harness"],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:53671",
                        "ANTIGRAVITY_CSRF_TOKEN": "tok",
                    },
                )
                self.assertEqual(c_hard, 1)
                self.assertIn("Sandbox Mode", e_hard)
                self.assertIn("@mention", e_hard)

                # In --sources auto mode, git sync keeps working and command exits 0 cleanly.
                c_auto, out_auto, e_auto = run_hub(
                    ["sync", "--root", tmp, "--sources", "auto"],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:53671",
                        "ANTIGRAVITY_CSRF_TOKEN": "tok",
                    },
                )
                self.assertEqual(c_auto, 0)
                self.assertIn("Sandbox Mode", e_auto)
                self.assertIn("Sync complete", out_auto)

    def test_pin_universal_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_hub(["init", "--root", tmp, "--name", "CodexRepo", "--harness", "codex"])
            code_codex, out_codex, err_codex = run_hub(["pin", "--root", tmp])
            self.assertEqual(code_codex, 0, err_codex)
            self.assertIn("Cockpit Banner", out_codex)
            self.assertIn("CodexRepo", out_codex)

            run_hub(["init", "--root", tmp, "--name", "AgyRepo", "--harness", "antigravity"])

            def raise_403(req: object, timeout: int = 5) -> None:
                raise urllib.error.HTTPError(
                    req.full_url,
                    403,
                    "Forbidden",
                    hdrs=None,
                    fp=io.BytesIO(b"Port 53671 not allowed for HTTP"),
                )

            with mock.patch("urllib.request.urlopen", side_effect=raise_403):
                code_agy, _, err_agy = run_hub(
                    ["pin", "--root", tmp],
                    env_overrides={
                        "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:53671",
                        "ANTIGRAVITY_CSRF_TOKEN": "tok",
                        "ANTIGRAVITY_CONVERSATION_ID": "conv-1",
                    },
                )
                self.assertEqual(code_agy, 1)
                self.assertIn("Sandbox Mode", err_agy)
                self.assertIn("@mention", err_agy)


if __name__ == "__main__":
    unittest.main()
