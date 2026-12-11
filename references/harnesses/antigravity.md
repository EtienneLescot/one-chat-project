# Antigravity Harness Adapter

Antigravity provides native background subagents, workspace isolation, reactive
wakeups, clickable `conversation://<id>` deep links, and a local
`ConversationService` HTTP API for pinning and titling conversations.

## 1. Auto-Pin, Star & Icon Title for the Hub

On bootstrap (first turn in a project), run:

```bash
python scripts/hub.py pin-antigravity
```

This reads `ANTIGRAVITY_LS_ADDRESS`, `ANTIGRAVITY_CSRF_TOKEN`, and
`ANTIGRAVITY_CONVERSATION_ID` from the shell environment and calls
`ConversationService/UpdateConversation` to set:
- `title`: `"🧭 <Project Name> — Hub"`
- `pinned`: `true`
- `starred`: `true`
- `tags`: `["one-chat-project", "coordinator"]`

If the terminal sandbox blocks `127.0.0.1` HTTP requests, run that single command
outside the sandbox (or ask the user once) — never fail the workflow if pinning
is unavailable.

## 2. Spawning & Resuming Threads

- **New thread (`invoke_subagent`)**:
  - Use `TypeName: "self"` for general coding/research, `"research"` for
    read-only codebase/web exploration, or `"browser"` for live web UI work.
  - Set `Role` to a crisp 2–5 word title matching the thread (e.g., `"Auth Token Fixer"`).
  - Set `Workspace`:
    - `"inherit"` for read-only research, planning, or reviews.
    - `"share"` (preferred) or `"branch"` whenever parallel threads edit files
      concurrently.
  - Save the returned `conversationId` as `--harness-id` in `scripts/hub.py thread-add`.
  - After launching background subagents, stop calling tools if you have no
    other local coordination work — Antigravity wakes you up automatically when
    a subagent finishes.
- **Resume existing thread (`send_message`)**:
  - When a follow-up belongs to an existing `waiting` / `active` thread, call
    `send_message(Recipient="<conversationId>", Message="...")` instead of
    spawning a duplicate subagent.
  - Update the thread status to `running` via `hub.py thread-update`.
- **Inspect or clean up (`manage_subagents`)**:
  - Use `manage_subagents(Action="list")` to check live subagent states.
  - Only `kill` a subagent after its branch/edits are merged or integrated and
    the thread is marked `done` or `archived`.

## 3. Clickable Thread Links in Replies

Always format Antigravity thread references as clickable links so the user can
open any sub-conversation in one click:

```markdown
- 🔄 **T-001** — [Auth Token Fixer](conversation://1234abcd-...) (`share` · `src/auth/`)
```

## 4. Escalation Options

- **Large structured fan-out** (e.g. reviewing/migrating 10+ files uniformly):
  Use `run_workflow` (`parallel()` / `pipeline()`) and log the workflow as a
  single parent thread in `.one-chat/threads.json`.
- **User explicitly wants independent sidebar conversations**:
  Use `ConversationService/CreateConversation` (see the built-in
  `conversations` skill) with `$ANTIGRAVITY_PROJECT_ID` and group them using
  `conversationGroupId`. Note that those chats do not auto-wake the parent
  conversation, so prefer `invoke_subagent` for day-to-day coordinator threads.
