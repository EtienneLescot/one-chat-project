#!/usr/bin/env python3
"""One-Chat Project Hub CLI — Zero-dependency state, memory, dashboard & pinning helper."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

# Ensure emojis and UTF-8 text work cleanly on Windows PowerShell / cp1252 consoles.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

STATE_DIR_NAME = ".one-chat"
SCHEMA_VERSION = 1

VALID_STATUSES = (
    "running",
    "active",
    "waiting",
    "review",
    "done",
    "blocked",
    "archived",
)

STATUS_BADGES = {
    "running": ("🔄", "Running"),
    "active": ("🟢", "Active"),
    "waiting": ("⏸️", "Waiting"),
    "review": ("👀", "Review"),
    "done": ("✅", "Done"),
    "blocked": ("🔴", "Blocked"),
    "archived": ("📦", "Archived"),
}

ORIGIN_BADGES = {
    "git-worktree": "🌿 Worktree",
    "sidebar-sync": "💬 Observed",
}

ANTIGRAVITY_SANDBOX_HINT = (
    "Hint: Antigravity Terminal Sandbox is blocking local ConversationService calls. "
    "Disable Sandbox Mode in Antigravity Project Settings to enable auto-pinning & sidebar sync, "
    "or attach an existing conversation in chat using @mention."
)

MEMORY_SECTIONS = {
    "decisions": "Architecture Decisions",
    "conventions": "Conventions & Constraints",
    "context": "Active Context",
    "lessons": "Lessons Learned",
}


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def today_str() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def state_dir(root: Path) -> Path:
    return root / STATE_DIR_NAME


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=path.suffix, dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def detect_harness(requested: str) -> str:
    if requested and requested != "auto":
        return requested
    if os.environ.get("ANTIGRAVITY_LS_ADDRESS") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID"):
        return "antigravity"
    if os.environ.get("CODEX_HOME") or os.environ.get("CODEX_SANDBOX"):
        return "codex"
    if os.environ.get("OPENCODE") or os.environ.get("OPENCODE_CONFIG"):
        return "opencode"
    if os.environ.get("DSH_HOME") or os.environ.get("DEEPSEEK_HARNESS"):
        return "deepseek-harness"
    if os.environ.get("CLAUDECODE"):
        return "claude-code"
    return "generic"


def claude_code_surface() -> str:
    """Return 'desktop' inside the Claude Code desktop app, else 'cli'."""
    return "desktop" if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "") == "claude-desktop" else "cli"


def detect_coordinator_id() -> str:
    """Best-effort ID of the conversation running the hub, from harness env vars."""
    for var in ("ANTIGRAVITY_CONVERSATION_ID", "CLAUDE_CODE_HOST_SESSION_ID", "CLAUDE_CODE_SESSION_ID"):
        value = os.environ.get(var, "").strip()
        if value:
            return value
    return ""


def default_memory_markdown(project_name: str, icon: str) -> str:
    lines = [f"# {icon} {project_name} — Shared Project Memory", ""]
    for heading in MEMORY_SECTIONS.values():
        lines.append(f"## {heading}")
        lines.append("")
    return "\n".join(lines)


def ensure_initialized(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    sdir = state_dir(root)
    proj_path = sdir / "project.json"
    threads_path = sdir / "threads.json"
    if not proj_path.exists() or not threads_path.exists():
        raise FileNotFoundError(
            f"Project hub is not initialized in {sdir}. Run `hub.py init --name \"<Project>\"` first."
        )
    return read_json(proj_path), read_json(threads_path)


def sort_threads(threads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {
        "running": 0,
        "blocked": 1,
        "review": 2,
        "active": 3,
        "waiting": 4,
        "done": 5,
        "archived": 6,
    }
    return sorted(
        threads,
        key=lambda t: (
            0 if t.get("pinned") else 1,
            order.get(t.get("status", "active"), 99),
            t.get("id", ""),
        ),
    )


def format_thread_link(thread: dict[str, Any], project_harness: str) -> str:
    title = thread.get("title", "Untitled")
    tid = thread.get("harness_thread_id") or ""
    harness = thread.get("harness") or project_harness
    if harness == "antigravity" and tid:
        return f"[{title}](conversation://{tid})"
    return title


def render_dashboard_markdown(project: dict[str, Any], threads_data: dict[str, Any]) -> str:
    name = project.get("name", "Project")
    icon = project.get("icon", "🧭")
    harness = project.get("harness", "generic")
    coord_id = project.get("coordinator_id") or "—"
    threads = sort_threads(threads_data.get("threads", []))

    counts = {k: 0 for k in VALID_STATUSES}
    for t in threads:
        st = t.get("status", "active")
        counts[st] = counts.get(st, 0) + 1

    lines = [
        f"# {icon} {name} — Project Cockpit",
        "",
        f"- **Harness:** `{harness}`",
        f"- **Coordinator ID:** `{coord_id}`",
        f"- **Last updated:** `{utc_now_iso()}`",
        (
            f"- **Threads:** `{len(threads)}` total · "
            f"🔄 `{counts['running']}` running · "
            f"🟢 `{counts['active']}` active · "
            f"⏸️ `{counts['waiting']}` waiting · "
            f"👀 `{counts['review']}` review · "
            f"🔴 `{counts['blocked']}` blocked · "
            f"✅ `{counts['done']}` done"
        ),
        "",
        "## Threads",
        "",
    ]

    if not threads:
        lines.append("_No threads spawned yet. Delegate a task to create `T-001`._")
    else:
        lines.append("| ID | Pin | Status | Thread | Scope | Workspace | Summary |")
        lines.append("| :--- | :---: | :--- | :--- | :--- | :--- | :--- |")
        for t in threads:
            tid = t.get("id", "")
            pin = "📌" if t.get("pinned") else ""
            st = t.get("status", "active")
            badge_icon, badge_label = STATUS_BADGES.get(st, ("•", st))
            ticon = t.get("icon", "🧵")
            link = format_thread_link(t, harness)
            scope = t.get("scope") or "—"
            ws = t.get("workspace") or "inherit"
            summary = (t.get("summary") or "—").replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| `{tid}` | {pin} | {badge_icon} {badge_label} | {ticon} {link} | `{scope}` | `{ws}` | {summary} |"
            )

    lines.extend(["", "## Files", "", "- Memory: [MEMORY.md](./MEMORY.md)", "- Visual UI: [dashboard.html](./dashboard.html)", ""])
    return "\n".join(lines)


def parse_memory_sections(memory_md: str) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_items: list[str] = []
    for raw_line in memory_md.splitlines():
        line = raw_line.rstrip()
        if line.startswith("## "):
            if current_title is not None:
                sections.append((current_title, current_items))
            current_title = line[3:].strip()
            current_items = []
        elif current_title is not None and line.strip().startswith("- "):
            current_items.append(line.strip()[2:].strip())
    if current_title is not None:
        sections.append((current_title, current_items))
    return sections


def render_dashboard_html(
    project: dict[str, Any],
    threads_data: dict[str, Any],
    memory_md: str,
) -> str:
    name = project.get("name", "Project")
    icon = project.get("icon", "🧭")
    harness = project.get("harness", "generic")
    coord_id = project.get("coordinator_id") or ""
    threads = sort_threads(threads_data.get("threads", []))

    counts = {k: 0 for k in VALID_STATUSES}
    for t in threads:
        st = t.get("status", "active")
        counts[st] = counts.get(st, 0) + 1

    cards_html: list[str] = []
    for t in threads:
        tid = t.get("id", "")
        title = t.get("title", "Untitled")
        ticon = t.get("icon", "🧵")
        status = t.get("status", "active")
        badge_icon, badge_label = STATUS_BADGES.get(status, ("•", status))
        pinned = bool(t.get("pinned"))
        workspace = t.get("workspace") or "inherit"
        scope = t.get("scope") or "—"
        summary = t.get("summary") or "No summary yet."
        updated = t.get("updated_at") or ""
        harness_tid = t.get("harness_thread_id") or ""
        thread_harness = t.get("harness") or harness

        action_html = ""
        if thread_harness == "antigravity" and harness_tid:
            safe_uri = html.escape(f"conversation://{harness_tid}", quote=True)
            action_html = f'<a class="thread-link" href="{safe_uri}">Open Conversation ↗</a>'
        elif harness_tid:
            action_html = f'<span class="meta-chip" title="Harness thread ID">{html.escape(harness_tid)}</span>'

        pin_badge = '<span class="pin-badge" title="Pinned thread">📌 Pinned</span>' if pinned else ""
        origin = t.get("origin") or "managed"
        origin_badge = (
            f'<span class="meta-chip">{html.escape(ORIGIN_BADGES[origin])}</span>'
            if origin in ORIGIN_BADGES
            else ""
        )
        search_blob = html.escape(f"{tid} {title} {scope} {summary} {status} {workspace} {origin}".lower(), quote=True)

        cards_html.append(
            f"""
            <article class="thread-card status-{html.escape(status, quote=True)}"
                     data-status="{html.escape(status, quote=True)}"
                     data-pinned="{'true' if pinned else 'false'}"
                     data-search="{search_blob}">
              <div class="card-top">
                <div class="card-id-row">
                  <span class="thread-icon">{html.escape(ticon)}</span>
                  <span class="thread-id">{html.escape(tid)}</span>
                  {pin_badge}
                </div>
                <span class="status-pill status-pill-{html.escape(status, quote=True)}">{html.escape(badge_icon)} {html.escape(badge_label)}</span>
              </div>
              <h3 class="thread-title">{html.escape(title)}</h3>
              <p class="thread-summary">{html.escape(summary)}</p>
              <div class="card-meta">
                <span class="meta-chip">📁 {html.escape(scope)}</span>
                <span class="meta-chip">🔀 {html.escape(workspace)}</span>
                {origin_badge}
                {action_html}
              </div>
              <div class="card-footer">Updated {html.escape(updated)}</div>
            </article>
            """.strip()
        )

    if not cards_html:
        threads_section = (
            '<div class="empty-state">'
            "<p>No threads yet. Ask your coordinator conversation to start a research, build, or bugfix thread.</p>"
            "</div>"
        )
    else:
        threads_section = '<div class="thread-grid" id="threadGrid">\n' + "\n".join(cards_html) + "\n</div>"

    memory_sections = parse_memory_sections(memory_md)
    memory_blocks: list[str] = []
    for sec_title, items in memory_sections:
        if items:
            li_html = "".join(f"<li>{html.escape(item)}</li>" for item in items)
            body = f"<ul>{li_html}</ul>"
        else:
            body = '<p class="muted">No entries yet.</p>'
        memory_blocks.append(
            f'<div class="memory-card"><h3>{html.escape(sec_title)}</h3>{body}</div>'
        )
    memory_html = "\n".join(memory_blocks)

    coord_pill = (
        f'<span class="header-pill">Coordinator: <code>{html.escape(coord_id)}</code></span>'
        if coord_id
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(icon)} {html.escape(name)} — One-Chat Project Cockpit</title>
  <style>
    :root {{
      --bg: #0b1020;
      --surface: #121931;
      --surface-2: #182240;
      --border: #26335c;
      --text: #eef2ff;
      --muted: #9aa7c7;
      --accent: #6ea8fe;
      --accent-soft: rgba(110, 168, 254, 0.14);
      --ok: #34d399;
      --warn: #fbbf24;
      --danger: #f87171;
      --purple: #c084fc;
      --shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
    }}
    @media (prefers-color-scheme: light) {{
      :root:not([data-theme="dark"]) {{
        --bg: #f4f6fb;
        --surface: #ffffff;
        --surface-2: #eef2f9;
        --border: #d7dfef;
        --text: #131b31;
        --muted: #5a6785;
        --accent: #2563eb;
        --accent-soft: rgba(37, 99, 235, 0.1);
        --ok: #059669;
        --warn: #d97706;
        --danger: #dc2626;
        --purple: #7c3aed;
        --shadow: 0 6px 20px rgba(19, 27, 49, 0.08);
      }}
    }}
    :root[data-theme="light"] {{
      --bg: #f4f6fb;
      --surface: #ffffff;
      --surface-2: #eef2f9;
      --border: #d7dfef;
      --text: #131b31;
      --muted: #5a6785;
      --accent: #2563eb;
      --accent-soft: rgba(37, 99, 235, 0.1);
      --ok: #059669;
      --warn: #d97706;
      --danger: #dc2626;
      --purple: #7c3aed;
      --shadow: 0 6px 20px rgba(19, 27, 49, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    .container {{
      max-width: 1200px;
      margin: 0 auto;
      padding: 28px 20px 60px;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      margin-bottom: 24px;
      padding: 20px 24px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      box-shadow: var(--shadow);
    }}
    .title-wrap {{ display: flex; align-items: center; gap: 14px; }}
    .project-icon {{
      font-size: 32px;
      width: 52px;
      height: 52px;
      display: grid;
      place-items: center;
      background: var(--accent-soft);
      border-radius: 14px;
    }}
    h1 {{ margin: 0; font-size: 1.45rem; }}
    .subtitle {{ color: var(--muted); font-size: 0.9rem; margin-top: 2px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .header-pill {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 2px 10px;
      font-size: 0.78rem;
    }}
    .theme-btn {{
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 14px;
      cursor: pointer;
      font-weight: 600;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
      margin-bottom: 22px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 16px;
    }}
    .kpi-label {{ font-size: 0.8rem; color: var(--muted); }}
    .kpi-value {{ font-size: 1.6rem; font-weight: 700; margin-top: 4px; }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-bottom: 18px;
    }}
    .search-input {{
      flex: 1 1 240px;
      padding: 10px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font-size: 0.95rem;
    }}
    .filter-chip {{
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 7px 13px;
      cursor: pointer;
      font-size: 0.85rem;
      font-weight: 600;
    }}
    .filter-chip.active {{
      background: var(--accent-soft);
      color: var(--accent);
      border-color: var(--accent);
    }}
    .section-heading {{
      font-size: 1.1rem;
      margin: 26px 0 12px;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .thread-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
      gap: 14px;
    }}
    .thread-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      box-shadow: var(--shadow);
    }}
    .thread-card.hidden {{ display: none; }}
    .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    .card-id-row {{ display: flex; align-items: center; gap: 8px; }}
    .thread-icon {{ font-size: 1.2rem; }}
    .thread-id {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 700; font-size: 0.85rem; color: var(--accent); }}
    .pin-badge {{
      background: rgba(251, 191, 36, 0.16);
      color: var(--warn);
      border-radius: 999px;
      padding: 2px 8px;
      font-size: 0.74rem;
      font-weight: 600;
    }}
    .status-pill {{
      border-radius: 999px;
      padding: 3px 10px;
      font-size: 0.78rem;
      font-weight: 600;
      background: var(--surface-2);
    }}
    .status-pill-running {{ color: var(--accent); background: var(--accent-soft); }}
    .status-pill-active {{ color: var(--ok); background: rgba(52, 211, 153, 0.14); }}
    .status-pill-waiting {{ color: var(--warn); background: rgba(251, 191, 36, 0.14); }}
    .status-pill-review {{ color: var(--purple); background: rgba(192, 132, 252, 0.14); }}
    .status-pill-done {{ color: var(--ok); background: rgba(52, 211, 153, 0.12); }}
    .status-pill-blocked {{ color: var(--danger); background: rgba(248, 113, 113, 0.15); }}
    .thread-title {{ margin: 0; font-size: 1.05rem; }}
    .thread-summary {{ margin: 0; color: var(--muted); font-size: 0.9rem; flex-grow: 1; }}
    .card-meta {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
    .meta-chip {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 2px 8px;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    .thread-link {{
      color: var(--accent);
      font-size: 0.82rem;
      font-weight: 600;
      text-decoration: none;
      margin-left: auto;
    }}
    .thread-link:hover {{ text-decoration: underline; }}
    .card-footer {{ font-size: 0.75rem; color: var(--muted); border-top: 1px solid var(--border); padding-top: 8px; }}
    .memory-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 14px;
    }}
    .memory-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
    }}
    .memory-card h3 {{ margin: 0 0 10px; font-size: 0.98rem; }}
    .memory-card ul {{ margin: 0; padding-left: 18px; color: var(--muted); font-size: 0.88rem; }}
    .memory-card li {{ margin-bottom: 6px; }}
    .muted {{ color: var(--muted); font-size: 0.88rem; margin: 0; }}
    .empty-state {{
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 14px;
      padding: 28px;
      text-align: center;
      color: var(--muted);
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="title-wrap">
        <div class="project-icon">{html.escape(icon)}</div>
        <div>
          <h1>{html.escape(name)} — Project Cockpit</h1>
          <div class="subtitle">
            <span class="header-pill">Harness: <code>{html.escape(harness)}</code></span>
            {coord_pill}
            <span class="header-pill">Refreshed: {html.escape(utc_now_iso())}</span>
          </div>
        </div>
      </div>
      <button class="theme-btn" id="themeToggle" type="button">🌓 Theme</button>
    </header>

    <section class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Total Threads</div><div class="kpi-value">{len(threads)}</div></div>
      <div class="kpi-card"><div class="kpi-label">🔄 Running</div><div class="kpi-value">{counts['running']}</div></div>
      <div class="kpi-card"><div class="kpi-label">🟢 Active / ⏸️ Waiting</div><div class="kpi-value">{counts['active'] + counts['waiting']}</div></div>
      <div class="kpi-card"><div class="kpi-label">👀 Review</div><div class="kpi-value">{counts['review']}</div></div>
      <div class="kpi-card"><div class="kpi-label">✅ Done</div><div class="kpi-value">{counts['done']}</div></div>
      <div class="kpi-card"><div class="kpi-label">🔴 Blocked</div><div class="kpi-value">{counts['blocked']}</div></div>
    </section>

    <div class="toolbar">
      <input class="search-input" id="searchInput" type="search" placeholder="Search threads by ID, title, scope, or summary..." />
      <button class="filter-chip active" data-filter="all" type="button">All</button>
      <button class="filter-chip" data-filter="pinned" type="button">📌 Pinned</button>
      <button class="filter-chip" data-filter="running" type="button">🔄 Running</button>
      <button class="filter-chip" data-filter="active" type="button">🟢 Active</button>
      <button class="filter-chip" data-filter="waiting" type="button">⏸️ Waiting</button>
      <button class="filter-chip" data-filter="review" type="button">👀 Review</button>
      <button class="filter-chip" data-filter="blocked" type="button">🔴 Blocked</button>
      <button class="filter-chip" data-filter="done" type="button">✅ Done</button>
    </div>

    <h2 class="section-heading">🧵 Sub-Conversations &amp; Threads</h2>
    {threads_section}

    <h2 class="section-heading">🧠 Shared Project Memory</h2>
    <section class="memory-grid">
      {memory_html}
    </section>
  </div>

  <script>
    (function() {{
      const root = document.documentElement;
      const toggle = document.getElementById('themeToggle');
      toggle.addEventListener('click', () => {{
        const current = root.getAttribute('data-theme');
        if (current === 'dark') root.setAttribute('data-theme', 'light');
        else if (current === 'light') root.setAttribute('data-theme', 'dark');
        else root.setAttribute('data-theme', window.matchMedia('(prefers-color-scheme: dark)').matches ? 'light' : 'dark');
      }});

      let activeFilter = 'all';
      const searchInput = document.getElementById('searchInput');
      const chips = Array.from(document.querySelectorAll('.filter-chip'));
      const cards = Array.from(document.querySelectorAll('.thread-card'));

      function applyFilters() {{
        const q = (searchInput.value || '').trim().toLowerCase();
        for (const card of cards) {{
          const st = card.dataset.status;
          const pinned = card.dataset.pinned === 'true';
          const blob = card.dataset.search || '';
          const matchFilter =
            activeFilter === 'all' ||
            (activeFilter === 'pinned' && pinned) ||
            st === activeFilter;
          const matchQuery = !q || blob.includes(q);
          card.classList.toggle('hidden', !(matchFilter && matchQuery));
        }}
      }}

      chips.forEach((chip) => {{
        chip.addEventListener('click', () => {{
          chips.forEach((c) => c.classList.remove('active'));
          chip.classList.add('active');
          activeFilter = chip.dataset.filter;
          applyFilters();
        }});
      }});
      searchInput.addEventListener('input', applyFilters);
    }})();
  </script>
</body>
</html>
"""


