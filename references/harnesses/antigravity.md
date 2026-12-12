# Antigravity Harness Adapter

Antigravity provides native background subagents, workspace isolation, reactive
wakeups, clickable `conversation://<id>` deep links, and a local
`ConversationService` HTTP API for pinning and listing project conversations.

## 1. Auto-Pin, Star, Icon Title & Sync

Use the shared bootstrap with `--harness antigravity`. For immediate follow-ups,
see [steering](../steering.md) and distinguish the App from the CLI.
Use the target from SKILL.md. Pin on request. Scope native discovery to a
known Antigravity project with `--project-id` or `ANTIGRAVITY_PROJECT_ID`.

```bash
python "<skill-dir>/scripts/hub.py" pin <TARGET>
python "<skill-dir>/scripts/hub.py" sync <TARGET>
```

- `pin` calls `ConversationService/UpdateConversation` (via
  `ANTIGRAVITY_LS_ADDRESS`, `ANTIGRAVITY_CSRF_TOKEN`,
  `ANTIGRAVITY_CONVERSATION_ID`) to set `title: "🧭 <Project Name> — Hub"`,
  `pinned: true`, `starred: true`, and `tags: ["one-chat-project", "coordinator"]`.
- `sync` discovers both **git worktrees** (`git worktree list`) and **existing
  Antigravity sidebar conversations** (`ConversationService/ListConversations`
  scoped to `$ANTIGRAVITY_PROJECT_ID`), recording their live `RUNNING`/`IDLE`
  status, summary, and `conversation://<id>` link.

## 2. Sandbox & Pre-Existing Conversations (Important)

- **If `ConversationService` returns `HTTP 403` (*Port ... not allowed for HTTP*)**:
  Antigravity's Terminal Sandbox proxy blocks local HTTP calls to the language
  server (`127.0.0.1`).
  - Use the built-in conversation reference or worktree fallback. Keep the existing sandbox settings.
  - Note that `hub.py sync --sources auto` still succeeds on git worktrees even
    when the sidebar API is sandbox-blocked.
- **Importing context from an existing chat**:
  - **NEVER** tell the user to manually copy-paste a conversation summary.
  - Always tell them to use Antigravity's native **`@` mention** (`@<conversation-name>`)
    directly in this Hub chat — it attaches the other conversation's context in
    one click, even with Sandbox Mode enabled.
- **Control boundary**:
  - `ConversationService` has no `SendMessage` method, so pre-existing sidebar
    chats (`origin: "sidebar-sync"`) are **observed-only** (title, status,
    summary, `conversation://` link).
  - Threads spawned by this Hub via `invoke_subagent` (`origin: "managed"`) have
    **full bidirectional orchestration** (`send_message`, wakeups, isolation).

## 3. Spawning & Resuming Hub Threads

- **New thread (`invoke_subagent`)**:
  - Use `TypeName: "self"` for general coding/research, `"research"` for
    read-only codebase/web exploration, or `"browser"` for live web UI work.
  - Set `Role` to a crisp 2–5 word title matching the thread (e.g., `"Auth Token Fixer"`).
  - Set `Workspace`:
    - `"inherit"` for read-only research, planning, or reviews.
    - `"share"` (preferred) or `"branch"` whenever parallel threads edit files
      concurrently.
  - Save the returned `conversationId` as `--harness-id` in `hub.py thread-add`.
  - After launching background subagents, stop calling tools if you have no
    other local coordination work — Antigravity wakes you up automatically when
    a subagent finishes.
- **Resume existing thread (`send_message`)**:
  - When a follow-up belongs to an existing `managed` `waiting`/`active` thread,
    call `send_message(Recipient="<conversationId>", Message="...")` instead of
    spawning a duplicate subagent, and set status back to `running`.
- **Inspect or clean up (`manage_subagents`)**:
  - Use `manage_subagents(Action="list")` to check live subagent states.
  - Only `kill` a subagent after its branch/edits are merged or integrated and
    the thread is marked `done` or `archived`.

## 4. Clickable Thread Links in Replies

Always format Antigravity thread references as clickable links so the user can
open any sub-conversation in one click:

```markdown
- 🔄 **T-001** — [Auth Token Fixer](conversation://1234abcd-...) (`share` · `src/auth/`)
```

## 5. Escalation Options

- **Large structured fan-out** (e.g. reviewing/migrating 10+ files uniformly):
  Use `run_workflow` (`parallel()` / `pipeline()`) and log the workflow as a
  single parent thread in `<state-dir>/threads.json`.
- **User explicitly wants independent sidebar conversations**:
  Use `ConversationService/CreateConversation` (see the built-in
  `conversations` skill) with `$ANTIGRAVITY_PROJECT_ID` and group them using
  `conversationGroupId`. Note that those chats do not auto-wake the parent
  conversation, so prefer `invoke_subagent` for day-to-day coordinator threads.
