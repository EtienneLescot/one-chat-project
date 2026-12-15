# 🧭 one-chat-project

**One conversation to run your entire project** — bringing the **Coordinator + parallel sub-conversations + shared evolving memory + visual cockpit** workflow (inspired by Anthropic's redesigned Claude Projects) to **Antigravity, OpenAI Codex CLI, OpenCode, DeepSeek Harness (`dsh`), Claude Code, Cursor**, and any [Agent Skills](https://agentskills.io)-compatible coding agent.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills Standard](https://img.shields.io/badge/Agent%20Skills-SKILL.md-7c3aed)](https://agentskills.io)
[![Zero Dependencies](https://img.shields.io/badge/Python-3.8%2B%20stdlib%20only-059669)](scripts/hub.py)

---

## Why?

Once you experience managing an entire codebase from **one pinned project conversation** — where a Coordinator scopes tasks, spawns isolated parallel threads, preserves shared memory across workstreams, and keeps the main chat clean — going back to juggling 15 disconnected chat tabs feels broken.

Most AI coding harnesses already have subagent primitives, **but lack the single-entry-point project workflow around them**. `one-chat-project` packages that workflow into a zero-friction, portable `SKILL.md` + zero-dependency CLI + offline HTML cockpit.

```mermaid
flowchart LR
    U[👤 You] <-->|One pinned entry point| C[🧭 Coordinator Hub]
    C -->|Brief + Memory excerpt| T1[🛠️ T-001 Feature Thread]
    C -->|Brief + Memory excerpt| T2[🐛 T-002 Bugfix Thread]
    C -->|Brief + Memory excerpt| T3[🔍 T-003 Research Thread]
    T1 -->|4-part contract| C
    T2 -->|4-part contract| C
    T3 -->|4-part contract| C
    C <--> M[(🧠 .one-chat/MEMORY.md & threads.json)]
    C --> D[📊 DASHBOARD.md & dashboard.html]
```

---

## Quick Install

### Universal (Agent Skills CLI)

```bash
npx skills add EtienneLescot/one-chat-project
```

### Manual Install by Harness

| Harness | Global Path | Project Path |
| :--- | :--- | :--- |
| **Antigravity** | `~/.gemini/config/skills/one-chat-project` | `.agents/skills/one-chat-project` |
| **OpenAI Codex CLI** | `~/.agents/skills/one-chat-project` | `.agents/skills/one-chat-project` |
| **OpenCode** | `~/.config/opencode/skills/one-chat-project` | `.agents/skills/one-chat-project` or `.opencode/skills/one-chat-project` |
| **Claude Code** | `~/.claude/skills/one-chat-project` | `.claude/skills/one-chat-project` |
| **DeepSeek Harness (`dsh`)** | Skill directory configured in `dsh` | `.agents/skills/one-chat-project` |

```bash
git clone https://github.com/EtienneLescot/one-chat-project.git ~/.gemini/config/skills/one-chat-project
```

---

## Harness Feature Matrix

| Capability | Antigravity | Claude Code | OpenAI Codex | OpenCode | DeepSeek Harness | Generic / Others |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Single Coordinator Loop (`SKILL.md`) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Parallel Subagents / Threads | ✅ `invoke_subagent` | ✅ Desktop sessions (`start_session`) + `Agent` subagents | ✅ `spawn_agent` | ✅ `task` / `context: fork` | ✅ `@deepseek-ai/dsh-subagent` | ✅ Native or Handoff files |
| Isolated Code Workspaces | ✅ `share` / `branch` | ✅ Per-session worktree / `isolation: worktree` | ✅ `git worktree` | ✅ `git worktree` | ✅ `git worktree` | ✅ `git worktree` |
| Auto-Pin, Star & Icon Title (`🧭`) | ✅ `hub.py pin` (`ConversationService`) | ✅ Desktop sidebar tools (`set_session_title`, `set_pinned`); CLI `/rename` | Banner fallback | Banner fallback | Optional Cordis plugin | Banner fallback |
| Auto-Discover Existing Work (`hub.py sync`) | ✅ Git worktrees + Sidebar chats | ✅ Git worktrees + `list_sessions` | ✅ Git worktrees | ✅ Git worktrees | ✅ Git worktrees | ✅ Git worktrees |
| Clickable Thread Deep Links | ✅ `conversation://<id>` | ✅ `#local_<id>` (desktop) | `/subagents` | Task IDs | Session IDs | File links |
| Shared `MEMORY.md` & `DASHBOARD.md` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Offline Visual HTML Cockpit | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## What You Get in `.one-chat/`

When activated in a project, `one-chat-project` creates a lightweight `.one-chat/` folder (keep it local in `.gitignore` or commit it if you want team-shared project state):

- **`project.json`** — Project title, icon (`🧭`), detected harness, coordinator ID.
- **`threads.json`** — Structured registry (`T-001`, `T-002`, ...) with status (`🔄 running`, `🟢 active`, `⏸️ waiting`, `👀 review`, `✅ done`, `🔴 blocked`, `📦 archived`), pins (`📌`), scope, workspace, and harness IDs.
- **`MEMORY.md`** — Evolving shared memory across 4 sections (*Architecture Decisions*, *Conventions & Constraints*, *Active Context*, *Lessons Learned*).
- **`DASHBOARD.md`** — Auto-updated Markdown summary table.
- **`dashboard.html`** — Zero-dependency offline cockpit UI with dark/light mode, KPI counters, search & status filter chips, pinned filter, clickable `conversation://` links (Antigravity), and rendered project memory.

---

## Usage Examples

- **Start a Project Hub:**
  > *"Use `/one-chat-project` (or `$one-chat-project`) to manage this repo from this conversation."*
  The coordinator initializes `.one-chat/`, runs `hub.py pin` (auto-pinning & titling `🧭 MyRepo — Hub` on Antigravity), and runs `hub.py sync` to surface any active git worktrees or existing sidebar sessions.
- **Delegate Parallel Work:**
  > *"Investigate the slow SQL query, fix the OAuth refresh race condition, and update the API docs."*
  The coordinator spawns `T-001 🔍`, `T-002 🐛`, and `T-003 📝` in parallel isolated contexts, tracks them, and reports back concisely without flooding your main chat.
- **Check Status / Sync External Work / Open Visual Cockpit:**
  > *"Show project status"*, *"Sync active worktrees"*, or *"Open the visual dashboard"*
- **Bring Context from an Existing Chat:**
  On Antigravity, use native **`@<conversation-name>`** mentions right inside your Hub chat to attach context from an older conversation in one click (no copy-paste needed).
- **Survive `/compact` or Start a Fresh Chat:**
  > Open a new chat and say *"/one-chat-project resume"* — the coordinator reads `.one-chat/threads.json` and `.one-chat/MEMORY.md` and picks up seamlessly.

---

## Honest Limitations

- **Local vs. Cloud Execution:** Unlike Anthropic's cloud-hosted Claude Projects VMs, local harnesses run subagents on your machine — background threads pause/stop if your computer sleeps or the app exits.
- **Managed vs. Observed Threads:** Threads spawned *by* the Hub (`origin: "managed"`) have full bidirectional orchestration. Pre-existing standalone chats or git worktrees discovered via `hub.py sync` are **observed read-only** (no harness lets an agent remotely inject prompts into another unrelated chat tab) — though you can reference them natively (e.g. `@mention` in Antigravity) or adopt their branch into a new Hub thread.
- **Native Sidebar UI & Sandbox:** Only harnesses with a local conversation API (currently Antigravity via `ConversationService`) support programmatic pinning, starring, icon titling, and sidebar session listing. On Antigravity, if Terminal Sandbox blocks localhost calls (`HTTP 403`), disable **Project Settings → Sandbox Mode** for that project to unlock native pinning & sidebar sync (`git` worktree sync still works regardless).

---

## Contributing & License

Pull requests for additional harness adapters (in `references/harnesses/`) and dashboard improvements are very welcome!

Released under the [MIT License](LICENSE).
