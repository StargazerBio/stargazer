---
title: onboarding-fold
status: review
priority: normal
created: 2026-12-10
---
`onboard`, `_upgrade_project` and `resume` repeated one sequence (and `resume` skipped the key); deploy settings read outside `app/config.py` let `upgrade` redeploy login before failing on a missing issuer. Infra PR StargazerBio/infra#92. Found by the 2026-12-10 audit (group I-4).

Related: [[board]]
