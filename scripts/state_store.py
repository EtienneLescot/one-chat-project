"""Serialize hub commands and recover interrupted edits to the project files."""

from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator


_DATABASE = ".state.sqlite3"
_current: ContextVar[tuple[Path, sqlite3.Connection] | None] = ContextVar(
    "hub_transaction", default=None
)


def _replace(path: Path, data: bytes) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", suffix=path.suffix, dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _document(directory: Path, name: str) -> Path:
    # A recovered journal must never direct writes outside this state directory.
    path = directory / name
    if path.name != name or path.suffix not in {".json", ".md", ".html"} or path.is_symlink():
        raise ValueError(f"Invalid state document: {name!r}")
    return path


def atomic_write_text(path: Path, content: str) -> None:
    """Keep the original bytes until the enclosing command succeeds."""
    active = _current.get()
    if active is not None:
        directory, db = active
        if path.parent.resolve() != directory:
            raise ValueError(f"Write outside the active transaction: {path}")
        path = _document(directory, path.name)
        previous = path.read_bytes() if path.exists() else None
        # Autocommit persists the undo record before publishing the replacement.
        db.execute("INSERT OR IGNORE INTO undo VALUES (?, ?)", (path.name, previous))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    _replace(path, content.encode("utf-8"))


def _recover(directory: Path, db: sqlite3.Connection) -> None:
    # Leave all rows intact until recovery is complete, even if recovery itself
    # gets interrupted. A NULL original means the command created the file.
    if not db.execute("SELECT 1 FROM undo LIMIT 1").fetchone():
        return
    for name, previous in db.execute("SELECT name, original FROM undo"):
        path = _document(directory, name)
        if previous is None:
            path.unlink(missing_ok=True)
        elif not path.exists() or path.read_bytes() != previous:
            _replace(path, previous)
    db.execute("DELETE FROM undo")


@contextmanager
def transaction(directory: Path) -> Iterator[None]:
    """Lock one state directory across the full read/modify/write operation.

    JSON and Markdown remain authoritative. SQLite holds undo records only
    between the first write and the successful completion of the command.
    """
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    database = directory / _DATABASE
    if database.is_symlink():
        raise ValueError(f"Invalid state database: {database}")
    with closing(sqlite3.connect(str(database), timeout=30, isolation_level=None)) as db:
        # Acquire first, then retain the lock across undo journal commits.
        # A waiter in exclusive mode can otherwise hold a shared lock that
        # prevents other connections from acquiring the exclusive one.
        db.execute("BEGIN EXCLUSIVE")
        db.execute("PRAGMA locking_mode = EXCLUSIVE")
        db.execute("PRAGMA secure_delete = ON")
        db.execute("CREATE TABLE IF NOT EXISTS undo (name TEXT PRIMARY KEY, original BLOB)")
        db.commit()
        _recover(directory, db)
        token = _current.set((directory, db))
        try:
            yield
            if db.total_changes:
                db.execute("DELETE FROM undo")
        except BaseException:
            _recover(directory, db)
            raise
        finally:
            _current.reset(token)
