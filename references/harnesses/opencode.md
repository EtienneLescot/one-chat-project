# OpenCode Harness Adapter

OpenCode discovers skills from `.agents/skills/`, `.opencode/skills/`, and
`~/.config/opencode/skills/`, and supports isolated subagent execution via its
native subagent / `task` delegation and forked contexts (`context: fork`).

## 1. Hub Identity & Ergonomics

OpenCode does not currently offer a programmatic API to pin a session in the UI.
- Initialize `.one-chat/` with `python scripts/hub.py init --name "<Project>" --harness opencode`.
- Surface a compact status header (`🧭 <Project> — Hub`) and keep
  `.one-chat/DASHBOARD.md` + `.one-chat/dashboard.html` up to date so the user
  can open the visual cockpit in a browser anytime.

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
    the prior thread's summary from `.one-chat/threads.json` and relevant lines
    from `.one-chat/MEMORY.md`.
