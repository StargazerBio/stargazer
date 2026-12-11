---
title: tofu-layout
status: done
priority: low
created: 2026-12-10
pr: 93
---
The `aws/` stack declared the account data source in `costs.tf` though every file uses it, and kept DSQL's spent `import` block. Infra PR StargazerBio/infra#93; plan shows no changes. Found by the 2026-12-10 audit (group I-7).

## Outcome

Merged as infra#93 (d70dab9): the `aws_caller_identity` data source moves to `versions.tf`, and `dsql.tf`'s spent `import` block is gone. Verified by `tofu plan` reporting no changes and `tofu fmt -check` clean. Left: none.

Related: [[board]]
