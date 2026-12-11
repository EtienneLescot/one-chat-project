# OpenAI Codex CLI Harness Adapter

Codex CLI supports native background subagents (`spawn_agent`, `wait_agent`,
`interrupt_agent`), `/subagents` inspection, and explicit `$one-chat-project`
skill invocation.

## 1. Hub Identity & Ergonomics

Codex CLI does not expose a native API to pin or rename a terminal chat tab from
inside a turn. Instead:
- Initialize `.one-chat/` with `python scripts/hub.py init --name "<Project>" --harness codex`.
- Render a compact **Cockpit Banner** at the top or bottom of key coordinator
  replies (e.g., `🧭 <Project> — Hub | 🔄 2 running · ⏸️ 1 waiting · ✅ 4 done`).
- Users can launch or resume the hub anytime with `$one-chat-project` or
  `codex resume`.

## 2. Spawning & Managing Threads

- **New thread (`spawn_agent`)**:
  - Use built-in agent types: `explorer` for read-only codebase research/audits,
    `worker` for scoped implementation/tests, or `default` for general tasks.
  - For **parallel code edits**, isolate each worker in its own git worktree
    before or inside the brief:
    ```bash
    git worktree add ../wt-T-001 -b thread/T-001-auth-fix
    ```
    Record `--workspace worktree` and `--harness-id "<agent-id|branch>"` in
    `scripts/hub.py thread-add`.
  - Respect Codex's concurrency limit (`max_concurrent_threads_per_session` in
    `config.toml`); batch excess work into queued `waiting` threads in
    `.one-chat/threads.json`.
- **Waiting & Steering**:
  - Use `wait_agent` to collect results from parallel subagents, or
    `interrupt_agent` if the user redirects an in-flight thread.
  - Remind the user they can inspect live/completed subagents anytime with
    `/subagents` in the Codex CLI.

## 3. Merging & Cleanup

When a worktree thread completes (`review` -> `done`), verify its diff/tests,
merge or cherry-pick the branch back, and clean up the worktree:

```bash
git worktree remove ../wt-T-001
```
