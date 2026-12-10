---
title: devbox-dashboard-test
status: review
priority: high
created: 2026-12-10
---
Infra's `served_dashboard` fixture didn't stub `App.get`, so `test_devbox_dashboard` called the real control plane and failed whenever a local devbox was running. Move the stub into the shared fixture. Infra PR StargazerBio/infra#90. Found by the 2026-12-10 audit (group I-1).

Related: [[board]]
