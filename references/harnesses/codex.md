# OpenAI Codex adapter

Use the shared bootstrap with `--harness codex`. Commands here use the
`<HUB>` and `<TARGET>` placeholders defined in [SKILL.md](../../SKILL.md).
`CODEX_THREAD_ID`, when available, associates the coordinator with the project.
The hub's own project ID is independent of the desktop project ID and Git.

## Follow-ups

Include the active client in the shared project-mode activation. See
[steering](../steering.md) for Desktop, VS Code and CLI setup. In Desktop
the first `check-ui` result calls for checking **General → Follow-up behavior
→ Steer**. Use authorized UI control where available. If inaccessible,
give that path and [Open Settings](codex://settings) once. The preference
applies across the app. Follow-ups require no special phrase.

## Active work

- Delegate independent substantive tasks with `spawn_agent` when available,
  within the host's limits. Use separate files or isolated workspaces for
  parallel writers. Follow the project's own worktree location rules.
- Record a worker's real ID, title and scope. On a correction, use
  `send_message` for an active worker or `followup_task` to continue a
  completed worker when available. `interrupt_agent` is for cancellation.
  Check the result using the host's live agent list or return message.
- Use interruptible waiting and respond to steering before resuming the wait.
  In the CLI, `/subagents` opens agent threads. Verify results and integrate
  only the requested work before marking a thread done.

## Existing work

- Desktop capabilities vary. Discover the host's project and thread tools.
  For requests about existing work, use `list_projects`, `list_threads`
  and `read_thread` where available. Check project membership and start
  with metadata. Only use relevant transcripts. A working directory alone
  can belong to several projects.
- Link a relevant external session with `<HUB> thread-add <TARGET> --observed
  --harness-id "<native-thread-id>" --title "<title>" --summary "<summary>"`.
  Repeated registration returns the same record. Use `thread-update` for new
  observations. Valid local thread UUIDs become `codex://threads/<id>` links.
- Use native `wait_threads` for a requested check where available. Creating
  sidebar chats or sending a message to another chat requires explicit user
  authorization. Keep delegated tasks on native subagents. A request to
  monitor a chat grants observation only.
- Where session tools are absent, `<HUB> sync <TARGET>` discovers secondary
  Git worktrees of attached directories. Those entries describe file state.
  Use `codex resume` or a new worker with the available context when a
  previous session cannot be reached.

[Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
· [Desktop links](https://learn.chatgpt.com/docs/reference/commands)
