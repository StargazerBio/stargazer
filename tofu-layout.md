---
title: tofu-layout
status: review
priority: low
created: 2026-12-10
---
The `aws/` stack declared the account data source in `costs.tf` though every file uses it, and kept DSQL's spent `import` block. Infra PR StargazerBio/infra#93; plan shows no changes. Found by the 2026-12-10 audit (group I-7).

Related: [[board]]
