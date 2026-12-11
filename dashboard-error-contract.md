---
title: dashboard-error-contract
status: done
priority: normal
created: 2026-12-10
pr: 91
---
The dashboard answered errors as both `{"error"}` and `{"detail"}`, so the launch page showed a bare "HTTP 403" to a non-owner; one error body, one `StatusError`, one not-found helper. Infra PR StargazerBio/infra#91. Found by the 2026-12-10 audit (group I-2).

## Outcome

Merged as infra#91 (fa2d4d3): the dashboard answers every error as `{"error": message}` through `StatusError`, `error()` and `register_error_handlers` in `app/errors.py`, and `explorer.js` reads only `.error`. Verified by new tests in `test_error_contract.py` that failed first (signed-out and non-owner requests answered `detail`), and the unit tier (557 passed). Left: none.

Related: [[board]]
