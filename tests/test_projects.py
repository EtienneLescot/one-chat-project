import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import hub  # noqa: E402


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "state"
        env = mock.patch.dict(os.environ, {
            "ONE_CHAT_HOME": str(self.home),
            "CODEX_THREAD_ID": "codex-main",
            "ANTIGRAVITY_LS_ADDRESS": "",
            "ANTIGRAVITY_CONVERSATION_ID": "",
            "ANTIGRAVITY_PROJECT_ID": "",
        })
        env.start()
        self.addCleanup(env.stop)
        cwd = mock.patch.object(Path, "cwd", return_value=self.root)
        cwd.start()
        self.addCleanup(cwd.stop)

    def hub(self, *args, ok=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = hub.main(list(args))
        self.assertEqual(code, 0 if ok else 1, (out.getvalue(), err.getvalue()))
        return out.getvalue() if ok else err.getvalue()

    def test_projectless_chat_can_create_resume_and_rename_across_clients(self):
        self.hub("init", "--name", "Film", "--goal", "Edit trailer", "--icon", "🎥")
        status = json.loads(self.hub("status", "--context"))
        project = status["project"]
        self.assertEqual(project["coordinator_id"], "codex-main")
        self.assertEqual(project["folders"], [])
        self.assertFalse((self.root / ".one-chat").exists())
        self.assertIn("no workspace", self.hub("sync", "--project", "Film"))
        self.hub("thread-add", "--project", project["id"], "--title", "Storyboard")
        self.hub("init", "--name", "Film", "--harness", "antigravity", "--coordinator-id", "agy")
        self.hub("init", "--project", "film", "--name", "Exolune", "--harness", "codex")
        fresh = json.loads(self.hub("status", "--project", "Exolune", "--context"))
        self.assertEqual(fresh["project"]["id"], project["id"])
        self.assertEqual(fresh["project"]["goal"], "Edit trailer")
        self.assertEqual(fresh["project"]["coordinators"], {"codex": "codex-main", "antigravity": "agy"})
        self.assertIn("🎥 Exolune", fresh["memory"])
        self.assertEqual(fresh["threads"][0]["title"], "Storyboard")
        self.assertEqual(len(json.loads(self.hub("projects", "--json"))), 1)

    def test_several_projects_in_same_chat_require_a_clear_target(self):
        self.hub("init", "--name", "Concert")
        self.hub("thread-add", "--project", "Concert", "--title", "Live recording")
        self.hub("init", "--name", "Film")
        self.hub("status", ok=False)
        self.hub("init", "--project", "Film", "--name", "CONCERT", ok=False)
        self.hub("init", "--project", "../unknown", ok=False)
        self.assertNotIn("Live recording", self.hub("status", "--project", "Film"))
        self.assertIn("Live recording", self.hub("status", "--project", "Concert"))

    def test_folder_changes_and_same_branch_in_two_repositories(self):
        paths = [self.root / name for name in ("studio", "music")]
        for folder in paths:
            folder.mkdir()
        self.hub("init", "--name", "Film", "--folder", str(paths[0]), "--folder", str(paths[1]))
        self.hub("init", "--project", "Film", "--folder", str(paths[0]))
        self.assertTrue(all(not list(folder.iterdir()) for folder in paths))

        def fake_git(folder, args):
            output = ""
            if args[0] == "worktree":
                output = (f"worktree {folder}\nbranch refs/heads/main\n\n"
                          f"worktree {folder}/wt\nbranch refs/heads/edit\n\n")
            return mock.Mock(stdout=output, returncode=0)

        with mock.patch.object(hub, "_run_git", side_effect=fake_git):
            self.hub("sync", "--project", "Film")
            self.hub("sync", "--project", "Film")
        status = json.loads(self.hub("status", "--project", "Film", "--context"))
        self.assertEqual(len(status["threads"]), 2)
        self.assertEqual(len(status["project"]["folders"]), 2)
        self.hub("init", "--project", "Film", "--detach-folder", str(paths[1]))
        self.assertTrue(paths[1].exists())
        self.assertEqual(json.loads(self.hub("projects", "--json"))[0]["folders"], [str(paths[0].resolve())])

    def test_host_links_are_idempotent_and_keep_observed_origin(self):
        self.hub("init", "--name", "Film")
        native_id = "01234567-89ab-cdef-0123-456789abcdef"
        add = ("thread-add", "--project", "Film", "--title", "Sound", "--harness-id", native_id)
        record = json.loads(self.hub(*add, "--observed"))
        self.assertEqual(record["origin"], "sidebar-sync")
        self.assertEqual(record["status"], "waiting")
        self.assertEqual(json.loads(self.hub(*add)), record)
        self.hub("thread-add", "--project", "Film", "--title", "Lighting", "--harness-id", "worker-name")
        self.hub("thread-update", "T-002", "--project", "Film", "--harness-id", native_id, ok=False)
        project = json.loads(self.hub("projects", "--json"))[0]
        for filename in ("dashboard.html", "DASHBOARD.md"):
            text = (self.home / "projects" / project["id"] / filename).read_text(encoding="utf-8")
            self.assertEqual(text.count("codex://threads/" + native_id), 1)
            self.assertNotIn("codex://threads/worker-name", text)

    def test_local_hub_is_still_addressable_without_a_global_catalog(self):
        self.hub("init", "--root", str(self.root), "--name", "Legacy")
        self.hub("thread-add", "--title", "Local job")
        self.assertIn("Local job", self.hub("status"))
        self.assertFalse(self.home.exists())
        self.hub("init", "--name", "Global")
        self.assertNotIn("Local job", self.hub("status", "--project", "Global"))


if __name__ == "__main__":
    unittest.main()
