# `.one-chat/` State Schema

Each project lives in `$ONE_CHAT_HOME/projects/<id>/` (default
`~/.one-chat/projects/<id>/`). A project has a stable UUID, an optional goal,
and zero or more attached folders. `--root <folder>` selects local
`<folder>/.one-chat/` storage for existing or explicitly local projects.

```text
<state-dir>/
├── project.json       # Project metadata & coordinator identity
├── threads.json       # Structured registry of all sub-conversations/threads
├── MEMORY.md          # Shared evolving project memory (human- & agent-readable)
├── DASHBOARD.md       # Auto-generated Markdown cockpit summary
├── dashboard.html     # Self-contained offline HTML cockpit UI
├── resources.json     # Optional library of source and deliverable references
├── memory-history.json # Superseded or retired keyed notes
└── threads/           # Optional per-thread notes for pure-Markdown/manual harnesses
    └── T-001-auth-refactor.md
```

## 1. `project.json`

```json
{
  "schema_version": 1,
  "id": "efda0fd3-84ef-49c3-abf0-c27e21f33709",
  "name": "My App",
  "goal": "Prepare the next release",
  "folders": [],
  "coordinators": {"antigravity": "8bc8b8dd-..."},
  "icon": "🧭",
  "harness": "antigravity",
  "coordinator_id": "8bc8b8dd-...",
  "created_at": "2026-12-11T09:00:00Z",
  "updated_at": "2026-12-11T09:00:00Z"
}
```

Running `init` on a legacy project adds optional metadata and preserves
active threads and memory. Use `--project <id>` when renaming a global
project. Passing `--force` resets its state, including history and references.
Use the CLI to serialize edits. SQLite keeps a short-lived undo journal in
`.state.sqlite3`. After an interruption the next command recovers pending
writes. Exclude `.state.sqlite3*` and `.tmp-*` from version control and
avoid simultaneous manual edits. Use [context.md](context.md) for notes
with a stable key and resource commands.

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
- `sidebar-sync` — observed via native session lists or `thread-add --observed`

Valid `workspace` values:
- `inherit` — shared read-only or single-writer workspace
- `share` — isolated working copy sharing repo storage (Antigravity)
- `branch` — isolated cloned branch (Antigravity)
- `worktree` — dedicated `git worktree` (Codex / OpenCode / Generic)
- `sidebar` — observed external session in the harness sidebar
- `cloud` — remote/cloud thread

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

If Python is unavailable, create a unique project folder under
`~/.one-chat/projects/` with the same UUID as the project ID. Use the
existing state directory when resuming. Maintain the JSON and Markdown
files above using one writer, with optional handoffs in `threads/`.
If the home directory is inaccessible, keep a handoff in the conversation
and ask for a writable location before using local project storage.
