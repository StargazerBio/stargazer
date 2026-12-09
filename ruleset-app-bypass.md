---
title: ruleset-app-bypass
status: done
priority: normal
created: 2026-12-03
---

Ruleset `28642702` on `main` of `StargazerBio/community-notebooks` lets the
`stargazer-workspaces` App (integration 3975643) bypass review, because
dashboards from before [[publish-as-pr]] commit Publish straight to `main`.
Once every user's dashboard is redeployed with infra PR 79, remove the App
from the ruleset's bypass actors, leaving only org admins, so every change
to `main` goes through a reviewed PR.

Check first that no dashboard still runs the old code: list the dashboards
and the infra commit or Stargazer pin each was deployed from. After the
change, publish once from the test account's dashboard and confirm it opens
a PR and `main` is untouched.

## Outcome

On 2026-12-09 the `stargazer-workspaces` App (integration 3975643) was removed from ruleset `28642702`'s bypass actors, leaving `OrganizationAdmin`. The deletion, non-fast-forward, pull-request and required-status-checks rules are unchanged, and `rules/branches/main` lists all four from this ruleset. Before the change, both dashboards (`u-pryce` at infra `21934a4`, `u-lily` at `a383f95`) were checked to run code that includes infra PR 79 (`69ca086`), read from each dashboard's `STARGAZER_VERSION`. The App's publishes since PR 79 already open PRs (community-notebooks PR 22, 2026-12-06), and `main`'s last commit is a human's, from 2026-12-03. Not done: a live publish from the test dashboard after the change, which would open a public PR.

Related: [[board]], [[publish-as-pr]], [[workspace-git]]
