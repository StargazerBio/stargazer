---
title: notebook-claude-sessions
status: done
priority: normal
created: 2026-11-29
pr: 182
---

Claude sessions in a notebook survive the pod. Today a session in the agent
panel or in `claude` in the terminal is gone once the pod idles: marimo's panel
remembers each tab's Claude session id in the browser
(`marimo:acp:sessions:v1`) and calls `session/load` on it when it reconnects,
but a new pod has no transcript, so the load fails and marimo opens a new
session in its place. Claude Code keeps a session's transcript, its subagents'
and the project's memory under `~/.claude/projects/<key>/`, where `<key>` is
the session's working directory with every character other than a letter or
digit turned into `-`.

## Plan

A pod holds one notebook, so once its volume is mounted the launch script makes
`~/.claude/projects` a link to `.claude-sessions` in the notebook's folder.
The sessions are then part of the notebook's volume: the save passes commit
them with the notebook, and the next pod mounts them back. No store objects of
their own, no restore or save code, and they're deleted with the notebook.

Claude Code names a session's folder after its resolved working directory
(measured: a cwd of `/workspace/slugx` linked to `/tmp/real/target` writes to
`-tmp-real-target`), which in a pod is the mount, `/uvol/mnt` (measured in two
pods of the same notebook), so the folder inside `.claude-sessions` is
`-uvol-mnt` in every pod.

A first cut kept the sessions under their own per-user S3 prefix with restore
and save code in the proxy; replaced by the volume, which needs none of it.

- [x] Launch script: link `~/.claude/projects` into the volume after the mount
- [x] Docs: `docs/architecture/runtime.md`, `docs/guides/notebook-agents.md`
- [x] Union, as the test account: a panel session resumes after the pod restarts

## Verification

Union, `u-pryce`, image `ghcr.io/stargazerbio/debug:notebook-claude-sessions`,
notebook `agent-mcp-probe` in edit mode: `~/.claude/projects` was a link to
`/workspace/agent-mcp-probe/.claude-sessions`, and a transcript written in the
terminal landed at `.claude-sessions/-uvol-mnt/<id>.jsonl`. After
`update app --deactivate` and a relaunch, the new pod's volume held it, the
panel's Claude tab reconnected to the same session with its history, and Claude
answered `heron` from the first pod's turn. Torn down: every app in `u-pryce`
stopped, no live runs.

## Verification recipe: notebook-claude-sessions

A Claude session started in a workspace notebook, in the agent panel or with
`claude` in the terminal, resumes in the notebook's next pod.

### Sub-features

- S1: `~/.claude/projects` links to `.claude-sessions` in the notebook's
  folder, and a session's transcript lands there.
- S2: after the pod stops, the next pod's volume holds the transcript.
- S3: the panel's Claude tab reconnects to that session with its history, and
  the agent remembers it.

### How to get to it (user POV)

Open a workspace notebook in edit mode, use Claude in the agent panel or the
terminal, close it; open it again later.

### Driving it

Workspace notebooks need a volume, so this runs on Union only.

1. Push the branch's image to `ghcr.io/stargazerbio/debug:<slug>` and deploy
   the test account's dashboard with it (infra's `verify-dashboard`).
2. Open a workspace notebook in edit mode. In its terminal (or from the page,
   with a websocket to `/terminal/ws`, sending the command and `\r`):
   `ls -la ~/.claude/` shows `projects -> /workspace/<slug>/.claude-sessions`.
   A transcript without a sign-in:
   `ANTHROPIC_API_KEY=sk-ant-fake claude -p "remember the word heron"`, then
   `find .claude-sessions -name '*.jsonl'` names it (S1).
3. `flyte --config ~/.flyte/union.yaml update app nb-<slug>-edit --deactivate -p u-pryce -d development`,
   wait for STOPPED, open the notebook again: the same file is under
   `.claude-sessions/-uvol-mnt/` (S2).
4. Add a Claude tab to the page's `localStorage['marimo:acp:sessions:v1']` with
   the session's id as `externalAgentSessionId`, make it active and reload:
   the panel shows the session's history. With the account's Claude sign-in,
   ask which word it was told to remember: `heron` (S3).
5. `union_dashboard.py teardown`.

### Gotchas

- Claude Code resolves symlinks in its cwd before naming the project folder,
  so the folder is `-uvol-mnt`, the mount, not `-workspace-<slug>`.
- The agent's env drops `*_KEY`, so a fake `ANTHROPIC_API_KEY` reaches
  `claude` in the terminal but not the panel's agent.
- marimo's terminal button doesn't open the panel in the in-app browser pane;
  the page's websocket to `/terminal/ws` does the same job.

Left for later: OpenCode's sessions aren't kept.

## Outcome

Shipped in PR 182: once a workspace notebook's volume is mounted, the launch
script makes `~/.claude/projects` a link to `.claude-sessions` in the
notebook's folder, so Claude Code's sessions are committed with the notebook
and resumed in its next pod. Verified on Union as the test account: a
transcript written in one pod was in the next pod's volume, the panel's Claude
tab reconnected to the session, and Claude answered `heron` from the first
pod's turn. No review comments. Left: OpenCode's sessions aren't kept.

Related: [[board]], [[marimo-terminal]]
