# 🧭 one-chat-project

**One conversation to run your entire project** — bringing the **Coordinator + parallel sub-conversations + shared evolving memory + visual cockpit** workflow (inspired by Anthropic's redesigned Claude Projects) to **Antigravity, OpenAI Codex CLI, OpenCode, DeepSeek Harness (`dsh`), Claude Code, Cursor**, and any [Agent Skills](https://agentskills.io)-compatible coding agent.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Agent Skills Standard](https://img.shields.io/badge/Agent%20Skills-SKILL.md-7c3aed)](https://agentskills.io)
[![Zero Dependencies](https://img.shields.io/badge/Python-3.8%2B%20stdlib%20only-059669)](scripts/hub.py)

---

## Why?

Once you experience managing an entire project from **one pinned project conversation** — where a Coordinator scopes tasks, spawns isolated parallel threads, preserves shared memory across workstreams, and keeps the main chat clean — going back to juggling 15 disconnected chat tabs feels broken.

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
    C <--> M[(🧠 Project memory & threads.json)]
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

| Capability | Antigravity | OpenAI Codex | OpenCode | DeepSeek Harness | Generic / Others |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Single Coordinator Loop (`SKILL.md`) | ✅ | ✅ | ✅ | ✅ | ✅ |
| Parallel Subagents / Threads | ✅ `invoke_subagent` | ✅ `spawn_agent` | ✅ `task` / `context: fork` | ✅ `@deepseek-ai/dsh-subagent` | ✅ Native or Handoff files |
| Isolated Code Workspaces | ✅ `share` / `branch` | ✅ `git worktree` | ✅ `git worktree` | ✅ `git worktree` | ✅ `git worktree` |
| Auto-Pin, Star & Icon Title (`🧭`) | ✅ `hub.py pin` (`ConversationService`) | Banner fallback | Banner fallback | Optional Cordis plugin | Banner fallback |
| Auto-Discover Existing Work (`hub.py sync`) | ✅ Git worktrees + Sidebar chats | ✅ Git worktrees | ✅ Git worktrees | ✅ Git worktrees | ✅ Git worktrees |
| Clickable Thread Deep Links | ✅ `conversation://<id>` | `codex://threads/<id>` or `/subagents` | Task IDs | Session IDs | File links |
| Shared `MEMORY.md` & `DASHBOARD.md` | ✅ | ✅ | ✅ | ✅ | ✅ |
| Offline Visual HTML Cockpit | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## Start from a chat

> Use $one-chat-project to coordinate my film, Exolune. Prepare a storyboard
> and research music. Keep me informed when you need a decision.

Then send a follow-up such as “Make the trailer 60 seconds” or “Show me the
latest storyboard”. The coordinator handles questions, steers relevant workers,
and delegates independent tasks. Ask to resume by project name in a new chat.

**Immediate follow-ups.** Starting project mode includes one-time setup for
the current client. The preference applies across that app or user profile.
Codex CLI already steers with Enter. VS Code and Antigravity CLI can be
configured automatically. Desktop apps may need one selection in Settings.
You can ask to keep your current default when starting, or restore a previous
file preference later. Other projects reuse the setup.
[Client behavior, scope and commands](references/steering.md)

## Project storage

By default, state lives in `~/.one-chat/projects/<id>/`. Override the base
directory with `ONE_CHAT_HOME`. A project can start without files or Git and
can span several folders. Existing local projects use `--root "<folder>"`.
The same option creates local state on request. To see the commands directly,
run the following from the installed skill directory.

```sh
python scripts/hub.py init --name "Exolune" --goal "Finish the short film"
python scripts/hub.py projects
python scripts/hub.py status --project "Exolune" --context
python scripts/hub.py dashboard --project "Exolune" --open
```

Add or detach a folder with `init --project "Exolune" --folder "<path>"` or
`--detach-folder "<path>"`. The hub reads linked workspaces during Git
discovery. Explicitly select a project when multiple projects share one chat.
The [state schema](references/state-schema.md) covers on-disk files, locking
and legacy compatibility. The [context guide](references/context.md) shows
how to update a decision, review earlier values, and find sources and outputs.

## Execution and discovery

- Workers follow the active client's execution and permission model. Local
  workers may pause or stop when the machine sleeps or the host exits.
- Git worktrees and existing sidebar conversations are observed by default.
  The [Codex adapter](references/harnesses/codex.md) uses available host tools
  for relevant chats. [Antigravity](references/harnesses/antigravity.md)
  can use scoped native discovery or conversation mentions.
- The client controls delivery of pending messages. An active tool call may
  delay a follow-up even with immediate delivery enabled.

---

## Contributing & License

Pull requests for additional harness adapters (in `references/harnesses/`) and dashboard improvements are very welcome!

Released under the [MIT License](LICENSE).
