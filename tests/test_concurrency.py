import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from state_store import atomic_write_text, transaction  # noqa: E402


class ConcurrentStateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / ".one-chat"

    def hub(self, command, *args):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "hub.py"), command, "--root", str(self.root), *args],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def simultaneously(self, commands):
        start = Barrier(len(commands))

        def execute(args):
            start.wait(timeout=30)
            return self.hub(*args)

        with ThreadPoolExecutor(max_workers=len(commands)) as pool:
            return list(pool.map(execute, commands))

    def test_simultaneous_commands_keep_every_acknowledged_change(self):
        self.hub("init", "--name", "Test", "--harness", "codex")
        titles = [f"Task {index:02d}" for index in range(12)]
        replies = self.simultaneously([("thread-add", "--title", title) for title in titles])
        ids = [json.loads(reply)["id"] for reply in replies]
        self.assertEqual(len(set(ids)), len(titles))

        notes = [f"Decision about {title}" for title in titles[:6]]
        self.simultaneously(
            [("remember", "--section", "decisions", "--text", note) for note in notes]
            + [("thread-update", thread_id, "--status", "done") for thread_id in ids[6:]]
        )
        threads = json.loads(self.hub("status", "--json"))["threads"]
        self.assertEqual({row["id"]: row["title"] for row in threads}, dict(zip(ids, titles)))
        self.assertEqual({row["id"] for row in threads if row["status"] == "done"}, set(ids[6:]))
        memory = (self.state / "MEMORY.md").read_text(encoding="utf-8")
        dashboard = (self.state / "dashboard.html").read_text(encoding="utf-8")
        for note in notes:
            self.assertEqual(memory.count(note), 1)
            self.assertIn(note, dashboard)
        for title in titles:
            self.assertIn(title, dashboard)

    def test_failure_rolls_back_repeated_and_new_writes(self):
        memory = self.state / "MEMORY.md"
        with transaction(self.state):
            atomic_write_text(memory, "before")
        with self.assertRaises(RuntimeError):
            with transaction(self.state):
                atomic_write_text(memory, "intermediate")
                atomic_write_text(memory, "after")
                atomic_write_text(self.state / "new.json", "{}")
                raise RuntimeError("interrupted")
        self.assertEqual(memory.read_text(encoding="utf-8"), "before")
        self.assertFalse((self.state / "new.json").exists())

    def test_next_cli_command_recovers_after_process_exit(self):
        self.hub("init", "--name", "Test", "--harness", "codex")
        expected = (self.state / "threads.json").read_bytes()
        code = """
import os
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from state_store import atomic_write_text, transaction
state = Path(sys.argv[2])
with transaction(state):
    atomic_write_text(state / "threads.json", "interrupted")
    atomic_write_text(state / "new.json", "{}")
    os._exit(42)
"""
        child = subprocess.run(
            [sys.executable, "-B", "-c", code, str(SCRIPTS), str(self.state)],
            cwd=self.root, capture_output=True, timeout=30,
        )
        self.assertEqual(child.returncode, 42, child.stderr)
        self.assertEqual((self.state / "threads.json").read_bytes(), b"interrupted")
        self.assertEqual(json.loads(self.hub("status", "--json"))["threads"], [])
        self.assertEqual((self.state / "threads.json").read_bytes(), expected)
        self.assertFalse((self.state / "new.json").exists())

    def test_nested_directory_locks_are_independent(self):
        inner = self.state / "film"
        with transaction(self.state):
            with transaction(inner):
                atomic_write_text(inner / "project.json", "{}")
            atomic_write_text(self.state / "registry.json", "[]")
        self.assertEqual((self.state / "registry.json").read_bytes(), b"[]")
        self.assertEqual((inner / "project.json").read_bytes(), b"{}")
