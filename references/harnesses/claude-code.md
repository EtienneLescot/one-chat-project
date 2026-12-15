# Claude Code Harness Adapter

Claude Code runs on two surfaces with very different orchestration power.
Detect which one you are on before delegating:

| Surface | How to recognise it | Hub threads are… |
| :--- | :--- | :--- |
| **Claude Code desktop app** (Code tab) | `CLAUDE_CODE_ENTRYPOINT=claude-desktop`, and `mcp__ccd_session__*` / `mcp__ccd_sidebar__*` tools are available | real **sidebar sessions** (own worktree, user can open and steer them) **plus** subagents |
| **Claude Code CLI / IDE extension** | `CLAUDECODE=1` without the desktop tools | **subagents** (`Agent` tool), optionally in git worktrees |

`hub.py` auto-detects both as `--harness claude-code` (via `CLAUDECODE`), and
records the hub's own session ID (`CLAUDE_CODE_HOST_SESSION_ID`, i.e.
`local_<id>` on desktop, else `CLAUDE_CODE_SESSION_ID`) as `coordinator_id`.
Every `pin` refreshes it, so a hub resumed in a new session takes over the
threads; `import-sessions` relies on it to find the sessions the hub started.

> **Host rules win.** The desktop app's system prompt defines when sessions may
> be started, offered or proposed, and when to use a subagent instead. This
> adapter never overrides it: when the two disagree, follow the host.

## 1. Bootstrap: Init, Title, Pin & Sync

```bash
python "<skill-dir>/scripts/hub.py" init --root "<project-root>" --name "<Project>" --harness claude-code
python "<skill-dir>/scripts/hub.py" pin  --root "<project-root>"
python "<skill-dir>/scripts/hub.py" sync --root "<project-root>"
```

- **Desktop:** `pin` prints the hub title and the two tool calls to make, since
  pinning goes through the app's tools, not an HTTP API:
  - `mcp__ccd_session_mgmt__set_session_title` with `session_id: "self"` and
    `title: "🧭 <Project> — Hub"` (if the user set the title themselves the app
    asks them to approve; do not insist).
  - `mcp__ccd_sidebar__set_pinned` with `session_id: "self"`, `pinned: true`.
  - Optionally, **only if the user asks**, create a sidebar section
    `🧭 <Project>` (`create_section`) and file the hub and its threads there
    (`move_sessions`): moving other sessions asks the user first.
- **CLI / IDE:** no pinning API. Show the cockpit banner `pin` prints and tell
  the user they can rename the session with `/rename` and reopen it later with
  `claude --resume` (or `/resume`).
- **Python missing:** create `.one-chat/` by hand per
  [../state-schema.md](../state-schema.md); everything else still applies.

## 2. Choosing the Thread Primitive (Desktop)

The desktop app gives the hub two primitives. Pick per task, not per habit:

| Use a **subagent** (`Agent` tool) when… | Use a **session** (`mcp__ccd_session__start_session`) when… |
| :--- | :--- |
| the hub needs the result **in this turn** (research, reading across many files, a review, a check) | the work is a **task of its own**: it outlives this turn, ends in its own branch/PR/change, and the user may want to open, steer or review it apart from the hub |
| it is a piece of the task at hand | it is an independent workstream (a feature, a bugfix, a doc set) |
| `--workspace inherit` (read-only) or `isolation: "worktree"` for edits | `use_worktree: true` for edits (default in a git repo); `false` only for read-only work |
| `--harness-id <agent id>` | `--harness-id local_<id>` (from the tool result), `--workspace worktree` |

### Starting a session thread

1. **Initiation** (follow the host rules):
   - `"user_asked"` — the user asked for parallel/background/separate work, or
     told you to start this piece now. Starts immediately.
   - `"own_initiative"` — a workstream **you** identified that the user has not
     asked for: shows a proposal card, nothing runs until they start it.
     Register it as `--status waiting` until it starts.
2. **Brief** (`context: "fresh"`, `prompt` + `background` ≥ 80 chars): the
   one-chat **Briefing Contract** — relevant `MEMORY.md` excerpts, owned
   files/modules, done criteria, and the **4-part return contract** (`Outcome`,
   `Changed`, `Memory`, `Next / Blockers`) as the last thing the session writes
   in each turn. Use `context: "fork"` only while the hub conversation is short
   and the task leans on it.
3. **Name** it after the thread (`name: "t-001-auth-fix"`) and give
   `branch_name` the same slug so its worktree branch is recognisable.
