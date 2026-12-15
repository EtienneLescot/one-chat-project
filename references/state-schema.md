# `.one-chat/` State Schema

All project coordinator state lives inside `<project-root>/.one-chat/`. This makes
the hub portable across harnesses, resilient to `/compact`, and usable even if
`scripts/hub.py` is unavailable (pure-Markdown fallback).

```text
.one-chat/
├── project.json       # Project metadata & coordinator identity
├── threads.json       # Structured registry of all sub-conversations/threads
├── MEMORY.md          # Shared evolving project memory (human- & agent-readable)
├── DASHBOARD.md       # Auto-generated Markdown cockpit summary
├── dashboard.html     # Self-contained offline HTML cockpit UI
└── threads/           # Optional per-thread notes for pure-Markdown/manual harnesses
    └── T-001-auth-refactor.md
```

## 1. `project.json`

```json
{
  "schema_version": 1,
  "name": "My App",
  "icon": "🧭",
  "harness": "antigravity",
  "coordinator_id": "8bc8b8dd-...",
  "created_at": "2026-12-11T09:00:00Z",
  "updated_at": "2026-12-11T09:00:00Z"
}
```

## 2. `threads.json`

```json
{
  "schema_version": 1,
  "next_seq": 2,
  "threads": [
    {
      "id": "T-001",
      "title": "Auth token refresh fix",
      "icon": "🐛",
      "status": "waiting",
      "pinned": true,
      "origin": "managed",
      "harness": "antigravity",
      "harness_thread_id": "subagent-uuid-or-branch",
      "workspace": "share",
      "scope": "src/auth/",
      "branch": "thread/T-001-auth-fix",
      "summary": "Fixed race condition in refreshToken(); 12 unit tests pass.",
      "created_at": "2026-12-11T09:05:00Z",
      "updated_at": "2026-12-11T09:18:00Z"
    }
  ]
}
```

Valid `status` values:
- `running` (`🔄`) — currently executing in background
- `active` (`🟢`) — ongoing multi-turn workstream
- `waiting` (`⏸️`) — idle/paused, ready to resume with context intact
- `review` (`👀`) — awaiting coordinator or user review/merge
- `done` (`✅`) — completed and integrated
- `blocked` (`🔴`) — waiting on user decision or external dependency
- `archived` (`📦`) — closed and hidden from active focus

Valid `origin` values:
- `managed` — spawned and orchestrated directly by the Hub
- `git-worktree` — observed automatically from secondary `git worktree` checkouts via `hub.py sync`
- `sidebar-sync` — observed read-only from native harness session lists via `hub.py sync`

Valid `workspace` values:
- `inherit` — shared read-only or single-writer workspace
- `share` — isolated working copy sharing repo storage (Antigravity)
- `branch` — isolated cloned branch (Antigravity)
- `worktree` — dedicated `git worktree` (Codex / OpenCode / Generic)
- `sidebar` — observed external session in the harness sidebar
- `cloud` — remote/cloud thread

Optional `branch`: the git branch a managed thread works on (e.g. the worktree
branch of a Claude Code desktop session). `hub.py sync` skips any worktree whose
branch or path belongs to a managed thread, so a thread is never listed twice.

## 3. `MEMORY.md`

Structured into four sections so the coordinator can extract only relevant
excerpts when briefing a thread:

```markdown
# 🧭 <Project Name> — Shared Project Memory

## Architecture Decisions
- [2026-12-11] (T-001) Use refresh token rotation with single-flight lock.

## Conventions & Constraints
- [2026-12-11] (user) Never add external runtime dependencies to CLI tools.

## Active Context
- [2026-12-11] (T-001) Auth refactor ready on shared branch; awaiting UI hookup.

## Lessons Learned
- [2026-12-11] (T-001) Windows PowerShell requires UTF-8 stdout reconfigure for emojis.
```

## 4. Pure-Markdown Fallback (When Python Is Unavailable)

If an environment lacks Python, the agent may maintain `project.json`,
`threads.json`, `MEMORY.md`, and `DASHBOARD.md` directly with file edit tools,
and optionally keep detailed per-thread notes in `.one-chat/threads/<ID>-<slug>.md`.
