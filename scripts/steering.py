#!/usr/bin/env python3
"""Inspect or change how a supported client delivers follow-up messages."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
import webbrowser
from pathlib import Path

from state_store import atomic_write_text, transaction


GUIDANCE = {
    "codex-desktop": "Settings > General > Follow-up behavior > Steer",
    "codex-cli": "Press Enter to steer during a turn, or Tab to queue.",
    "codex-vscode": "Open User Settings (JSON) for the active VS Code profile.",
    "antigravity-app": "Search Settings for Queued Messages and select Send Immediately.",
    "antigravity-cli": "/config > Queued Messages > Send Immediately",
}
PREFERENCES = {
    "codex-vscode": ("chatgpt.followUpQueueMode", "steer"),
    "antigravity-cli": ("queuedMessages", "send-immediately"),
}
SETTINGS_URL = "codex://settings"


class SettingsError(Exception):
    """A message safe to display without exposing the settings contents."""


def settings_path(client: str) -> Path:
    if client == "antigravity-cli":
        return Path.home() / ".gemini" / "antigravity-cli" / "settings.json"
    if sys.platform == "win32":
        if not os.environ.get("APPDATA"):
            raise SettingsError("APPDATA is unavailable. Specify --settings for the VS Code profile.")
        base = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "Code" / "User" / "settings.json"


def steering_dir() -> Path:
    home = Path(os.environ.get("ONE_CHAT_HOME") or Path.home() / ".one-chat")
    return home.expanduser().resolve() / "steering"


def receipt_path(client: str, path: Path) -> Path:
    identity = os.path.normcase(str(path.resolve()))
    digest = hashlib.sha256(os.fsencode(identity)).hexdigest()
    return steering_dir() / f"{client}-{digest}.json"


# Mask JSONC comments and trailing commas while keeping original character offsets.
# String tokens take precedence so URLs, escaped quotes and "//" survive intact.
STRING = r'"(?:[^"\\]|\\.)*"'
COMMENTS = re.compile(STRING + r"|//[^\r\n]*|/\*[\s\S]*?\*/")
TRAILING = re.compile(STRING + r"|,(?=\s*[}\]])")
TOKEN = re.compile(r"\S")


def mask(match: re.Match) -> str:
    token = match.group()
    if token == "," and match.string[:match.start()].rstrip().endswith(("[", "{")):
        raise SettingsError("A settings entry is missing before a comma.")
    return token if token.startswith('"') else " " * len(token)


def unique_keys(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise SettingsError("Duplicate JSON keys. Resolve them in the client before applying.")
    return result


def reject_nonfinite(_value: str) -> None:
    raise SettingsError("Non-standard numeric value in settings.json.")


def parse(text: str, jsonc: bool) -> tuple[dict, str]:
    plain = TRAILING.sub(mask, COMMENTS.sub(mask, text)) if jsonc else text
    data = json.loads(plain, object_pairs_hook=unique_keys, parse_constant=reject_nonfinite)
    if not isinstance(data, dict):
        raise SettingsError("Expected a JSON object in settings.json.")
    return data, plain


def edit(text: str, key: str, value: str | None, jsonc: bool) -> str:
    """Patch one top-level entry, leaving other keys and JSONC comments in place."""
    data, plain = parse(text, jsonc)
    start = plain.index("{") + 1
    if key not in data:
        entry = json.dumps(key) + ": " + json.dumps(value)
        if data:
            entry += ","
        newline = "\r\n" if "\r\n" in text else "\n"
        if "\n" in text[start:plain.rindex("}")]:
            entry = newline + "  " + entry
        edited = text[:start] + entry + text[start:]
    else:
        # Walk top-level pairs with the JSON decoder to skip nested settings.
        decoder = json.JSONDecoder()
        cursor = start
        previous_comma = None
        while True:
            name_start = TOKEN.search(plain, cursor).start()
            name, name_end = decoder.raw_decode(plain, name_start)
            colon = plain.index(":", name_end)
            value_start = TOKEN.search(plain, colon + 1).start()
            _, end = decoder.raw_decode(plain, value_start)
            if name == key:
                break
            previous_comma = plain.index(",", end)
            cursor = previous_comma + 1
        if value is not None:
            edited = text[:value_start] + json.dumps(value) + text[end:]
        else:
            if text[name_start:end] != plain[name_start:end]:
                raise SettingsError("Inline comments in this preference require manual restoration.")
            # Remove either the following comma or the previous one, retaining comments.
            following = TOKEN.search(COMMENTS.sub(mask, text), end).start()
            prefix, suffix = text[:name_start], text[end:]
            if text[following] == ",":
                suffix = text[end:following] + text[following + 1:]
            elif previous_comma is not None:
                prefix = text[:previous_comma] + text[previous_comma + 1:name_start]
            if previous_comma is None:
                prefix = re.sub(r"\r?\n  \Z", "", prefix)
            edited = prefix + suffix
    if value is None:
        data.pop(key)
    else:
        data[key] = value
    if parse(edited, jsonc)[0] != data:
        raise SettingsError("The edit could not be verified. Use the client's settings UI.")
    return edited


def read(path: Path) -> bytes | None:
    if path.is_symlink():
        raise SettingsError("Use the real settings file path instead of a symbolic link.")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def replace(path: Path, original: bytes | None, updated: bytes) -> None:
    """Avoid partial writes and refuse to overwrite a file changed since inspection."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(dir=path.parent)
    temp = Path(filename)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(updated)
        if original is not None:
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
        if read(path) != original:
            raise SettingsError("Settings changed during the operation. Check status and retry.")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def configure(action: str, client: str, path: Path, receipt: Path) -> dict:
    key, immediate = PREFERENCES[client]
    original = read(path)
    bom = b"\xef\xbb\xbf" if original and original.startswith(b"\xef\xbb\xbf") else b""
    text = original.decode("utf-8-sig") if original is not None else "{\n}\n"
    jsonc = client == "codex-vscode"
    data, _ = parse(text, jsonc)
    enabled_values = [immediate, "interrupt"] if jsonc else [immediate]
    if key in data and data[key] not in ["queue", *enabled_values]:
        raise SettingsError("Unrecognized preference value. Check the client settings manually.")
    current = data.get(key)
    result = {
        "mode": "settings",
        "settings": str(path),
        "key": key,
        "value": current,
        "enabled": current in enabled_values,
        "changed": False,
        "can_restore": current == immediate and receipt.is_file(),
    }
    if action == "status" or (action == "apply" and result["enabled"]):
        return result

    record = read(receipt)
    if action == "apply":
        target = immediate
        prior = {"previous": current, "created": original is None}
    else:
        if record is None:
            raise SettingsError("No previous setting was recorded for this profile.")
        prior = json.loads(record, object_pairs_hook=unique_keys)
        if (
            not isinstance(prior, dict)
            or "previous" not in prior
            or prior["previous"] not in (None, "queue")
            or not isinstance(prior.get("created"), bool)
        ):
            raise SettingsError("Invalid restoration record. Check the preference manually.")
        target = prior["previous"]
        if current == target:
            receipt.unlink()
            result["can_restore"] = False
            return result
        if current != immediate:
            raise SettingsError("Preference changed independently. No settings were overwritten.")

    updated = bom + edit(text, key, target, jsonc).encode("utf-8")
    if action == "apply":
        # Persist only the original preference, never a copy of the user's settings.
        saved = json.dumps(prior).encode("utf-8")
        replace(receipt, record, saved)
        try:
            replace(path, original, updated)
        except (OSError, SettingsError):
            if record is None:
                receipt.unlink()
            else:
                replace(receipt, saved, record)
            raise
    elif prior["created"] and updated == b"{\n}\n":
        if read(path) != original:
            raise SettingsError("Settings changed during restoration. Check status and retry.")
        path.unlink()
        updated = None
    else:
        replace(path, original, updated)
    if read(path) != updated:
        raise SettingsError("The client rewrote settings. Check the current preference.")
    if action == "restore":
        receipt.unlink()
    result.update(value=target, enabled=target == immediate, changed=True, can_restore=action == "apply")
    return result


