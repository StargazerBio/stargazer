---
title: notebook-claude-sessions
status: doing
priority: normal
created: 2026-11-29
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

The pod keeps the Claude project folder of the notebook's folder (the directory
of `SG_NOTEBOOK_PATH`, where marimo's panel and terminal both start) under
`users/<subject>/claude-sessions/<key of that folder>/` in the workspace store,
beside the sign-ins.

- Claude Code resolves symlinks in its working directory before taking the key
  (measured: a cwd of `/workspace/slugx` linked to `/tmp/real/target` writes to
  `-tmp-real-target`), and a workspace notebook's folder is the volume's mount,
  a link. So the store is keyed by the folder's own path, which is stable per
  notebook (`/workspace/<slug>`), and the local folder by its resolved path,
  which is known only once the volume is mounted.
- Restored in the proxy's `lifespan`, after the mount and before it serves, in
  edit mode only (the agents are edit mode's), so the panel's first
  `session/load` finds it.
- Saved by the same passes as the volume and the sign-ins: every file under the
  folder whose size or modification time changed is uploaded. Nothing is
  deleted from the store.

- [x] Proxy: restore and save the notebook's Claude sessions
- [x] Unit tests in `tests/unit/test_proxy.py`
- [x] Docs: the proxy's module docstring, `docs/architecture/runtime.md`
- [x] Local: a session made in one container resumes in the next on the same store
- [ ] Union, as the test account: a panel session resumes after the pod restarts

## Verification recipe: notebook-claude-sessions

A Claude session started in a notebook, in the agent panel or with `claude` in
the terminal, resumes in the notebook's next pod: the panel reopens its tab on
the same conversation, and `claude --resume` lists it.

### Sub-features

- S1: a transcript written in the notebook's folder is saved to
  `users/<subject>/claude-sessions/<key of the folder>/` within one pass.
- S2: the next editing pod restores it under the key of the folder's resolved
  path, the one Claude Code uses (the volume's mount is a link).
- S3: `session/load` for that session id replays its history.

### How to get to it (user POV)

Open a notebook in edit mode, use Claude in the agent panel or the terminal,
close it; open it again later.

### Driving it

Locally, from the worktree:

1. `docker build -f runtime/Dockerfile -t stargazer:sessions .`
2. `docker run -d --name sg1 -p 8091:8080 -v <empty dir>:/store
   -e STARGAZER_WORKSPACE_ROOT=/store -e SG_OWNER_SUBJECT=tester
   -e SG_SAVE_INTERVAL_SECONDS=5 stargazer:sessions`
3. A transcript without a sign-in (a fake key still writes one):
   `docker exec -w /workspace/notebooks/tutorials sg1 bash -c 'ANTHROPIC_API_KEY=sk-ant-fake claude -p "remember the word pelican"'`.
   Within 5 s `<dir>/users/tester/claude-sessions/-workspace-notebooks-tutorials/<id>.jsonl`
   exists (S1).
4. `docker stop sg1`, run step 2 again as `sg2`: its log says
   `[sg] restored 1 Claude session file(s)` (S2).
5. Over `ws://localhost:8091/__sg__/agent/claude`, send ACP `initialize`, then
   `session/load {sessionId: <id>, cwd: /workspace/notebooks/tutorials, mcpServers: []}`:
   the agent replays `user_message_chunk 'remember the word pelican'` and the
   reply, then answers the load with the session's modes (S3).

On Union, as the test account: push `ghcr.io/stargazerbio/debug:notebook-claude-sessions`,
deploy the test account's dashboard with it (infra's `verify-dashboard`),
create a workspace notebook, open it in edit mode, run step 3's command in
its terminal from the notebook's folder, check
`aws s3 ls --profile claude --recursive s3://stargazerbio-users/users/<subject>/claude-sessions/`,
stop the app, open the notebook again, and check `ls ~/.claude/projects/*/`
in the terminal and the restore line in the pod's log.

### Gotchas

- Claude Code resolves symlinks in its cwd before naming the project folder,
  so a workspace notebook's local folder is named after where its mount points,
  not `/workspace/<slug>`.
- The agent's env drops `*_KEY`, so a fake `ANTHROPIC_API_KEY` reaches
  `claude` in the terminal but not the panel's agent.

Left for later: a notebook deleted from the dashboard leaves its sessions in
the store (infra), and OpenCode's sessions aren't kept.

Related: [[board]], [[marimo-terminal]]
