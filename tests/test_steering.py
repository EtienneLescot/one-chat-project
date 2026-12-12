import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import steering  # noqa: E402
import hub  # noqa: E402


class ProfileTests(unittest.TestCase):
    def test_default_settings_targets(self):
        profile = Path("profile")
        platforms = {
            "win32": profile / "Roaming",
            "linux": profile / ".config",
            "darwin": profile / "Library" / "Application Support",
        }
        with mock.patch.object(Path, "home", return_value=profile):
            self.assertEqual(
                steering.settings_path("antigravity-cli"),
                profile / ".gemini" / "antigravity-cli" / "settings.json",
            )
            for platform, base in platforms.items():
                with mock.patch.object(sys, "platform", platform):
                    with mock.patch.dict(os.environ, {"APPDATA": str(profile / "Roaming"), "XDG_CONFIG_HOME": ""}):
                        self.assertEqual(
                            steering.settings_path("codex-vscode"),
                            base / "Code" / "User" / "settings.json",
                        )


class SteeringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.settings = self.root / "profile" / "settings.json"
        self.settings.parent.mkdir()
        self.home = self.root / "one-chat"
        env = mock.patch.dict(os.environ, {"ONE_CHAT_HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        default = mock.patch.object(steering, "settings_path", return_value=self.settings)
        default.start()
        self.addCleanup(default.stop)

    def call(self, action, client="codex-vscode", *, ok=True, profile=None):
        argv = [action, "--client", client]
        if profile:
            argv.extend(["--settings", str(profile)])
        out = io.StringIO()
        with redirect_stdout(out):
            code = steering.main(argv)
        self.assertNotIn("SECRET", out.getvalue())
        self.assertEqual(code, 0 if ok else 1, out.getvalue())
        return json.loads(out.getvalue())

    def test_status_is_read_only_for_every_client(self):
        with mock.patch.object(steering.webbrowser, "open") as launch:
            for client in steering.GUIDANCE:
                status = self.call("status", client)
                self.assertIn("guidance", status)
                if client in steering.PREFERENCES:
                    self.assertFalse(status["enabled"])
                elif client == "codex-cli":
                    self.assertTrue(status["enabled"])
                else:
                    self.assertIsNone(status["enabled"])
            launch.assert_not_called()
        self.assertFalse(self.settings.exists())
        self.assertFalse(self.home.exists())

    def activate_project(self, name, client, *extra):
        argv = ["init", "--name", name, "--client", client, *extra]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(hub.main(argv), 0)
        return out.getvalue()

    def test_project_mode_sets_up_the_active_profile_once_and_honors_restore(self):
        original = b'{"chatgpt.followUpQueueMode":"queue","other":"SECRET"}'
        self.settings.write_bytes(original)
        result = self.activate_project("Film", "codex-vscode")
        self.assertIn('"enabled": true', result)
        self.assertNotIn("SECRET", result)
        self.assertTrue(self.call("status")["enabled"])
        self.call("restore")
        for project in ("Film", "Concert"):
            self.assertNotIn("Follow-ups:", self.activate_project(project, "codex-vscode"))
            self.assertEqual(self.settings.read_bytes(), original)
        other = self.root / "other" / "settings.json"
        self.activate_project("Film", "codex-vscode", "--settings", str(other))
        self.assertTrue(self.call("status", profile=other)["enabled"])
        self.assertEqual(self.settings.read_bytes(), original)

    def test_existing_enable_then_manual_queue_is_preserved(self):
        self.settings.write_bytes(b'{"queuedMessages":"send-immediately"}')
        output = self.activate_project("Film", "antigravity-cli")
        self.assertIn('"changed": false', output)
        self.settings.write_bytes(b'{"queuedMessages":"queue"}')
        self.activate_project("Film", "antigravity-cli")
        self.assertFalse(self.call("status", "antigravity-cli")["enabled"])

    def test_desktop_setup_happens_once_across_projects_with_no_false_confirmation(self):
        with mock.patch.object(steering.webbrowser, "open", return_value=True) as launch:
            first = self.activate_project("Film", "codex-desktop")
            self.assertIn('"setup": "check-ui"', first)
            self.assertIn('"enabled": null', first)
            self.assertNotIn("Follow-ups:", self.activate_project("Film", "codex-desktop"))
            self.assertNotIn("Follow-ups:", self.activate_project("Concert", "codex-desktop"))
            launch.assert_called_once_with("codex://settings")
            self.assertIn('"setup": "check-ui"', self.activate_project("Film", "antigravity-app"))
            self.assertNotIn("Follow-ups:", self.activate_project("Film", "antigravity-app"))
            self.assertIn('"mode": "native"', self.activate_project("Film", "codex-cli"))
            launch.assert_called_once()

    def test_failed_setup_keeps_work_available_and_can_retry(self):
        self.settings.write_bytes(b'{"malformed":"SECRET"')
        out = self.activate_project("Film", "antigravity-cli")
        self.assertIn('"error"', out)
        self.assertNotIn("SECRET", out)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(hub.main(["status", "--project", "Film"]), 0)
        self.settings.write_bytes(b'{}')
        self.assertIn('"enabled": true', self.activate_project("Film", "antigravity-cli"))

    def test_plain_init_and_failed_activation_never_touch_the_client(self):
        with mock.patch.object(steering, "execute") as configure:
            with redirect_stdout(io.StringIO()), mock.patch.object(sys, "stderr", io.StringIO()):
                self.assertEqual(hub.main(["init", "--name", "Film", "--harness", "codex"]), 0)
                self.assertEqual(hub.main(["init", "--name", "Film", "--client", "codex-desktop",
                                           "--folder", str(self.root / "missing")]), 1)
                self.assertEqual(hub.main(["init", "--name", "Film", "--client", "codex-vscode",
                                           "--harness", "antigravity"]), 1)
            configure.assert_not_called()
        self.assertFalse(self.settings.exists())

    def test_desktop_launch_requires_open_and_reports_failure(self):
        with mock.patch.object(steering.webbrowser, "open", return_value=True) as launch:
            self.call("apply", "codex-desktop", ok=False)
            self.call("open", "antigravity-app", ok=False)
            launch.assert_not_called()
            result = self.call("open", "codex-desktop")
            launch.assert_called_once_with("codex://settings")
            self.assertIsNone(result["enabled"])
            launch.return_value = False
            result = self.call("open", "codex-desktop", ok=False)
            self.assertEqual(result["settings_url"], "codex://settings")

    def test_antigravity_new_settings_can_be_restored(self):
        result = self.call("apply", "antigravity-cli")
        self.assertTrue(result["changed"])
        self.assertEqual(json.loads(self.settings.read_bytes()), {"queuedMessages": "send-immediately"})
        self.assertFalse(self.call("apply", "antigravity-cli")["changed"])
        self.call("restore", "antigravity-cli")
        self.assertFalse(self.settings.exists())

    def test_antigravity_restores_only_the_preference(self):
        self.settings.write_bytes(b'{"token":"SECRET", "queuedMessages":"queue"}')
        self.call("apply", "antigravity-cli")
        prior = steering.receipt_path("antigravity-cli", self.settings)
        self.assertEqual(json.loads(prior.read_bytes()), {"previous": "queue", "created": False})
        amended = b'{"queuedMessages":"send-immediately","unrelated":123}'
        self.settings.write_bytes(amended)
        self.call("restore", "antigravity-cli")
        self.assertEqual(self.settings.read_bytes(), amended.replace(b"send-immediately", b"queue"))
        self.assertFalse(prior.exists())

    def test_vscode_preserves_comments_bom_nested_keys_and_crlf(self):
        contents = (
            b'\xef\xbb\xbf{\r\n  // "chatgpt.followUpQueueMode": "queue"\r\n'
            b'  "other": {"chatgpt.followUpQueueMode":"queue","array":[1,2,],},\r\n'
            b'  "url":"https://SECRET/*string*/[,]",\r\n'
            b'  "chatgpt.followUpQueueMode" /* mode */: "queue",\r\n}\r\n'
        )
        self.settings.write_bytes(contents)
        result = self.call("apply")
        self.assertTrue(result["enabled"])
        self.assertEqual(self.settings.read_bytes(), contents.replace(b'*/: "queue"', b'*/: "steer"'))
        self.assertFalse(self.call("apply")["changed"])
        self.call("restore")
        self.assertEqual(self.settings.read_bytes(), contents)

    def test_new_entry_round_trip(self):
        for contents in [b"{}", b'{"a":1}', b"{\n  // SECRET\n}\n", b'{\r\n  "a":1,\r\n}\r\n']:
            with self.subTest(contents=contents):
                self.settings.write_bytes(contents)
                self.call("apply")
                self.assertTrue(self.call("status")["can_restore"])
                self.call("restore")
                self.assertEqual(self.settings.read_bytes(), contents)

    def test_external_reordering_and_later_edits_survive_restore(self):
        self.call("apply")
        for content in (
            b'{"a":1, "chatgpt.followUpQueueMode":"steer"}',
            b'{"a":1, "chatgpt.followUpQueueMode":"steer", /*keep*/}',
        ):
            self.settings.write_bytes(content)
            self.call("restore")
            self.assertEqual(steering.parse(self.settings.read_text(), True)[0], {"a": 1})
            if b"/*keep*/" in content:
                self.assertIn("/*keep*/", self.settings.read_text())
            self.call("apply")

    def test_explicit_profile_receipts_are_distinct(self):
        other = self.root / "other" / "settings.json"
        self.call("apply", profile=other)
        self.assertFalse(self.call("status")["can_restore"])
        self.call("restore", ok=False)
        self.assertTrue(other.is_file())
        self.call("restore", profile=other)
        self.assertFalse(other.exists())

    def test_legacy_value_already_steers_and_external_changes_are_respected(self):
        self.call("apply")
        value = b'{"chatgpt.followUpQueueMode":"interrupt"}'
        self.settings.write_bytes(value)
        self.assertTrue(self.call("status")["enabled"])
        self.assertFalse(self.call("apply")["changed"])
        self.call("restore", ok=False)
        self.assertEqual(self.settings.read_bytes(), value)

    def test_unsupported_settings_fail_closed(self):
        for contents in (
            b'\xff', b'[]', b'{,}', b'{"token":"SECRET', b'{"a":0,"a":1}',
            b'{"chatgpt.followUpQueueMode":"SECRET"}', b'{"x":NaN}',
        ):
            self.settings.write_bytes(contents)
            self.call("apply", ok=False)
            self.assertEqual(self.settings.read_bytes(), contents)
        self.settings.write_bytes(b'{/* SECRET */}')
        self.call("apply", "antigravity-cli", ok=False)
        self.assertEqual(self.settings.read_bytes(), b'{/* SECRET */}')

    def test_change_during_apply_is_detected_before_replacement(self):
        self.settings.write_bytes(b'{"a":1}')
        original_replace = steering.replace

        def intervene(path, original, updated):
            if path == self.settings:
                self.settings.write_bytes(b'{"a":2}')
            original_replace(path, original, updated)

        with mock.patch.object(steering, "replace", side_effect=intervene):
            self.call("apply", ok=False)
        self.assertEqual(self.settings.read_bytes(), b'{"a":2}')
        self.assertFalse(steering.receipt_path("codex-vscode", self.settings).exists())
        self.call("apply")
        self.call("restore")
        self.assertEqual(self.settings.read_bytes(), b'{"a":2}')


if __name__ == "__main__":
    unittest.main()
