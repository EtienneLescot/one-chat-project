# Project memory and resources

Run these commands through the installed skill's `scripts/hub.py`. Each example
uses the global project named `Film`. Substitute `--root "<folder>"` for
`--project Film` when working with local state.

## Keep the current decision in one place

Read `MEMORY.md` before assigning work. Reuse an existing key for a change to
the same decision, preference or constraint. Choose a new key only for a
distinct subject. A key applies across the whole project, including every
thread. Use lowercase letters, digits, dots, underscores and hyphens, starting
with a letter or digit.

```sh
<HUB> remember --project Film --section decisions --key teaser.duration --text "90 seconds" --source user
<HUB> remember --project Film --section decisions --key teaser.duration --text "60 seconds" --source user
<HUB> memory-history --project Film --key teaser.duration
<HUB> forget --project Film --key teaser.duration --source user
```

The second command leaves one active duration in `MEMORY.md`. Pass the change
to affected workers. The history includes the previous line as it was last
edited, its section, the reason it left active memory, the source of the
change and the change time. Read history only for an explicit historical
question or to resolve a conflict. Omit `--key` on `memory-history` to see all
changes in chronological order. `forget` retires the fact and keeps its history.

Each active keyed note occupies a single bullet. To edit one manually,
preserve the leading `- [key:teaser.duration]` marker. Duplicate markers
require resolving the ambiguity before another update. For an older unkeyed
note, add the marker immediately after `- ` on that line before revising it
by key. Ordinary `remember` calls without a key keep the existing note format.
Run `<HUB> dashboard --project Film` after a manual edit to refresh both views.

## Find sources and deliverables

Use descriptive titles when the user supplies a source or a thread completes
a deliverable. Use the thread ID or `user` as the source of the reference.

```sh
<HUB> resource-add --project Film --kind source --title "Location notes" --location "https://example.org/notes" --source user
<HUB> resource-add --project Film --kind deliverable --title "Approved storyboard" --location "./Storyboard v2.pdf" --source T-003
<HUB> resources --project Film --kind deliverable --query storyboard
```

Local paths resolve from the command's working directory and must exist at
registration. Use absolute paths when several folders are attached. A web
reference stores the HTTP(S) URL verbatim. Use a share link without secrets.
The library stores references only. Access to each source still depends on
the active client's permissions.

`resources` returns JSON in registration order, newest first. Both filters
are optional. A query matches any part of the title regardless of case.
Registering the same kind, title and location twice returns the original
record. A new location under the same title keeps both versions. Verify
approval from project decisions or the originating thread before describing
a version as approved.
