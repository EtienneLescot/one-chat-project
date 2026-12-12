# Generic Harness Adapter (Claude Code, Cursor, Windsurf, Pi, Goose, etc.)

Use this adapter for any Agent Skills-compatible environment that does not match
one of the specialized adapters.

## 1. Initialize, Pin & Sync

```bash
python "<skill-dir>/scripts/hub.py" init --name "<Project Name>" --harness generic
python "<skill-dir>/scripts/hub.py" pin <TARGET>
python "<skill-dir>/scripts/hub.py" sync <TARGET>
```

Use the target from SKILL.md. For the manual fallback consult [state schema](../state-schema.md).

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
  - Work through the tasks sequentially. Track pending work and detailed handoffs
    in the state directory. Use distinct working files where useful. Report the
    actual execution mode.
