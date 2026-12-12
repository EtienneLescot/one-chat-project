import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HUB = Path(__file__).resolve().parent.parent / "scripts" / "hub.py"


class ProjectContextTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / ".one-chat"
        self.memory = self.state / "MEMORY.md"
        self.hub("init", "--name", "Film", "--harness", "codex")

    def hub(self, command, *args, error=False, global_project=False):
        selector = ["--root", str(self.root)]
        if global_project:
            selector = [] if command == "init" else ["--project", "Film"]
        result = subprocess.run(
            [sys.executable, "-B", str(HUB), command, *selector, *args],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=30,
            env=dict(os.environ, ONE_CHAT_HOME=str(self.root / "catalog")),
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_revision_and_retirement_preserve_unkeyed_and_hand_edited_notes(self):
        self.hub("remember", "--section", "decisions", "--text", "Film duration is 90 minutes")
        key = ["--key", "teaser.duration"]
        self.hub("remember", *key, "--section", "decisions", "--text", "90 seconds")
        edited = self.memory.read_text(encoding="utf-8").replace("90 seconds", "85 seconds")
        self.memory.write_text(edited + "\n## Cast\n- Zoë\n", encoding="utf-8")
        for _ in range(2):
            self.hub("remember", *key, "--section", "decisions", "--text", "60 seconds", "--source", "user")
        active = self.memory.read_text(encoding="utf-8")
        self.assertIn("Film duration is 90 minutes", active)
        self.assertIn("## Cast\n- Zoë", active)
        self.assertNotIn("85 seconds", active)
        self.assertEqual(active.count("60 seconds"), 1)
        self.assertIn("60 seconds", (self.state / "dashboard.html").read_text(encoding="utf-8"))
        for _ in range(2):
            self.hub("forget", *key, "--source", "user")
        history = json.loads(self.hub("memory-history", *key))
        self.assertEqual([item["action"] for item in history], ["replaced", "retired"])
        self.assertIn("85 seconds", history[0]["previous"])
        self.assertIn("(user) 60 seconds", history[1]["previous"])
        self.assertEqual(json.loads(self.hub("memory-history", "--key", "other")), [])
        for file in ("MEMORY.md", "dashboard.html"):
            self.assertNotIn("60 seconds", (self.state / file).read_text(encoding="utf-8"))

    def test_moving_a_key_and_refusing_ambiguous_edits(self):
        key = ["--key", "style"]
        self.hub("remember", *key, "--section", "context", "--text", "Documentary")
        self.hub("remember", *key, "--section", "conventions", "--text", "Documentary")
        active = self.memory.read_text(encoding="utf-8")
        self.assertEqual(active.count("[key:style]"), 1)
        self.assertIn("Documentary", active.split("## Active Context")[0])
        self.memory.write_text(active + "- [key:style] Other style\n", encoding="utf-8")
        before = self.memory.read_bytes()
        self.assertIn("Duplicate key", self.hub("forget", *key, error=True))
        self.hub("remember", "--section", "context", "--key", "bad]", "--text", "Invalid", error=True)
        self.assertEqual(self.memory.read_bytes(), before)

    def test_lookup_retain_versions_and_avoid_copying_files(self):
        file = self.root / "Draft 1.txt"
        file.write_text("Contents stay outside the hub", encoding="utf-8")
        title = ["--title", "Scénario"]
        for _ in range(2):
            self.hub("resource-add", *title, "--kind", "deliverable", "--location", file.name)
        url = "https://example.org/Draft-2"
        self.hub("resource-add", *title, "--kind", "deliverable", "--location", url, "--source", "T-001")
        self.hub("resource-add", *title, "--kind", "source", "--location", ".")
        matches = json.loads(self.hub("resources", "--query", "ÉNA", "--kind", "deliverable"))
        self.assertEqual([item["location"] for item in matches], [url, str(file.resolve())])
        self.assertEqual(matches[0]["source"], "T-001")
        records = json.loads(self.hub("resources"))
        self.assertEqual(len(records), 3)
        self.assertEqual(json.loads(self.hub("status", "--json", "--context"))["resources"], records)
        self.assertEqual(json.loads(self.hub("resources", "--query", "audio")), [])
        self.assertFalse((self.state / file.name).exists())
        self.assertNotIn("Contents stay", (self.state / "resources.json").read_text(encoding="utf-8"))
        html = (self.state / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{file.resolve().as_uri()}"', html)
        self.assertIn(f'href="{url}"', html)
        self.assertIn("Scénario", (self.state / "DASHBOARD.md").read_text(encoding="utf-8"))

    def test_reject_bad_locations_and_preserve_damaged_registry(self):
        args = ["resource-add", "--title", "Draft", "--kind", "source", "--location"]
        for location in ("missing.txt", "javascript:alert(1)", "https://user:pass@example.org"):
            self.hub(*args, location, error=True)
        path = self.state / "resources.json"
        self.assertFalse(path.exists())
        path.write_text("{}", encoding="utf-8")
        self.hub(*args, ".", error=True)
        self.assertEqual(path.read_text(encoding="utf-8"), "{}")

    def test_global_project_with_same_name_keeps_its_own_context(self):
        self.hub("init", "--name", "Film", "--harness", "codex", global_project=True)
        self.hub(
            "remember", "--section", "decisions", "--key", "title", "--text", "Moon",
            global_project=True,
        )
        self.hub("forget", "--key", "title", global_project=True)
        self.hub(
            "resource-add", "--kind", "source", "--title", "Moon", "--location", "https://example.org",
            global_project=True,
        )
        for command in ("memory-history", "resources"):
            self.assertEqual(json.loads(self.hub(command)), [])
            self.assertEqual(len(json.loads(self.hub(command, global_project=True))), 1)
