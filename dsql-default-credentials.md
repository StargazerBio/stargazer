---
title: Sign in to the asset index with the pod's own role
status: backlog
priority: low
created: 2026-12-22
---

`DsqlIndex` (`src/stargazer/utils/index.py`) assumes the user's IAM role itself, tracks when those credentials expire, caches a token and guards it all with a lock. Each pod is now meant to run as that same role already (infra's `role_env` and `stargazer_users/user_role.py`), so boto3's default session would sign in and refresh by itself. Build the `dsql` client from it on first use, sign a token per connection, and drop `role_arn` from the index URL in both repos. A trial removed 41 lines from the SDK.

Measured locally: with the two role variables set, boto3's default session picks up the role with credentials that refresh themselves, and signing takes 0.08 ms. That the two roles are the same is inferred from the code.

- [ ] Before merging: one index read from a task pod and one from a notebook pod.
- [ ] Release order: the SDK has to accept the old URL, or both repos ship together.

Related: [[board]]