def run(action: str, client: str, settings: Path | None) -> dict:
    if client in PREFERENCES:
        if action == "open":
            raise SettingsError("Use status to locate the client settings file.")
        path = settings.expanduser() if settings else settings_path(client)
        if path.name != "settings.json":
            raise SettingsError("Specify the client's settings.json file.")
        receipt = receipt_path(client, path)
        if action == "status":
            return configure(action, client, path, receipt)
        # Serialize changes across chats. Save the minimal restoration record
        # before touching settings so it survives an interrupted apply.
        with transaction(receipt.parent):
            # Keep the one-time setup record separate from the reversible edit.
            # Subsequent activations respect restores and manual changes.
            handled = receipt.with_suffix(".setup.json")
            if action == "activate" and (handled.exists() or receipt.exists()):
                return {"mode": "settings", "setup": "previously-handled"}
            result = configure("apply" if action == "activate" else action, client, path, receipt)
            if not handled.exists():
                atomic_write_text(handled, '{"handled":true}\n')
            return result
    if settings:
        raise SettingsError("This client does not expose a supported settings file.")
    if action == "activate":
        if client == "codex-cli":
            return {"mode": "native", "enabled": True}
        handled = steering_dir() / f"{client}.setup.json"
        with transaction(handled.parent):
            if handled.exists():
                return {"mode": "guided", "setup": "previously-handled"}
            # Opening the page only starts setup. The host must check the UI.
            opened = client == "codex-desktop" and webbrowser.open(SETTINGS_URL)
            atomic_write_text(handled, '{"guided":true}\n')
        return {"mode": "guided", "enabled": None, "opened": opened, "setup": "check-ui"}
    if action == "open" and client == "codex-desktop":
        if not webbrowser.open(SETTINGS_URL):
            raise SettingsError("Could not launch codex://settings. Open Settings in the app.")
    elif action != "status":
        raise SettingsError("Use the native controls for this client.")
    if client == "codex-cli":
        return {"mode": "native", "enabled": True}
    return {"mode": "guided", "enabled": None}


def execute(action: str, client: str, settings: Path | None = None) -> dict:
    result = {"client": client, "action": action, "guidance": GUIDANCE[client]}
    if client == "codex-desktop":
        result["settings_url"] = SETTINGS_URL
    try:
        result.update(run(action, client, settings))
    except SettingsError as error:
        result["error"] = str(error)
    except (ValueError, RecursionError):
        result["error"] = "Could not read the settings or restoration record as valid UTF-8 JSON."
    except (OSError, sqlite3.Error, webbrowser.Error) as error:
        result["error"] = f"File or client operation failed ({type(error).__name__}). Check permissions."
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "open", "apply", "restore", "activate"))
    parser.add_argument("--client", choices=tuple(GUIDANCE), required=True)
    parser.add_argument("--settings", type=Path, help="Override the user profile's settings.json")
    args = parser.parse_args(argv)
    result = execute(args.action, args.client, args.settings)
    print(json.dumps(result))
    return 1 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
