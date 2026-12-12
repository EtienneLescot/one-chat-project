"""Editable project decisions and a reference-only resource library."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit


WriteText = Callable[[Path, str], None]
RESOURCE_KINDS = ("source", "deliverable")


def register_commands(subparsers) -> None:
    remember = subparsers.choices["remember"]
    remember.add_argument("--key", help="Stable project-wide key, e.g. teaser.duration")

    forget = subparsers.add_parser("forget", help="Retire a keyed note, retaining its history")
    forget.add_argument("--key", required=True)
    forget.add_argument("--source", default="", help="Origin thread ID or 'user'")

    history = subparsers.add_parser("memory-history", help="List superseded or retired notes")
    history.add_argument("--key", help="Limit results to a single key")

    add = subparsers.add_parser("resource-add", help="Reference a file, folder or web URL")
    add.add_argument("--kind", required=True, choices=RESOURCE_KINDS)
    add.add_argument("--title", required=True)
    add.add_argument("--location", required=True, help="Local path or HTTP(S) URL")
    add.add_argument("--source", default="", help="Origin thread ID or 'user'")

    resources = subparsers.add_parser("resources", help="Find project references by title")
    resources.add_argument("--kind", choices=RESOURCE_KINDS)
    resources.add_argument("--query", default="", help="Case-insensitive title substring")

    for parser in (forget, history, add, resources):
        parser.set_defaults(project_context=True)


def _read_records(path: Path, fields: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not all(
        isinstance(item, dict) and all(isinstance(item.get(field), str) for field in fields)
        for item in records
    ):
        raise ValueError(f"Invalid record list in {path}")
    return records


def load_resources(sdir: Path) -> list[dict[str, str]]:
    return _read_records(sdir / "resources.json", ("title", "kind", "location"))


def _single_line(value: str, field: str) -> str:
    if not value.strip() or len(value.splitlines()) != 1 or "\x00" in value:
        raise ValueError(f"{field} must be a non-empty single line")
    return value.strip()


def _location(value: str) -> str:
    value = _single_line(value, "Location")
    path = Path(value)
    if not path.drive:
        url = urlsplit(value)
        if url.scheme:
            if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
                raise ValueError("Provide a local path or an HTTP(S) URL without credentials")
            return value
    return str(path.expanduser().resolve(strict=True))


def _find_note(lines: list[str], key: str) -> tuple[int, str] | None:
    heading = ""
    previous = None
    for index, line in enumerate(lines):
        if line.startswith("## "):
            heading = line[3:].strip()
        if line.lstrip().startswith(f"- [key:{key}]"):
            if previous is not None:
                raise ValueError(f"Duplicate key {key} in MEMORY.md. Resolve it before editing.")
            previous = (index, heading)
    return previous


def _edit_note(
    args: argparse.Namespace,
    sdir: Path,
    sections: dict[str, str],
    write_text: WriteText,
    source: str,
    now: str,
) -> None:
    path = sdir / "MEMORY.md"
    content = path.read_text(encoding="utf-8") if path.exists() else "# Project memory\n"
    lines = content.splitlines()
    previous = _find_note(lines, args.key)
    marker = f"- [key:{args.key}]"

    retiring = args.command == "forget"
    if retiring and previous is None:
        print(f"No active note for {args.key}.")
        return
    target = None if retiring else sections[args.section]
    note = ""
    if target is not None:
        text = _single_line(args.text, "Text")
        note = f"({source}) {text}" if source else text

    if previous is not None:
        index, old_heading = previous
        line = lines[index]
        if old_heading == target:
            body = line.lstrip()[len(marker):].strip()
            if re.sub(r"^\[\d{4}-\d{2}-\d{2}\] ", "", body) == note:
                print(f"Skipped duplicate memory for {args.key}.")
                return
        history_path = sdir / "memory-history.json"
        history = _read_records(history_path, ("key", "previous"))
        history.append({
            "key": args.key,
            "section": old_heading,
            "previous": line,
            "action": "retired" if retiring else "replaced",
            "source": source,
            "changed_at": now,
        })
        write_text(history_path, json.dumps(history, indent=2, ensure_ascii=False) + "\n")
        del lines[index]

    if target is None:
        message = f"Retired {args.key}."
    else:
        bullet = f"{marker} [{now[:10]}] {note}"
        if previous is not None and previous[1] == target:
            lines.insert(previous[0], bullet)
        else:
            header = f"## {target}"
            if header not in lines:
                lines.extend(["", header])
            lines.insert(lines.index(header) + 1, bullet)
        message = f"Recorded {args.key} in '{target}'."

    write_text(path, "\n".join(lines) + "\n")
    print(message)


def execute(
    args: argparse.Namespace, sdir: Path, sections: dict[str, str], write_text: WriteText
) -> int:
    """Run inside the hub's project transaction after initialization."""
    now = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    source = _single_line(args.source, "Source") if getattr(args, "source", "") else ""
    if getattr(args, "key", None) is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", args.key):
        raise ValueError("Use lowercase letters, digits, dots, underscores or hyphens for the key")

    if args.command in ("remember", "forget"):
        _edit_note(args, sdir, sections, write_text, source, now)
        return 0
    if args.command == "memory-history":
        results = _read_records(sdir / "memory-history.json", ("key", "previous"))
        if args.key:
            results = [item for item in results if item["key"] == args.key]
    elif args.command == "resource-add":
        title = _single_line(args.title, "Title")
        location = _location(args.location)
        resources = load_resources(sdir)
        record = {
            "kind": args.kind, "title": title, "location": location,
            "source": source, "updated_at": now,
        }
        for item in resources:
            if (item["kind"], item["title"], item["location"]) == (args.kind, title, location):
                print(json.dumps(item, ensure_ascii=False))
                return 0
        resources.insert(0, record)
        write_text(sdir / "resources.json", json.dumps(resources, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps(record, ensure_ascii=False))
        return 0
    elif args.command == "resources":
        results = [
            item for item in load_resources(sdir)
            if (not args.kind or args.kind == item["kind"])
            and args.query.strip().casefold() in item["title"].casefold()
        ]
    else:
        raise ValueError(f"Unknown project context command: {args.command}")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0
