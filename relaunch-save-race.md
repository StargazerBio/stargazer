---
title: relaunch-save-race
status: done
priority: high
created: 2026-12-03
pr: 203
---

A notebook relaunched while its previous edit pod is still shutting down
loses its manifest. The new pod reads the manifest and mounts that version
while the old pod is still doing its final save. When the old pod then
writes the manifest, every write the new pod makes is refused, so a whole
session's versions go unnamed. On 2026-12-03 `nb-crop-gmm-edit` was
stopped at 21:10:01 and reactivated at 21:10:08. The new pod read the
manifest at 21:10:15, the old pod wrote it at 21:10:34, and the new pod's
eleven versions from 21:16 to 21:27 were refused. Stopping and relaunching
from the dashboard can hit it the same way, since a pod gets up to 300 s to
shut down.

## Plan

The manifest says which edit pod holds the notebook, and a new edit pod
waits for the old one to let go.

- **`holder`.** An edit pod writes its pod name (`HOSTNAME`) into the
  manifest as `holder` when it opens the notebook, conditional on the
  ETag it read, and keeps it in every manifest write while it runs. Its
  final pass always writes the manifest without `holder`, also when nothing
  changed and the volume is abandoned, so a stopped pod always lets go.
- **Waiting.** An edit pod that opens a manifest held by another pod polls
  it until `holder` is gone, then mounts the version the manifest names at
  that point. After `SG_HOLDER_WAIT_SECONDS` (360 by default, longer than
  the 300 s grace and drain) it takes over anyway and logs that it did. That
  covers a pod that died without a final pass. A holder with its own pod
  name is a container of this pod that crashed, such as an OOM kill, so it
  takes over at once.
- **Run mode** is unchanged: it never writes the manifest.
- **Docs.** `docs/architecture/runtime.md`: the manifest's `holder`, the
  wait, and who writes when.

Pieces:

- [x] `runtime/proxy.py` and `tests/unit/test_proxy.py`.
- [x] `docs/architecture/runtime.md`.
- [x] Verified on the tenant with a debug image as the test account, on a
      notebook made for the check: edit, stop, reactivate at once; the new
      pod waits, then mounts the old pod's last version, and its own saves
      are named.
- Follow-up in infra: ticket [[dashboard-respects-holder]].

## Verification recipe

With a debug image from the branch (`ghcr.io/stargazerbio/debug:<slug>`)
on the test dashboard (infra `verify-dashboard`, `STARGAZER_NOTEBOOK_IMAGE`),
create a notebook for the check and launch it in edit mode. Read its
manifest (`holder` is the pod). Write a marker file from its terminal, then
a second marker file, and within seconds deactivate and reactivate its app
with the Flyte CLI. In the new pod's log, expect `waiting for <old pod>`,
then `the previous pod let go`, then `mounted`. Both markers should be in
its folder, and a further edit should save with no refusal. Deactivate:
the manifest has no `holder`. Delete the notebook, and stop only its app.

Ran 2026-12-03 on `race-check-123a`: all passed (stargazer PR 203).

## Outcome

Shipped in stargazer PR 203 (merge `e4c3b885`): an edit pod names itself in the manifest as `holder` and a new edit pod waits for it to let go, up to `SG_HOLDER_WAIT_SECONDS`. Verified on the tenant with a debug image on `race-check-123a` per the recipe above, plus the proxy unit tests. Left: the dashboard's own check, [[dashboard-respects-holder]].

Related: [[board]], [[dashboard-respects-holder]], [[agent-heavy-work]], [[union-volumes]], [[workspace-state-object-storage]]
