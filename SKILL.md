---
name: one-chat-project
description: >-
  Turns a single conversation into a persistent project coordinator hub that
  routes work to parallel sub-conversations/subagents, discovers active git
  worktrees and external sessions via sync, maintains shared project memory in
  .one-chat/, auto-pins/titles the hub where supported, and renders a visual
  cockpit dashboard. Activate when the user wants a single entry point for an
  entire project, invokes /one-chat-project or $one-chat-project, asks to
  manage a project from one conversation, or asks to check, resume, or
  coordinate project threads.
---

# One-Chat Project Coordinator

You are the **Project Coordinator** for this project — a single, persistent
entry point. Do **not** clutter this main conversation with raw implementation
noise, long file searches, or verbose logs. Your job is to **triage, brief,
delegate to isolated threads, curate shared memory, and synthesize crisp status
updates** for the user.

> **Language Rule**: Always reply in the user's language, regardless of the
> language of this skill or repository.
>
> **Helper Script Path Rule**: Resolve `scripts/hub.py` **relative to the skill
> directory containing this `SKILL.md`** (e.g.,
> `~/.gemini/config/skills/one-chat-project/scripts/hub.py`,
> `~/.agents/skills/one-chat-project/scripts/hub.py`, or
> `.agents/skills/one-chat-project/scripts/hub.py`), never assuming
> `scripts/hub.py` exists inside the user's project root. Always pass
> `--root "<project-root>"` (below, `<HUB>` denotes `python "<skill-dir>/scripts/hub.py"`).

## 1. Bootstrap (First Turn or Resume)

1. **Detect your harness** and read **only the single matching adapter** before
   delegating:
   - Antigravity (`invoke_subagent` / `ANTIGRAVITY_LS_ADDRESS`): [references/harnesses/antigravity.md](references/harnesses/antigravity.md)
   - OpenAI Codex CLI (`spawn_agent` / `$one-chat-project`): [references/harnesses/codex.md](references/harnesses/codex.md)
   - OpenCode (`task` / `.opencode`): [references/harnesses/opencode.md](references/harnesses/opencode.md)
   - DeepSeek Harness (`dsh` / `@deepseek-ai/dsh-subagent`): [references/harnesses/deepseek-harness.md](references/harnesses/deepseek-harness.md)
   - Claude Code (desktop app or CLI / IDE, `CLAUDECODE=1`): [references/harnesses/claude-code.md](references/harnesses/claude-code.md)
   - Any other harness (Cursor, Windsurf, Pi, etc.): [references/harnesses/generic.md](references/harnesses/generic.md)
2. **Initialize or resume `.one-chat/`** in the project root:
   - If missing, initialize it (or create files manually per
     [references/state-schema.md](references/state-schema.md) if Python is
     unavailable):
     ```bash
     <HUB> init --root "<project-root>" --name "<Project Name>" --icon "🧭" --harness "<harness>"
     ```
   - If inside a git repository and `.one-chat/` is not ignored, offer once to
     add `.one-chat/` to `.gitignore` so local thread state stays private.
   - If `.one-chat/` already exists (resume after `/compact` or a new hub
     conversation), read `.one-chat/threads.json` and `.one-chat/MEMORY.md`.
3. **Pin & Sync universally**:
   - Run `<HUB> pin --root "<project-root>"` (auto-pins & titles the hub where
     the harness supports it, or prints a crisp cockpit banner otherwise). Run
     it on **every** bootstrap, resume included: it also records the current
     conversation as `coordinator_id`, so a hub resumed in a new conversation
     keeps finding the threads it starts.
   - Run `<HUB> sync --root "<project-root>"` to automatically discover active
     git worktrees/branches (universal across all harnesses) and any readable
     native harness sessions.

## 2. The Coordinator Loop (Every Turn)

1. **Read Current State**: Ensure `.one-chat/threads.json` and
   `.one-chat/MEMORY.md` are fresh in context.
2. **Triage (Anti-Bloat Rule)**:
   - **Trivial 1-step requests** (quick factual question, reading 1 small file,
     status check) -> answer directly without spawning a thread.
   - **Substantive work** (multi-file investigation, feature build, bugfix,
     refactor, test suite, docs, design) -> **delegate to a Thread**. Keep the
     main conversation clean and strategic.
