---
title: dashboard-respects-holder
status: doing
priority: normal
created: 2026-12-03
---

Notebook pods now name themselves in the manifest as `holder` while they
have a notebook, and clear it in their final save ([[relaunch-save-race]]).
The dashboard's "a pod has it" check (`_notebook_running` in infra's
`app/workspace.py`) reads only the apps' desired state, so while a stopped
pod is still shutting down, a settings save, copy-over or Sync pull can
write the manifest. The pod's final write is then refused, and its last
version goes unnamed. The check should also count a manifest with a
`holder`, answering with the same 409.

Infra pins `stargazer-bio==2026.12.4`, which writes the holder.

## Plan

- [x] `app.notebook_volumes.Notebook` carries the manifest's `holder` (empty when absent) and the manifest's last-modified time.
- [x] `_notebook_running(subject, slug)` in `app/workspace.py` is true when an app is wanted up, as now, or when the manifest names a holder written less than 360 s ago. The pod waits out another pod's holder for 360 s (`SG_HOLDER_WAIT_SECONDS`) before taking over, which covers a pod's 300 s shutdown grace; past that the holder is a pod that died without letting go, and the dashboard ignores it as the next pod would. Every caller passes the user's subject; the 409s are unchanged.
- [x] Unit tests: a manifest with a fresh holder and no app gives the 409 on the settings save; a stale holder or none doesn't.
- [x] Rides along: the agent-panel mention in `app/per_notebook.py`'s comment (the panel is gone from the image, Stargazer PR 211).
- [ ] Verified on the tenant with a test dashboard: stop a notebook and save its settings while the pod is still shutting down (409), then again once it has let go (saved)

Related: [[board]], [[relaunch-save-race]], [[notebook-sync]]
