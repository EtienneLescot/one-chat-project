---
name: one-chat-project
description: >-
  Coordinate a continuing project from one conversation, route follow-ups to
  workers, keep decisions and deliverables, resume work and show project status.
  Use for /one-chat-project, $one-chat-project, “active le mode projet”,
  requests for a project coordinator, follow-ups in an active project chat,
  or requests to diagnose, enable or restore immediate follow-ups (steering,
  envoi immédiat, messages en attente) for this workflow. Supports projects
  with zero or more folders, with or without Git.
---

# One-Chat Project Coordinator

Use the user's language. Resolve the scripts relative to **this SKILL.md**.
Below, `<HUB>` means `python "<skill-dir>/scripts/hub.py"` and `<TARGET>` means
`--project "<stable-id>"` for personal state, or `--root "<folder>"` for local state.
Pass names, text and paths as literal arguments with safe quoting for the shell.

## One activation per conversation

When the user activates project mode, take ownership of coordination for
every subsequent message in this chat until they stop or switch projects.
Treat “Active le mode projet pour Exolune” as the complete request. Start
any work included in that same message. Never require a separate command
to enable steering, start a worker, continue pending work or route a reply.

On activation, select `<CLIENT>` yourself from the chat surface. Use
`--client codex-desktop`, `--client codex-vscode`, `--client codex-cli`,
`--client antigravity-app` or `--client antigravity-cli`. This includes
one-time setup of immediate follow-ups in the active app or user profile.
Mention the wider scope before a first change. If the user limits changes
to this chat, wants to keep current settings, or the client is uncertain,
omit `<CLIENT>` and proceed directly with coordination. Never infer the
client from the current directory or from a terminal tool alone.

Handle the first activation result as described in [steering.md](references/steering.md).
For `check-ui`, use authorized UI control to select and verify the preference
where available. Otherwise give the one remaining step once. Keep working
through setup problems. When setup is silent, continue without discussing it.
Never rerun setup on ordinary messages. A standalone settings or restore
request uses the same guide and needs no project.

## Start or resume

1. A question about the skill itself needs only an answer. For project work
   read the matching adapter before delegation:
   [Codex](references/harnesses/codex.md), [Antigravity](references/harnesses/antigravity.md),
   [OpenCode](references/harnesses/opencode.md), [DeepSeek](references/harnesses/deepseek-harness.md)
   or [generic](references/harnesses/generic.md).
2. Keep the project ID in the conversation. On a fresh start use `<HUB> projects --json`
   to find an explicit name or a unique coordinator ID match. Check for an existing
   local `.one-chat/project.json` when resuming work in a folder. Resolve an
   ambiguous match with the user. Never merge projects by folder or similar titles.
3. For a new project infer its name and objective from the brief. Run
   `<HUB> init --name "<name>" --harness <harness> <CLIENT> --goal "<goal>"`.
   Append `--folder "<path>"` once per relevant workspace, if any. Store the
   returned ID and target it on all following commands. Use `--root` for legacy
   or explicitly local state. With Python unavailable, follow the
   [state schema](references/state-schema.md).
4. On explicit activation of an existing project in a new chat, bind it with
   `<HUB> init <TARGET> --harness <harness> <CLIENT>`. Append
   `--coordinator-id "<native-id>"` if known. On resume or after compaction,
   `<HUB> status <TARGET> --context` loads active memory, thread summaries,
   folders, goal and library. For folder changes use `init <TARGET>` with
   `--folder` or `--detach-folder`.
   Use native pinning per adapter if requested. Run scoped discovery at setup or
   for fresh external status, outside the critical path of urgent corrections.

## Route messages as they arrive

Keep the main conversation available. Delegate substantial or slow work to
native subagents. Use interruptible waits or host wakeups. Avoid lengthy
blocking calls in the coordinator when a worker can run them. Continue following
through to completion, including after a new message.

On every delivered message, use the conversation, active work and recent
deliverables to identify intent. Split independent requests from corrections
even inside one message. Preserve earlier requests unless explicitly superseded.

- **Question** — answer here. A question about progress does not restart work.
- **Correction or detail** — match the referenced deliverable or topic, including
  a `running` thread. Steer that worker first. Resume a paused worker when possible.
  If the original session expired, give a replacement its last summary, relevant
  decisions and remaining work, then update the same record's native ID.
- **New work** — run unrelated tasks concurrently when possible. Respect capacity
  and dependencies. Mark pending work `waiting` and start it when resources free up.
- **Decision** — update the relevant keyed note and send the change to affected
  active workers. Verify any in-flight results against the new decision.
- **Stop** — interrupt only the targeted work, confirm termination before marking
  it paused or archived and preserve partial results. Acknowledge pending stops
  accurately. Ask a single targeted question if the wrong choice would matter.

Do not require IDs, a special prefix, or repeated confirmation to route normal
requests. For active workers distinguish “sent” from “applied”. Never infer that
a stored `running` record proves a live agent exists. Reconcile with host tools
when available after a restart. Report unavailable live state as unverified.

## Delegate and close the loop

- Give each worker a clear scope, relevant decisions, working files, expected
  result and checks. Keep concurrent writes disjoint. Use isolated worktrees
  when appropriate for code. For other projects use distinct files or stages.
- Register the real worker promptly with `<HUB> thread-add <TARGET> --title "<task>"
  --scope "<subject>" --harness-id "<worker-id>" --workspace <workspace>`.
  Request a short return covering outcome, changes, durable decisions and blockers.
- Update via `<HUB> thread-update T-001 <TARGET> --status <status> --summary "<result>"`.
  Verify the output before declaring it done. Record decisions and useful sources
  or deliverables using [context.md](references/context.md).
- For status, show what needs a decision, what is ready to review and what is
  still running. Give direct links where available. For visual overview run
  `<HUB> dashboard <TARGET> --open`. For discovery run `<HUB> sync <TARGET>` and
  use host tools scoped to the current project. Observed work is read-only
  unless the user explicitly authorizes interaction and the host supports it.
- Keep routine responses short. Honor project preferences on frequency, level of
  detail, and parallelism. When multiple results form one deliverable, assemble it.
