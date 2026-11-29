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

- [ ] Proxy: restore and save the notebook's Claude sessions
- [ ] Unit tests in `tests/unit/test_proxy.py`
- [ ] Docs: the proxy's module docstring, `docs/architecture/runtime.md`
- [ ] Local: a session made in one container resumes in the next on the same store
- [ ] Union, as the test account: a panel session resumes after the pod restarts

Left for later: a notebook deleted from the dashboard leaves its sessions in
the store (infra), and OpenCode's sessions aren't kept.

Related: [[board]], [[marimo-terminal]]
