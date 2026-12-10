---
title: dashboard-respects-holder
status: done
priority: normal
created: 2026-12-03
pr: 88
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
- [x] `_notebook_running(subject, slug)` in `app/workspace.py` is true when an app is wanted up, as now, or when the manifest names a holder and less than 360 s have passed since the later of the manifest's last write and the app's last condition `last_transition_time` (its stop). A pod writes the manifest only when a file changed, so a pod idle past 360 s and then stopped is timed from its stop. The pod waits out another pod's holder for 360 s (`SG_HOLDER_WAIT_SECONDS`) before taking over, which covers a pod's 300 s shutdown grace; past that the holder is a pod that died without letting go, and the dashboard ignores it as the next pod would. Every caller passes the user's subject; the 409s are unchanged.
- [x] Unit tests: a manifest with a fresh holder and no app gives the 409 on the settings save; a stale holder or none doesn't.
- [x] Rides along: the agent-panel mention in `app/per_notebook.py`'s comment (the panel is gone from the image, Stargazer PR 211).
- [x] Verified on the tenant with a test dashboard: stop a notebook and save its settings while the pod is still shutting down (409), then again once it has let go (saved)

## Verification recipe

Deploy the test dashboard from the branch (infra `verify-dashboard`, `union_dashboard.py deploy`). Create a notebook for the check and launch it in edit mode; read its manifest (`holder` is the pod). Leave it untouched until the manifest is over 6.5 minutes old, then Stop it from the dashboard and at once `POST /workspace/setup` with a changed setup: expect 409 "Stop the notebook before changing its settings here." and the manifest's ETag unchanged, holder still there. Fetch the edit app: its last condition's `last_transition_time` is the stop. Poll the manifest until the holder is gone, save again: 200 and the manifest moves to a new locator. Delete the notebook.

Evidence (2026-12-09 UTC, `u-pryce`, infra `21934a4`, Stargazer `a14f5fc7`), notebook `holder-check-4bf8`: manifest last written 03:23:33 with the holder; stopped 03:30:11; save at 03:30:14 answered 409, ETag `8de0e1c5…` unchanged (manifest 6m41s old, app already stopped and inactive, so the holder timed from the stop answered); condition `last_transition_time` 03:30:11; the pod let go at 03:30:42 (31 s after the stop); save at 03:30:46 answered 200, locator moved, `cpu=3` in the source. The old pod's log wasn't read (no cluster access from the `claude` profile); the manifest sequence shows its release write went through.

## Outcome

Shipped in infra PR #88: the dashboard treats a notebook as running while its manifest names a holder written or stopped less than 360 s ago, so a settings save, copy-over or Sync pull right after Stop gets the 409 instead of moving the manifest under the pod's last save. Verified on the tenant as the test account: a settings save 3 s after Stop answered 409 with the manifest untouched, and 4 s after the pod let go it answered 200. Unit tests cover a fresh, a stop-timed and a stale holder. Nothing left.

Related: [[board]], [[relaunch-save-race]], [[notebook-sync]]
