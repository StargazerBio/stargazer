---
title: dashboard-respects-holder
status: backlog
priority: normal
created: 2026-12-03
blocked_by:
  - relaunch-save-race
---

Notebook pods now name themselves in the manifest as `holder` while they
have a notebook, and clear it in their final save ([[relaunch-save-race]]).
The dashboard's "a pod has it" check (`_notebook_running` in infra's
`app/workspace.py`) reads only the apps' desired state, so while a stopped
pod is still shutting down, a settings save, copy-over or Sync pull can
write the manifest. The pod's final write is then refused, and its last
version goes unnamed. The check should also count a manifest with a
`holder`, answering with the same 409.

Lands in infra once a Stargazer release carrying the holder is pinned.

Related: [[board]], [[relaunch-save-race]], [[notebook-sync]]
