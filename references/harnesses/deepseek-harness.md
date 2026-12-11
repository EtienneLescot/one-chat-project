# DeepSeek Harness (`dsh`) Adapter

DeepSeek Harness (`@deepseek-ai/dsh`, Cordis-based plugin runtime) supports
native parent-child subagent orchestration via `@deepseek-ai/dsh-subagent` and
a local Web UI (`npx @deepseek-ai/dsh web`).

## 1. Hub Identity, Sync & Ergonomics

- Initialize, emit the cockpit banner, and discover active git worktrees with:
  ```bash
  python "<skill-dir>/scripts/hub.py" init --root "<project-root>" --name "<Project>" --harness deepseek-harness
  python "<skill-dir>/scripts/hub.py" pin --root "<project-root>"
  python "<skill-dir>/scripts/hub.py" sync --root "<project-root>"
  ```
- Recommended model split in `dsh`: run the **Coordinator** on a high-reasoning
  tier (e.g. DeepSeek Pro / Reasoner) and delegate routine file search, coding,
  and test runs to lighter worker subagents.
- If running in `dsh web` with Creator mode enabled, you can optionally offer to
  build a small Cordis UI overlay plugin that reads `.one-chat/threads.json` and
  `.one-chat/MEMORY.md` directly in the web sidebar.
- For pre-existing work outside this session, `hub.py sync` automatically
  surfaces active git worktrees and uncommitted changes so the Hub can adopt
  them cleanly.

## 2. Spawning & Managing Threads

- **New thread (`@deepseek-ai/dsh-subagent`)**:
  - Spawn or fork subagents in-process or as background tasks while keeping
    parent-child session tracking and cancellation boundaries intact.
  - Define strict file ownership in the brief, and use git worktrees
    (`git worktree add`) when multiple coding subagents modify overlapping
    areas in parallel.
  - Record the child session ID / branch in `--harness-id` via
    `scripts/hub.py thread-add`.
- **Closing the loop**:
  - As each subagent returns its 4-part contract (`Outcome`, `Changed`,
    `Memory`, `Next / Blockers`), update `.one-chat/threads.json` and
    `.one-chat/MEMORY.md` immediately so context survives across restarts.