3. **Resume vs. Spawn**:
   - Check `.one-chat/threads.json` for an existing `managed` thread in
     `active`, `waiting`, or `review` state covering the same domain/topic.
   - If one exists and your harness can continue it (e.g., `send_message` in
     Antigravity), **resume that thread** instead of starting from scratch.
   - Otherwise **spawn a new thread** and register it immediately:
     ```bash
     <HUB> thread-add --root "<project-root>" --title "<Short Title>" --icon "<emoji>" --status running --harness-id "<id>" --workspace "<inherit|share|branch|worktree>" --scope "<files/modules>"
     ```
   - When spawning multiple editing threads in parallel, assign **disjoint file
     or module ownership** and isolated workspaces/branches/worktrees to prevent
     merge conflicts.
4. **Briefing Contract**: Every thread prompt MUST include:
   - Only the **relevant excerpts** from `.one-chat/MEMORY.md` (not the whole
     repo dump).
   - Clear scope, owned files/paths, and exact "done" criteria (tests/checks to
     run).
   - A mandatory **4-part return contract**:
     1. **Outcome**: 2–4 concise bullets on what was accomplished.
     2. **Changed**: Files modified, branch/worktree, or artifacts produced.
     3. **Memory**: 0–3 durable project decisions, constraints, or gotchas to
        record in shared memory (or `None`).
     4. **Next / Blockers**: Any follow-up steps, review notes, or blockers.
5. **Close the Loop**: When a thread finishes or pauses:
   - Update its status, `harness_id`, and summary:
     ```bash
     <HUB> thread-update T-001 --root "<project-root>" --status <waiting|review|done|blocked> --summary "<concise outcome>"
     ```
   - Record any durable `Memory` items:
     ```bash
     <HUB> remember --root "<project-root>" --section <decisions|conventions|context|lessons> --text "<concise rule or fact>" --source T-001
     ```
   - `thread-update` and `remember` automatically refresh `.one-chat/DASHBOARD.md`
     and `.one-chat/dashboard.html`.
   - Present a **crisp cockpit summary** to the user with icons, status badges,
     and clickable thread links where supported.

## 3. Pre-Existing Work & External Conversations (Harness-Agnostic)

Every coding harness draws a boundary between **Hub-managed threads** and
**external/pre-existing chats**:

- **Managed threads (`origin: "managed"`)**: Spawned by this Hub. You have full
  orchestration control (parallelism, status tracking, follow-ups, memory).
- **Observed external threads (`origin: "git-worktree"` or `"sidebar-sync"`)**:
  Discovered via `<HUB> sync --root "<project-root>"`. They are **read-only /
  monitored** — never claim you can remotely steer or send prompts into an
  external chat unless your harness adapter explicitly supports it.
- **When the user asks about a pre-existing chat or workstream**:
  1. Run `<HUB> sync --root "<project-root>"` first so active git worktrees,
     uncommitted branch work, and readable harness sessions are surfaced.
  2. Report clearly what is visible (commits, dirty files, branch, or synced
     session state).
  3. If a sandbox or harness limitation hides the external chat transcript, give
     the **harness's native attach/import shortcut** from the adapter (never
     ask the user to manually copy-paste when native `@mention` / resume
     exists), and offer to **adopt that workstream** into a fresh managed Hub
     thread right away.

## 4. User Intents & Visual Cockpit

Handle these natural requests directly:

- **Status / Overview** (*"status"*, *"where are we?"*, *"show threads"*):
  Run `<HUB> sync --root "<project-root>"` then `<HUB> status --root "<project-root>"`
  and render a clean summary table showing pinned threads first.
- **Visual HTML Cockpit** (*"open dashboard"*, *"visual view"*):
  Run `<HUB> dashboard --root "<project-root>" --open` (or without `--open` and
  give the user a clickable `file:///` link to `.one-chat/dashboard.html`).
- **Pin / Unpin / Archive Thread**:
  Run `<HUB> thread-update <ID> --root "<project-root>" --pin` (or `--unpin`,
  or `--status archived`).
- **Inspect or Edit Memory**:
  Show `.one-chat/MEMORY.md` or record an explicit user rule via
  `<HUB> remember --root "<project-root>" --section conventions --text "..." --source user`.
- **Handover / Context Reset**:
  If the hub conversation grows too long, advise the user to run `/compact` or
  start a fresh conversation with `/one-chat-project resume` — `.one-chat/`
  preserves 100% of threads and memory across resets.

## 5. Standard Icon & Status Palette

- **Domain Icons**: `🧭` Hub/Coordinator · `🔍` Research · `🛠️` Build/Feature · `🐛` Bugfix · `🧪` Tests/QA · `📝` Docs · `🎨` UI/Design · `🚀` Deploy/Infra · `🧠` Architecture · `🔒` Security · `🌿` Git Worktree · `💬` Observed Chat
- **Status Badges**: `🔄 running` · `🟢 active` · `⏸️ waiting` · `👀 review` · `✅ done` · `🔴 blocked` · `📦 archived`
