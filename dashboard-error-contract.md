---
title: dashboard-error-contract
status: review
priority: normal
created: 2026-12-10
---
The dashboard answered errors as both `{"error"}` and `{"detail"}`, so the launch page showed a bare "HTTP 403" to a non-owner; one error body, one `StatusError`, one not-found helper. Infra PR StargazerBio/infra#91. Found by the 2026-12-10 audit (group I-2).

Related: [[board]]
