import io
import json
import os
import sys
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
