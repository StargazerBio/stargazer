---
title: ruleset-app-bypass
status: backlog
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

Related: [[board]], [[publish-as-pr]], [[workspace-git]]
