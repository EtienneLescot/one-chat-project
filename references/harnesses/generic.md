# Generic Harness Adapter (Claude Code, Cursor, Windsurf, Pi, Goose, etc.)

Use this adapter for any Agent Skills-compatible environment that does not match
one of the specialized adapters.

## 1. Initialize, Pin & Sync

```bash
python "<skill-dir>/scripts/hub.py" init --root "<project-root>" --name "<Project Name>" --harness generic
python "<skill-dir>/scripts/hub.py" pin --root "<project-root>"
python "<skill-dir>/scripts/hub.py" sync --root "<project-root>"
```

(If Python is not installed, create `.one-chat/project.json`,
`.one-chat/threads.json`, `.one-chat/MEMORY.md`, and `.one-chat/DASHBOARD.md`
directly using [../state-schema.md](../state-schema.md).)

`hub.py sync` works across every git-backed harness by discovering secondary
`git worktree` checkouts and uncommitted branch activity as observed threads. If
the user asks about work started in a prior standalone chat, report what `sync`
and `git status` show and offer to adopt that workstream into a managed Hub
thread (or use the host tool's native session-reference feature if available).

## 2. Delegation Strategy

- **If your harness has a native subagent / task tool** (e.g., Claude Code's
  `Agent`/`Task` tool, Cursor subagents, Pi subagents):
  - Delegate all non-trivial tasks to isolated subagents with explicit file
    ownership and the 4-part return contract (`Outcome`, `Changed`, `Memory`,
    `Next / Blockers`).
  - Record the returned agent/task ID with `scripts/hub.py thread-add`.
- **If your harness is single-threaded (no native subagent tool)**:
  - Simulate clean thread separation using:
    1. **Git worktrees/branches** (`git worktree add ../wt-T-001 -b thread/T-001-...`)
       for separate workstreams, and
    2. **Per-thread handoff files** in `.one-chat/threads/T-001-<slug>.md`
       storing the detailed plan, file list, and verification log so the main
       conversation stays concise.
  - Keep `.one-chat/MEMORY.md` and `.one-chat/DASHBOARD.md` updated after every
    milestone so a new chat (or `/compact`) can seamlessly pick up the project.
