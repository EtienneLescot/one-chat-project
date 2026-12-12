# OpenCode Harness Adapter

OpenCode discovers skills from `.agents/skills/`, `.opencode/skills/`, and
`~/.config/opencode/skills/`, and supports isolated subagent execution via its
native subagent / `task` delegation and forked contexts (`context: fork`).

## 1. Hub Identity, Sync & Ergonomics

OpenCode does not currently offer a programmatic API to pin a session in the UI.
- Use the shared bootstrap and target from SKILL.md. For example:
  ```bash
  python "<skill-dir>/scripts/hub.py" init --name "<Project>" --harness opencode
  python "<skill-dir>/scripts/hub.py" pin <TARGET>
  python "<skill-dir>/scripts/hub.py" sync <TARGET>
  ```
- Surface a compact status header (`🧭 <Project> — Hub`) and keep
  `<state-dir>/DASHBOARD.md` + `<state-dir>/dashboard.html` up to date so the user
  can open the visual cockpit in a browser anytime.
- For pre-existing work created outside the Hub, `hub.py sync` surfaces active
  git worktrees and uncommitted branch state; offer to adopt any active branch
  into a fresh subagent thread.

## 2. Spawning & Managing Threads

- **New thread**:
  - Delegate substantive tasks via OpenCode's subagent / `task` tool so each
    worker runs in an isolated context (`context: fork` / subagent session) and
    returns only a concise structured summary to the coordinator.
  - Assign specialized agent roles where configured (`researcher`, `coder`,
    `reviewer`) and restrict write permissions for read-only research/review
    threads.
  - For **parallel code modifications**, create a dedicated git worktree per
    writer thread (`git worktree add ../wt-T-001 -b thread/T-001-slug`) and pass
    `--workspace worktree` to `scripts/hub.py thread-add`.
- **Continuing a thread**:
  - If your OpenCode session supports resuming a subagent task ID, reuse it and
    keep the same `T-XXX` record; otherwise spawn a follow-up worker seeded with
    the prior thread's summary from `<state-dir>/threads.json` and relevant lines
    from `<state-dir>/MEMORY.md`.
