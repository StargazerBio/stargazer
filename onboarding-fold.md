---
title: onboarding-fold
status: done
priority: normal
created: 2026-12-10
pr: 92
---
`onboard`, `_upgrade_project` and `resume` repeated one sequence (and `resume` skipped the key); deploy settings read outside `app/config.py` let `upgrade` redeploy login before failing on a missing issuer. Infra PR StargazerBio/infra#92. Found by the 2026-12-10 audit (group I-4).

## Outcome

Merged as infra#92 (9ea4d0a): `onboard` and `resume` end in one `_upgrade_project` sequence, so `resume` restores a lost project key, and the deploy settings live in `app/config.py` so `upgrade` refuses a missing issuer before any deploy. Verified by two new tests that failed first, 58 passing costs, onboard and user-role tests, and clean ruff; the unit tier's one failure is the devbox test fixed by infra#90. Left: `costs/workflow.py` still reads its two settings itself, since it runs from its own image and wasn't verified on the tenant.

Related: [[board]]
