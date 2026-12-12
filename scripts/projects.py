"""Resolve project identity independently of chat, workspace and Git checkout."""
from __future__ import annotations

import argparse
import json
import os
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from state_store import transaction


def catalog() -> Path:
    base = os.environ.get("ONE_CHAT_HOME") or "~/.one-chat"
    return Path(base).expanduser().resolve() / "projects"


def coordinator_id(harness: str) -> str:
    if harness == "codex":
        return os.environ.get("CODEX_THREAD_ID", "").strip()
    if harness == "antigravity":
        return os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    return ""


def entries() -> list[dict[str, Any]]:
    # The directories are the index. A second projects.json can drift after a crash.
    result = []
    base = catalog()
    for path in sorted(base.glob("*/project.json")):
        if path.parent.is_symlink() or path.parent.resolve().parent != base:
            continue
        with transaction(path.parent):
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("id") != path.parent.name:
            raise ValueError(f"Project ID does not match directory: {path}")
        if not isinstance(data.get("name"), str):
            raise ValueError(f"Project has an invalid name: {path}")
        result.append(data)
    return result


def list_projects(args: argparse.Namespace) -> int:
    items = entries()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        for item in items:
            print(f"{item['id']}  {item['name']}  ({len(item.get('folders', []))} folders)")
        if not items:
            print("No global projects yet.")
    return 0


def _key(text: str) -> str:
    return unicodedata.normalize("NFC", text.strip()).casefold()


def resolve(args: argparse.Namespace, harness: str) -> Path:
    """Only init creates global projects. Never treat a project name as a path."""
    if args.root is not None:
        return Path(args.root).expanduser().resolve() / ".one-chat"

    creating = args.command == "init"
    local = Path.cwd() / ".one-chat"
    if args.project is None and not creating and (local / "project.json").is_file():
        return local

    selector = (args.project or "").strip()
    if args.project is not None and not selector:
        raise ValueError("Choose a non-empty project name or ID.")
    name = args.name.strip() if creating else ""
    # Frequent calls from an active coordinator already know the ID.
    if not creating and len(selector) == 36:
        try:
            path = catalog() / str(uuid.UUID(selector))
        except ValueError:
            pass
        else:
            if path.resolve().parent == catalog() and not path.is_symlink() and path.is_dir():
                return path
    items = entries()
    if selector or name:
        matches = [item for item in items if item["id"] == selector]
        if not matches:
            matches = [item for item in items if _key(item["name"]) == _key(selector or name)]
        if not matches and creating and not selector:
            return catalog() / str(uuid.uuid4())
    else:
        cid = coordinator_id(harness)
        matches = [
            item for item in items
            if cid and item.get("coordinators", {}).get(harness) == cid
        ]
    if len(matches) != 1:
        raise ValueError("Select a project with --project NAME_OR_ID (see 'projects'), "
                         "create one with 'init --name NAME', or use --root for local state.")
    project_id = matches[0]["id"]
    if name and any(item["id"] != project_id and _key(item["name"]) == _key(name) for item in items):
        raise ValueError(f"A project named {name!r} already exists.")
    return catalog() / project_id


def update_metadata(project: dict[str, Any], args: argparse.Namespace) -> None:
    harness = project["harness"]
    identities = project.setdefault("coordinators", {})
    cid = args.coordinator_id.strip() or coordinator_id(harness)
    if cid:
        identities[harness] = cid
    project["coordinator_id"] = identities.get(harness, "")
    if args.goal is not None:
        project["goal"] = args.goal.strip()
    folders = [Path(path) for path in project.get("folders", [])]
    for raw in args.folder:
        folder = Path(raw).expanduser().resolve()
        if not folder.is_dir():
            raise ValueError(f"Not a workspace directory: {folder}")
        if folder not in folders:
            folders.append(folder)
    for raw in args.detach_folder:
        folder = Path(raw).expanduser().resolve()
        if folder in folders:
            folders.remove(folder)
    project["folders"] = [str(path) for path in folders]
