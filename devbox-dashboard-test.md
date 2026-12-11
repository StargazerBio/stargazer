---
title: devbox-dashboard-test
status: done
priority: high
created: 2026-12-10
pr: 90
---
Infra's `served_dashboard` fixture didn't stub `App.get`, so `test_devbox_dashboard` called the real control plane and failed whenever a local devbox was running. Move the stub into the shared fixture. Infra PR StargazerBio/infra#90. Found by the 2026-12-10 audit (group I-1).

## Outcome

Merged as infra#90 (ab67290): the shared `served_dashboard` fixture stubs `App.get` through new `no_existing_dashboard` and `pinned_image` fixtures. Verified with a devbox running: `test_devbox_dashboard.py` failed on `main` and passes on the branch, and the whole unit tier gave 554 passed. Left: none.

Related: [[board]]