def regenerate_dashboards(root: Path, project: dict[str, Any], threads_data: dict[str, Any]) -> tuple[Path, Path]:
    sdir = state_dir(root)
    mem_path = sdir / "MEMORY.md"
    memory_md = mem_path.read_text(encoding="utf-8") if mem_path.exists() else ""
    md_path = sdir / "DASHBOARD.md"
    html_path = sdir / "dashboard.html"
    atomic_write_text(md_path, render_dashboard_markdown(project, threads_data))
    atomic_write_text(html_path, render_dashboard_html(project, threads_data, memory_md))
    return md_path, html_path


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    sdir = state_dir(root)
    sdir.mkdir(parents=True, exist_ok=True)
    proj_path = sdir / "project.json"
    threads_path = sdir / "threads.json"
    mem_path = sdir / "MEMORY.md"

    now = utc_now_iso()
    harness = detect_harness(args.harness)
    coord_id = args.coordinator_id or detect_coordinator_id()

    if proj_path.exists() and not args.force:
        project = read_json(proj_path)
        if args.name:
            project["name"] = args.name
        if args.icon:
            project["icon"] = args.icon
        if args.harness != "auto":
            project["harness"] = harness
        if coord_id:
            project["coordinator_id"] = coord_id
        project["updated_at"] = now
    else:
        project = {
            "schema_version": SCHEMA_VERSION,
            "name": args.name or root.name,
            "icon": args.icon or "🧭",
            "harness": harness,
            "coordinator_id": coord_id,
            "created_at": now,
            "updated_at": now,
        }

    if threads_path.exists() and not args.force:
        threads_data = read_json(threads_path)
    else:
        threads_data = {"schema_version": SCHEMA_VERSION, "next_seq": 1, "threads": []}

    atomic_write_json(proj_path, project)
    atomic_write_json(threads_path, threads_data)
    if not mem_path.exists() or args.force:
        atomic_write_text(mem_path, default_memory_markdown(project["name"], project["icon"]))

    md_path, html_path = regenerate_dashboards(root, project, threads_data)
    print(f"{project['icon']} Initialized One-Chat Project Hub for '{project['name']}' (harness={project['harness']})")
    print(f"State: {sdir}")
    print(f"Dashboard: {md_path} | {html_path}")
    return 0


