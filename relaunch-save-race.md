---
title: relaunch-save-race
status: doing
priority: high
created: 2026-12-03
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

- [ ] `runtime/proxy.py` and `tests/unit/test_proxy.py`.
- [ ] `docs/architecture/runtime.md`.
- [ ] Verified on the tenant with a debug image as the test account, on a
      notebook made for the check: edit, stop, reactivate at once; the new
      pod waits, then mounts the old pod's last version, and its own saves
      are named.
- [ ] Follow-up in infra: the dashboard's "a pod has it" check also counts
      a set `holder`, so a settings save can't land during a drain.

Related: [[board]], [[union-volumes]], [[workspace-state-object-storage]]