4. **Register** right away, in the same turn as `start_session`, before
   anything else (a session the hub started but did not register drops out of
   the cockpit; the reconciliation below catches it, but only afterwards):
   ```bash
   python "<skill-dir>/scripts/hub.py" thread-add --root "<project-root>" --title "Auth fix" --icon "🐛" \
     --status running --harness-id "local_<id>" --workspace worktree --scope "src/auth/"
   ```
   When the session's branch is known (from its report or `list_sessions`),
   record it so `sync` does not list its worktree a second time:
   `thread-update T-001 --branch "<full branch name>"`.
5. Parallel editing sessions get **disjoint file ownership**. Two writers never
   share files.

### While sessions run

- **Do not poll.** When a session started from the hub ends a turn and the hub
  is idle, the app wakes the hub with a `<side-sessions-event>` message quoting
  the session's latest report. That is the hub's wake-up signal.
- **A report is not proof.** Before marking a thread `review`/`done`, check its
  diff, branch or PR. Then close the loop (`thread-update`, `remember`).
- **Follow-ups** go to the existing session with `SendMessage` (`to:
  "local_<id>"`), not a new session; set the thread back to `running`.
- **Reconcile state** on resume and on every "status" request:
  1. Call `mcp__ccd_session_mgmt__list_sessions` with `{"linked": true}`.
  2. Write the returned JSON array, unchanged, to a temporary file and run:
     ```bash
     python "<skill-dir>/scripts/hub.py" import-sessions --root "<project-root>" --file "<tmp>.json"
     ```
     It refreshes every tracked thread (`harness_thread_id` = `sessionId`) and
     **adds any session the hub started (`startedBy` = `coordinator_id`) that
     was never registered**. Rename and scope those new threads afterwards
     (`thread-update`), after reading their report.
  3. Run `hub.py sync` for git worktrees.

  Status mapping applied by `import-sessions`:

  | session `state` | thread status |
  | :--- | :--- |
  | `working` | `running` |
  | `needs_input` | `blocked` (the user must answer in that session) |
  | `unread` | `review` (a report to check), unless already `done` |
  | `idle` | `review` if the thread was `running`, else unchanged |
  | `failed` | `blocked` |
  | archived | `archived` |

  Without Python, apply the same mapping by hand.

### Merging and cleanup

Each session commits to **its own branch**; the hub checkout has none of that
work until it is merged. Before anything that needs the pieces together, name
each branch by its full ref (`refs/heads/…`) and **ask the user** whether to
merge them here. Never push those branches. Once a thread is `done`, you may
offer to archive its session (`archive_session`), only on the user's yes.

## 3. Thread Primitive (CLI / IDE)

- Spawn threads with the `Agent` tool: `run_in_background: true` for parallel
  work, `isolation: "worktree"` for editing threads (one worktree per writer).
- Register the returned agent ID with `thread-add --harness-id <agent id>`.
- You are notified when a background agent finishes. Do not poll or sleep.
- Continue an existing thread with `SendMessage` to its agent ID instead of
  spawning a duplicate.
- Agents cannot outlive the hub session. For a workstream that must, give the
  user a ready-to-paste brief for a new `claude` session in a
  `git worktree add ../wt-T-00N -b thread/T-00N-<slug>` checkout and register it
  as `--workspace worktree --branch thread/T-00N-<slug>`.

## 4. Pre-Existing Sessions

- **Desktop:** `list_sessions` (without `linked`) shows the user's other
  sessions: title, state, branch, PR. Report them as observed context. The app
  can deliver a message to another session (`send_message`), but only do so
  when the user asks; otherwise offer to **adopt** the workstream into a new
  hub thread (a fresh session cut from its branch with `source_branch`).
- **CLI:** `hub.py sync` surfaces git worktrees; point the user to
  `claude --resume` to reopen an older session.
- Never ask the user to copy-paste a transcript:
  `mcp__ccd_session_mgmt__search_session_transcripts` (desktop) can find what
  an earlier session said.

## 5. Clickable Thread Links in Replies

- **Desktop:** link sessions as `[T-001 Auth fix](#local_<id>)`. The app opens
  the session on click. In text that leaves the app (PR description, Slack,
  `MEMORY.md`), use the `link` field from `list_sessions` instead.
- **CLI:** show the agent ID or branch.

```markdown
- 🔄 **T-001** — [Auth fix](#local_1234abcd-…) (`worktree` · `src/auth/`)
```

## 6. Escalation Options

- **Large uniform fan-out** (10+ files reviewed or migrated the same way): the
  `Workflow` tool, **only** when the user has opted into multi-agent
  orchestration. Log the run as one parent thread.
- **Cloud sessions** (`start_session` with `target: "cloud"`): only when the
  user asks to run something in the cloud. They keep running while the computer
  sleeps but never wake the hub: register them with `--workspace cloud` and
  check them on the next "status".