def cmd_thread_add(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    seq = int(threads_data.get("next_seq", 1))
    tid = f"T-{seq:03d}"
    threads_data["next_seq"] = seq + 1

    now = utc_now_iso()
    thread = {
        "id": tid,
        "title": args.title,
        "icon": args.icon,
        "status": args.status,
        "pinned": bool(args.pinned),
        "origin": "managed",
        "harness": project.get("harness", "generic"),
        "harness_thread_id": args.harness_id or "",
        "workspace": args.workspace,
        "scope": args.scope or "",
        "branch": args.branch or "",
        "summary": args.summary or "",
        "created_at": now,
        "updated_at": now,
    }
    threads_data.setdefault("threads", []).append(thread)
    project["updated_at"] = now

    sdir = state_dir(root)
    atomic_write_json(sdir / "threads.json", threads_data)
    atomic_write_json(sdir / "project.json", project)
    regenerate_dashboards(root, project, threads_data)

    print(json.dumps(thread, indent=2, ensure_ascii=False))
    return 0


def cmd_thread_update(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    target = None
    for t in threads_data.get("threads", []):
        if t.get("id") == args.id:
            target = t
            break

    if target is None:
        print(f"Error: Thread '{args.id}' not found.", file=sys.stderr)
        return 1

    if args.status is not None:
        target["status"] = args.status
    if args.title is not None:
        target["title"] = args.title
    if args.icon is not None:
        target["icon"] = args.icon
    if args.harness_id is not None:
        target["harness_thread_id"] = args.harness_id
    if args.workspace is not None:
        target["workspace"] = args.workspace
    if args.scope is not None:
        target["scope"] = args.scope
    if args.branch is not None:
        target["branch"] = args.branch
    if args.summary is not None:
        target["summary"] = args.summary
    if args.pin:
        target["pinned"] = True
    elif args.unpin:
        target["pinned"] = False

    now = utc_now_iso()
    target["updated_at"] = now
    project["updated_at"] = now

    sdir = state_dir(root)
    atomic_write_json(sdir / "threads.json", threads_data)
    atomic_write_json(sdir / "project.json", project)
    regenerate_dashboards(root, project, threads_data)

    print(json.dumps(target, indent=2, ensure_ascii=False))
    return 0


def normalize_memory_note(text: str) -> str:
    stripped = re.sub(r"^\[\d{4}-\d{2}-\d{2}\]\s*(?:\([^)]+\)\s*)?", "", text.strip())
    return re.sub(r"\s+", " ", stripped).lower()


def cmd_remember(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    sdir = state_dir(root)
    mem_path = sdir / "MEMORY.md"
    content = (
        mem_path.read_text(encoding="utf-8")
        if mem_path.exists()
        else default_memory_markdown(project["name"], project["icon"])
    )

    heading = MEMORY_SECTIONS[args.section]
    source_tag = f"({args.source}) " if args.source else ""
    bullet = f"- [{today_str()}] {source_tag}{args.text.strip()}"
    candidate_norm = normalize_memory_note(args.text)

    lines = content.splitlines()
    target_header = f"## {heading}"

    # Deduplicate across the target section.
    sec_start = None
    sec_end = len(lines)
    for idx, line in enumerate(lines):
        if line.strip() == target_header:
            sec_start = idx
        elif sec_start is not None and line.startswith("## "):
            sec_end = idx
            break

    if sec_start is None:
        if lines and lines[-1].strip() != "":
            lines.append("")
        lines.extend([target_header, bullet, ""])
    else:
        for existing in lines[sec_start + 1 : sec_end]:
            if existing.strip().startswith("- ") and normalize_memory_note(existing.strip()[2:]) == candidate_norm:
                print(f"Memory already recorded under '{heading}'; skipped duplicate.")
                return 0
        insert_at = sec_end
        while insert_at > sec_start + 1 and lines[insert_at - 1].strip() == "":
            insert_at -= 1
        lines.insert(insert_at, bullet)
        if insert_at + 1 == len(lines) or (insert_at + 1 < len(lines) and lines[insert_at + 1].startswith("## ")):
            lines.insert(insert_at + 1, "")

    atomic_write_text(mem_path, "\n".join(lines).rstrip() + "\n")
    regenerate_dashboards(root, project, threads_data)
    print(f"Recorded in '{heading}': {bullet}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    threads = sort_threads(threads_data.get("threads", []))

    if args.json:
        print(json.dumps({"project": project, "threads": threads}, indent=2, ensure_ascii=False))
        return 0

    print(f"{project.get('icon', '🧭')} {project.get('name', 'Project')} — Hub ({project.get('harness', 'generic')})")
    if not threads:
        print("  No threads yet.")
        return 0

    for t in threads:
        st = t.get("status", "active")
        bicon, blabel = STATUS_BADGES.get(st, ("•", st))
        pin = "📌 " if t.get("pinned") else ""
        ticon = t.get("icon", "🧵")
        scope = f" [{t['scope']}]" if t.get("scope") else ""
        summary = f" — {t['summary']}" if t.get("summary") else ""
        print(f"  {t['id']} {pin}{bicon} {blabel:8s} | {ticon} {t['title']}{scope}{summary}")
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    md_path, html_path = regenerate_dashboards(root, project, threads_data)
    print(f"Generated: {md_path}")
    print(f"Generated: {html_path}")
    if args.open:
        webbrowser.open(html_path.as_uri())
    return 0


def _antigravity_post(method: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any] | None, str]:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not addr or not csrf:
        missing = [
            name
            for name, val in (
                ("ANTIGRAVITY_LS_ADDRESS", addr),
                ("ANTIGRAVITY_CSRF_TOKEN", csrf),
            )
            if not val
        ]
        return 0, None, f"Missing environment variable(s): {', '.join(missing)}."

    url = f"http://{addr}/product.v1.ConversationService/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            parsed = json.loads(raw) if raw else {}
            return resp.status, parsed, ""
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        detail = err_body or str(exc.reason)
        msg = f"Antigravity ConversationService HTTP {exc.code}: {detail}"
        if exc.code == 403 or "not allowed for HTTP" in detail:
            msg = f"{msg}\n{ANTIGRAVITY_SANDBOX_HINT}"
        return exc.code, None, msg
    except urllib.error.URLError as exc:
        return 0, None, f"Antigravity ConversationService unreachable ({exc.reason}).\n{ANTIGRAVITY_SANDBOX_HINT}"


def _run_git(cwd: Path, git_args: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), *git_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _parse_worktree_porcelain(output: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            if current:
                entries.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["path"] = line[len("worktree ") :].strip()
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD ") :].strip()
        elif line.startswith("branch "):
            branch_ref = line[len("branch ") :].strip()
            current["branch"] = branch_ref.removeprefix("refs/heads/")
        elif line == "bare":
            current["bare"] = "true"
        elif line == "detached":
            current["detached"] = "true"
    if current:
        entries.append(current)
    return entries


def _allocate_thread_id(threads_data: dict[str, Any]) -> str:
    seq = int(threads_data.get("next_seq", 1))
    threads_data["next_seq"] = seq + 1
    return f"T-{seq:03d}"


def _sync_git_worktrees(
    root: Path,
    project: dict[str, Any],
    threads_data: dict[str, Any],
) -> tuple[int, int, str]:
    res = _run_git(root, ["worktree", "list", "--porcelain"])
    if res is None or res.returncode != 0:
        return 0, 0, "not a git repo"

    entries = _parse_worktree_porcelain(res.stdout)
    root_resolved = root.resolve()
    threads = threads_data.setdefault("threads", [])
    now = utc_now_iso()
    added = 0
    updated = 0

    for idx, entry in enumerate(entries):
        if entry.get("bare") == "true" or "path" not in entry:
            continue
        wt_path = Path(entry["path"]).resolve()
        # Skip the primary repository root worktree (first entry or matching root).
        if idx == 0 or wt_path == root_resolved:
            continue

        branch = entry.get("branch") or f"detached@{(entry.get('head') or '')[:7]}"
        log_res = _run_git(wt_path, ["log", "-1", "--format=%h %s"])
        last_commit = log_res.stdout.strip() if log_res and log_res.returncode == 0 else ""
        st_res = _run_git(wt_path, ["status", "--porcelain"])
        dirty_lines = [ln for ln in (st_res.stdout.splitlines() if st_res and st_res.returncode == 0 else []) if ln.strip()]
        dirty_count = len(dirty_lines)

        state_note = f"{dirty_count} uncommitted" if dirty_count > 0 else "clean"
        summary_parts = [p for p in (last_commit, f"({state_note})") if p]
        summary = " ".join(summary_parts)

        wt_key = str(wt_path)

        # A worktree owned by a hub-managed thread (e.g. a Claude Code desktop
        # session or a Codex worker) is already tracked: never list it twice.
        if any(
            t.get("origin", "managed") == "managed"
            and (t.get("branch") == branch or t.get("harness_thread_id") == wt_key)
            for t in threads
        ):
            continue

        existing = None
        for t in threads:
            if t.get("origin") == "git-worktree" and (
                t.get("harness_thread_id") == wt_key or t.get("scope") == branch
            ):
                existing = t
                break

        inferred_status = "active" if dirty_count > 0 else "waiting"
        if existing is not None:
            if dirty_count == 0 and existing.get("status") in ("done", "archived", "review"):
                inferred_status = existing["status"]
            existing["title"] = branch
            existing["harness_thread_id"] = wt_key
            existing["scope"] = branch
            existing["workspace"] = "worktree"
            existing["status"] = inferred_status
            existing["summary"] = summary
            existing["updated_at"] = now
            updated += 1
        else:
            tid = _allocate_thread_id(threads_data)
            threads.append(
                {
                    "id": tid,
                    "title": branch,
                    "icon": "🌿",
                    "status": inferred_status,
                    "pinned": False,
                    "origin": "git-worktree",
                    "harness": project.get("harness", "generic"),
                    "harness_thread_id": wt_key,
                    "workspace": "worktree",
                    "scope": branch,
                    "summary": summary,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            added += 1

    return added, updated, f"git worktrees: {added} added, {updated} updated"


def _sync_antigravity(
    root: Path,
    project: dict[str, Any],
    threads_data: dict[str, Any],
    project_id: str,
    include_archived: bool,
    limit: int,
) -> tuple[int, int, str, bool]:
    req_body: dict[str, Any] = {
        "pageSize": limit,
        "includeArchived": bool(include_archived),
    }
    pid = (project_id or os.environ.get("ANTIGRAVITY_PROJECT_ID", "")).strip()
    if pid:
        req_body["projectId"] = pid

    _, resp_data, err = _antigravity_post("ListConversations", req_body)
    if err or resp_data is None:
        return 0, 0, err or "Failed to list Antigravity conversations.", False

    self_ids = {
        cid
        for cid in (
            os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip(),
            str(project.get("coordinator_id") or "").strip(),
        )
        if cid
    }
    threads = threads_data.setdefault("threads", [])
    now = utc_now_iso()
    added = 0
    updated = 0

    for conv in resp_data.get("conversations", []):
        cid = str(conv.get("id") or "").strip()
        if not cid or cid in self_ids:
            continue
        annotations = conv.get("annotations") or {}
        state = conv.get("state") or {}
        raw_title = str(annotations.get("title") or state.get("summary") or cid).strip()
        raw_summary = str(state.get("summary") or "").strip()
        run_state = str(state.get("runState") or "")
        archived = bool(annotations.get("archived"))
        pinned = bool(annotations.get("pinned"))
        update_time = str(state.get("updateTime") or now)

        if archived:
            mapped_status = "archived"
        elif run_state in ("RUN_STATE_RUNNING", "RUN_STATE_CANCELLING"):
            mapped_status = "running"
        else:
            mapped_status = "waiting"

        existing = None
        for t in threads:
            if t.get("harness_thread_id") == cid:
                existing = t
                break

        if existing is not None:
            if existing.get("origin") == "sidebar-sync":
                if mapped_status == "waiting" and existing.get("status") in ("done", "review", "blocked"):
                    mapped_status = existing["status"]
                existing["title"] = raw_title
                existing["summary"] = raw_summary
                existing["pinned"] = pinned
                existing["status"] = mapped_status
                existing["updated_at"] = update_time
            else:
                # Preserve curated title/summary on hub-managed threads; only refresh live run state.
                if mapped_status == "waiting" and existing.get("status") in ("done", "review", "blocked"):
                    mapped_status = existing["status"]
                existing["status"] = mapped_status
                existing["updated_at"] = update_time
            updated += 1
        else:
            tid = _allocate_thread_id(threads_data)
            threads.append(
                {
                    "id": tid,
                    "title": raw_title,
                    "icon": "💬",
                    "status": mapped_status,
                    "pinned": pinned,
                    "origin": "sidebar-sync",
                    "harness": "antigravity",
                    "harness_thread_id": cid,
                    "workspace": "sidebar",
                    "scope": "sidebar-conversation",
                    "summary": raw_summary,
                    "created_at": update_time,
                    "updated_at": update_time,
                }
            )
            added += 1

    return added, updated, f"antigravity sidebar: {added} added, {updated} updated", True


HARNESS_SYNC_PROVIDERS = {
    "antigravity": _sync_antigravity,
}


def cmd_sync(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    harness = project.get("harness") or detect_harness("auto")
    sources = args.sources

    run_git = sources in ("auto", "git", "all")
    run_harness = sources in ("auto", "harness", "all")

    notes: list[str] = []
    any_change = False
    harness_failed = False

    if run_git:
        g_add, g_upd, g_msg = _sync_git_worktrees(root, project, threads_data)
        notes.append(g_msg)
        if g_add or g_upd:
            any_change = True

    if run_harness:
        provider = HARNESS_SYNC_PROVIDERS.get(harness)
        if provider is None and harness == "claude-code":
            notes.append(
                "claude-code sessions: reconcile from the agent with "
                'mcp__ccd_session_mgmt__list_sessions {"linked": true} (desktop) — see claude-code adapter'
            )
        elif provider is None:
            notes.append(f"{harness} sidebar: no native session-list API (git worktree sync active)")
        else:
            h_add, h_upd, h_msg, ok = provider(
                root,
                project,
                threads_data,
                args.project_id,
                args.include_archived,
                args.limit,
            )
            if ok:
                notes.append(h_msg)
                if h_add or h_upd:
                    any_change = True
            else:
                harness_failed = True
                print(f"Warning ({harness} sync): {h_msg}", file=sys.stderr)

    sdir = state_dir(root)
    if any_change or not (sdir / "DASHBOARD.md").exists():
        project["updated_at"] = utc_now_iso()
        atomic_write_json(sdir / "threads.json", threads_data)
        atomic_write_json(sdir / "project.json", project)
        regenerate_dashboards(root, project, threads_data)

    print("Sync complete — " + " | ".join(notes))
    if harness_failed and sources == "harness":
        return 1
    return 0


def _pin_antigravity_impl(root: Path, title_override: str, conversation_id: str) -> int:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    conv_id = (conversation_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "")).strip()
    missing = [
        name
        for name, val in (
            ("ANTIGRAVITY_LS_ADDRESS", addr),
            ("ANTIGRAVITY_CSRF_TOKEN", csrf),
            ("ANTIGRAVITY_CONVERSATION_ID", conv_id),
        )
        if not val
    ]
    if missing:
        print(f"Cannot auto-pin Antigravity conversation: missing {', '.join(missing)}.", file=sys.stderr)
        return 1

    title = title_override
    if not title:
        proj_path = state_dir(root) / "project.json"
        if proj_path.exists():
            proj = read_json(proj_path)
            title = f"{proj.get('icon', '🧭')} {proj.get('name', root.name)} — Hub"
        else:
            title = f"🧭 {root.name} — Hub"

    payload = {
        "conversationId": conv_id,
        "annotations": {
            "title": title,
            "pinned": True,
            "starred": True,
            "tags": ["one-chat-project", "coordinator"],
        },
    }
    status, _, err = _antigravity_post("UpdateConversation", payload)
    if err:
        print(err, file=sys.stderr)
        return 1

    print(f"Pinned & titled Antigravity hub: '{title}' (HTTP {status})")
    return 0


SESSION_STATE_TO_STATUS = {
    "working": "running",
    "needs_input": "blocked",
    "failed": "blocked",
    "unread": "review",
}


def _load_sessions_payload(source: str) -> list[dict[str, Any]]:
    raw = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    if isinstance(data, dict):
        data = data.get("sessions", [])
    if not isinstance(data, list):
        raise ValueError("expected a JSON array of sessions")
    return [s for s in data if isinstance(s, dict) and s.get("sessionId")]


def cmd_import_sessions(args: argparse.Namespace) -> int:
    """Reconcile threads with a host session list (Claude Code desktop `list_sessions`).

    - Sessions already tracked (harness_thread_id == sessionId) get their status
      and branch refreshed.
    - Sessions started by the coordinator (startedBy == coordinator_id) that the
      hub forgot to register are added as managed threads.
    Everything else (the user's unrelated sessions) is ignored.
    """
    root = Path(args.root).resolve()
    project, threads_data = ensure_initialized(root)
    try:
        sessions = _load_sessions_payload(args.file)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot read sessions JSON from {args.file!r} ({exc})", file=sys.stderr)
        return 1

    coord = (args.coordinator or project.get("coordinator_id", "")).strip()
    threads = threads_data.setdefault("threads", [])
    by_harness_id = {t["harness_thread_id"]: t for t in threads if t.get("harness_thread_id")}
    now = utc_now_iso()
    added = 0
    updated = 0

    for s in sessions:
        sid = s["sessionId"]
        if coord and sid == coord:
            continue
        existing = by_harness_id.get(sid)
        if existing is None and not (coord and s.get("startedBy") == coord):
            continue

        status = "archived" if s.get("isArchived") else SESSION_STATE_TO_STATUS.get(s.get("state", ""))
        branch = s.get("branch") or ""

        if existing is not None:
            current = existing.get("status", "active")
            if status is None:  # idle / unknown: a finished turn leaves a report to check
                status = "review" if current == "running" else current
            elif status == "review" and current in ("done", "archived"):
                status = current
            changed = False
            if status != current:
                existing["status"] = status
                changed = True
            if branch and not existing.get("branch"):
                existing["branch"] = branch
                changed = True
            if changed:
                existing["updated_at"] = now
                updated += 1
            continue

        tid = _allocate_thread_id(threads_data)
        thread = {
            "id": tid,
            "title": s.get("title") or s.get("name") or sid,
            "icon": "🧵",
            "status": status or "review",
            "pinned": False,
            "origin": "managed",
            "harness": project.get("harness", "generic"),
            "harness_thread_id": sid,
            "workspace": "worktree" if branch else "share",
            "scope": "",
            "branch": branch,
            "summary": "Started by the hub but not registered; added from the session list. Check its report.",
            "created_at": now,
            "updated_at": now,
        }
        threads.append(thread)
        by_harness_id[sid] = thread
        added += 1

    if added or updated:
        project["updated_at"] = now
        sdir = state_dir(root)
        atomic_write_json(sdir / "threads.json", threads_data)
        atomic_write_json(sdir / "project.json", project)
        regenerate_dashboards(root, project, threads_data)

    scope_note = f"coordinator {coord}" if coord else "no coordinator_id: only tracked sessions refreshed"
    print(f"Sessions imported — {added} added, {updated} updated ({scope_note})")
    return 0


def refresh_coordinator(root: Path, project: dict[str, Any], explicit_id: str = "") -> str | None:
    """Make the conversation running `pin` the hub's coordinator.

    Returns the previous ID when it changed, else None. A hub resumed in a new
    conversation (after /compact or in a fresh session) otherwise keeps pointing
    at the old one, and session reconciliation (startedBy) misses its threads.
    """
    sdir = state_dir(root)
    if not (sdir / "project.json").exists():
        return None
    new_id = (explicit_id or detect_coordinator_id()).strip()
    old_id = project.get("coordinator_id", "")
    if not new_id or new_id == old_id:
        return None
    project["coordinator_id"] = new_id
    project["updated_at"] = utc_now_iso()
    atomic_write_json(sdir / "project.json", project)
    if (sdir / "threads.json").exists():
        regenerate_dashboards(root, project, read_json(sdir / "threads.json"))
    return old_id


def cmd_pin(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    proj_path = state_dir(root) / "project.json"
    project = read_json(proj_path) if proj_path.exists() else {}
    harness = project.get("harness") or detect_harness("auto")

    previous = refresh_coordinator(root, project, args.conversation_id)
    if previous is not None:
        print(f"Coordinator: {previous or '—'} -> {project['coordinator_id']}")

    if harness == "antigravity":
        return _pin_antigravity_impl(root, args.title, args.conversation_id)

    icon = project.get("icon", "🧭")
    name = project.get("name", root.name)

    if harness == "claude-code":
        title = args.title or f"{icon} {name} — Hub"
        print(f"Cockpit Banner: {title}")
        if claude_code_surface() == "desktop":
            print("Claude Code desktop: title & pin this session with the app's tools:")
            print(f'  mcp__ccd_session_mgmt__set_session_title {{"session_id": "self", "title": {json.dumps(title, ensure_ascii=False)}}}')
            print('  mcp__ccd_sidebar__set_pinned {"session_id": "self", "pinned": true}')
        else:
            print(f"Claude Code CLI: rename this session with `/rename {title}`; reopen it with `claude --resume`.")
        return 0

    banner = args.title or f"{icon} {name} — Hub ({harness})"
    print(f"Cockpit Banner: {banner}")
    print(f"Note: '{harness}' has no native chat-pinning API; use this banner & .one-chat/dashboard.html.")
    return 0


def cmd_pin_antigravity(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    return _pin_antigravity_impl(root, args.title, args.conversation_id)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="One-Chat Project Hub CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize .one-chat/ state in project root")
    p_init.add_argument("--root", default=".", help="Project root directory")
    p_init.add_argument("--name", default="", help="Project name")
    p_init.add_argument("--icon", default="", help="Project icon emoji (default 🧭; kept on re-init)")
    p_init.add_argument("--harness", default="auto", help="Harness name or 'auto'")
    p_init.add_argument("--coordinator-id", default="", help="Coordinator conversation ID")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing state files")
    p_init.set_defaults(func=cmd_init)

    p_add = sub.add_parser("thread-add", help="Register a new thread/sub-conversation")
    p_add.add_argument("--root", default=".", help="Project root directory")
    p_add.add_argument("--title", required=True, help="Short thread title")
    p_add.add_argument("--icon", default="🧵", help="Thread domain icon emoji")
    p_add.add_argument("--status", default="running", choices=VALID_STATUSES)
    p_add.add_argument("--harness-id", default="", help="Harness conversation/agent/branch ID")
    p_add.add_argument("--workspace", default="inherit", help="inherit | share | branch | worktree | cloud")
    p_add.add_argument("--scope", default="", help="Owned files/module/topic")
    p_add.add_argument("--branch", default="", help="Git branch the thread works on (dedupes worktree sync)")
    p_add.add_argument("--summary", default="", help="Initial goal or outcome summary")
    p_add.add_argument("--pinned", action="store_true", help="Pin thread in cockpit")
    p_add.set_defaults(func=cmd_thread_add)

    p_upd = sub.add_parser("thread-update", help="Update an existing thread")
    p_upd.add_argument("id", help="Thread ID (e.g., T-001)")
    p_upd.add_argument("--root", default=".", help="Project root directory")
    p_upd.add_argument("--status", default=None, choices=VALID_STATUSES)
    p_upd.add_argument("--title", default=None)
    p_upd.add_argument("--icon", default=None)
    p_upd.add_argument("--harness-id", default=None)
    p_upd.add_argument("--workspace", default=None)
    p_upd.add_argument("--scope", default=None)
    p_upd.add_argument("--branch", default=None)
    p_upd.add_argument("--summary", default=None)
    pin_grp = p_upd.add_mutually_exclusive_group()
    pin_grp.add_argument("--pin", action="store_true")
    pin_grp.add_argument("--unpin", action="store_true")
    p_upd.set_defaults(func=cmd_thread_update)

    p_rem = sub.add_parser("remember", help="Record a durable project fact in MEMORY.md")
    p_rem.add_argument("--root", default=".", help="Project root directory")
    p_rem.add_argument("--section", required=True, choices=tuple(MEMORY_SECTIONS.keys()))
    p_rem.add_argument("--text", required=True, help="Concise rule, decision, or fact")
    p_rem.add_argument("--source", default="", help="Origin thread ID or 'user'")
    p_rem.set_defaults(func=cmd_remember)

    p_stat = sub.add_parser("status", help="Print project threads summary")
    p_stat.add_argument("--root", default=".", help="Project root directory")
    p_stat.add_argument("--json", action="store_true", help="Emit JSON output")
    p_stat.set_defaults(func=cmd_status)

    p_dash = sub.add_parser("dashboard", help="Regenerate DASHBOARD.md and dashboard.html")
    p_dash.add_argument("--root", default=".", help="Project root directory")
    p_dash.add_argument("--open", action="store_true", help="Open dashboard.html in default browser")
    p_dash.set_defaults(func=cmd_dashboard)

    p_sync = sub.add_parser("sync", help="Discover git worktrees and native harness sessions")
    p_sync.add_argument("--root", default=".", help="Project root directory")
    p_sync.add_argument("--sources", default="auto", choices=("auto", "git", "harness", "all"))
    p_sync.add_argument("--project-id", default="", help="Harness project ID override")
    p_sync.add_argument("--include-archived", action="store_true", help="Include archived sessions")
    p_sync.add_argument("--limit", type=int, default=50, help="Max sessions to fetch")
    p_sync.set_defaults(func=cmd_sync)

    p_imp = sub.add_parser(
        "import-sessions",
        help="Reconcile threads with a host session list (JSON array, e.g. Claude Code list_sessions)",
    )
    p_imp.add_argument("--root", default=".", help="Project root directory")
    p_imp.add_argument("--file", required=True, help="Path to the sessions JSON, or '-' for stdin")
    p_imp.add_argument("--coordinator", default="", help="Override coordinator_id (startedBy match)")
    p_imp.set_defaults(func=cmd_import_sessions)

    p_pin_uni = sub.add_parser("pin", help="Pin/title hub where supported or print cockpit banner")
    p_pin_uni.add_argument("--root", default=".", help="Project root directory")
    p_pin_uni.add_argument("--title", default="", help="Override hub title or banner")
    p_pin_uni.add_argument("--conversation-id", default="", help="Override conversation ID")
    p_pin_uni.set_defaults(func=cmd_pin)

    p_pin = sub.add_parser("pin-antigravity", help="Alias for pin on Antigravity")
    p_pin.add_argument("--root", default=".", help="Project root directory")
    p_pin.add_argument("--title", default="", help="Override conversation title")
    p_pin.add_argument("--conversation-id", default="", help="Override ANTIGRAVITY_CONVERSATION_ID")
    p_pin.set_defaults(func=cmd_pin_antigravity)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
