# Receiving messages during ongoing work

## Project mode

Selecting project mode includes setup of immediate follow-ups. Supply the
current client to the normal initialization command automatically. For example,
`<HUB> init --name "Film" --client codex-desktop`. The user only names the
project. The active client owns the delivery default across its conversations.
Respect any request to keep that default or to limit changes to one chat.
Use `--settings` only for a known active, non-default file profile.

After saving the project, the hub runs setup once per desktop application or
settings file, across projects. Look at the `Follow-ups` result.

- **Native or silent** — proceed immediately. A previous setup attempt
  suppresses repeat prompts and does not prove which value is selected today.
- **Settings** — the helper has applied and verified the profile value.
  Mention a change once and continue. Manual edits and restores take precedence
  on later activations.
- **Check UI** — Codex Desktop has been asked to open Settings if `opened` is
  true. In Antigravity App, open its Settings via the available native controls.
  Use authorized computer control to check the selected value, change it if
  necessary and verify it. If that UI is unavailable, give the remaining step
  once. A launch alone never proves that steering is enabled.
- **Error** — continue the project, report the relevant setup issue briefly
  and leave the profile available for a later retry.

The helper stores its setup marker under `$ONE_CHAT_HOME/steering/` beside
the restoration record. Markers are local to the user. Project files never
select which application or settings file to configure.

## Standalone settings requests

1. Identify the client that owns the message box. A terminal opened by the
   desktop app is still controlled by the desktop composer. If the surface is
   ambiguous, ask which client to configure.
2. Run `status` for that client. This reads the relevant preference without
   creating project state or opening a window. An `enabled` value of `null`
   means the user interface must be checked.
3. Use the user's intent. “Can I enable steering?” calls for an explanation.
   “Open the settings” opens the supported screen. “Enable it in VS Code”
   authorizes changing that profile's default. Explain the scope, which can
   affect other conversations. If the user specifically wants it for this chat
   alone, offer the one-message control when the client exposes one.
4. For a supported settings file, run `apply` or `restore`, then `status` on
   the same profile. For a guided client, use the app's visible controls when
   available and authorized, verify the selected option, or give the exact
   remaining step. A successful `open` only confirms that the launch request
   was sent. Report the scope and the result in one short reply.

Resolve the script relative to the installed skill. The helper prints JSON.
The first command inspects Codex Desktop support. The second opens Settings
when requested.

```sh
python "<skill-dir>/scripts/steering.py" status --client codex-desktop
python "<skill-dir>/scripts/steering.py" open --client codex-desktop
```

For a file-backed client, choose the action matching the request.

```sh
python "<skill-dir>/scripts/steering.py" status --client antigravity-cli
python "<skill-dir>/scripts/steering.py" apply --client antigravity-cli
python "<skill-dir>/scripts/steering.py" restore --client antigravity-cli
```

## Client behavior

| Client | Delivery and scope |
|---|---|
| `codex-desktop` | `open` asks the OS to open [Settings](codex://settings). Under **General → Follow-up behavior**, select **Steer**. The app shows the shortcut for reversing the default once. [OpenAI documentation](https://learn.chatgpt.com/docs/prompting#steering-and-queuing) · [Settings link](https://learn.chatgpt.com/docs/reference/commands) |
| `codex-cli` | During a turn, **Enter** steers and **Tab** queues. This is native behavior. [OpenAI documentation](https://learn.chatgpt.com/docs/prompting#steering-and-queuing) |
| `codex-vscode` | Set `chatgpt.followUpQueueMode` to `steer`. Legacy `interrupt` already steers. **Ctrl/Cmd + Shift + Enter** reverses the setting once. The helper uses standard VS Code user settings by default. For another profile, use **Preferences → Open User Settings (JSON)** to identify its file and pass `--settings "<path>/settings.json"` on each command. Check workspace overrides if behavior differs. [Extension settings](https://learn.chatgpt.com/docs/ide/settings) · [VS Code profiles](https://code.visualstudio.com/docs/configure/settings) |
| `antigravity-app` | Search Settings for **Queued Messages**, then select **Send Immediately**. Delivery follows the active tool call. [Google release notes](https://antigravity.google/docs/changelog/) |
| `antigravity-cli` | Set `queuedMessages` to `send-immediately` in `~/.gemini/antigravity-cli/settings.json`. Check **/config → Queued Messages** for the running session. **Alt + M** reverses the choice once. [Google settings](https://antigravity.google/docs/settings/) |

The file helper saves only the earlier preference and whether it created the
file under `$ONE_CHAT_HOME/steering/` (default `~/.one-chat/steering/`), keyed
by client and file path. Restoring preserves later edits to other settings.
If the file is ambiguous or an operation fails, report the helper's error and
use the native control. Keep the rest of the user's settings private.

## Once a message arrives

Immediate delivery adds input to the current turn. A running tool can still
delay when the coordinator reads it. Delegate long work where supported and
use interruptible waits. Route a correction to the relevant worker, let
independent work proceed, and confirm a cancellation only after the worker
stops. If a client holds a message locally, the coordinator can process it
only once the client delivers it.
