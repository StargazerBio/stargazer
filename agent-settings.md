---
title: Keep Claude first class and Pi configuration per notebook
status: done
priority: normal
created: 2026-11-30
pr: 188
---

Remove OpenAI provider configuration from dashboard settings and automatic
notebook injection. Preserve Claude Code's shared dashboard token, manual
notebook provider secrets, and the existing whole-directory agent links.
Document that Pi configuration and saved login persist only within one notebook.

PRs: https://github.com/StargazerBio/stargazer/pull/188 and
https://github.com/StargazerBio/infra/pull/70.

## Verification recipe

- Run infra's unit suite. Check that settings retain Claude's token field,
  omit Pi's key field and automatic launch option, and still preserve manually
  declared OpenAI and Anthropic secrets.
- Deploy the dashboard on the devbox and open Settings in the browser. Confirm
  Claude Code remains and the OpenAI/Pi section is absent.
- Compile Stargazer docs and confirm runtime files are unchanged.

## Evidence

Infra: 479 tests passed. The deployed devbox dashboard's Settings modal showed
notebook controls, Claude Code's token field, and asset explorer settings, with
no Pi/OpenAI section. The verification tab was closed. No notebook was launched.
Independent review found no actionable defects. Union browser verification is
not exercised: the test account's GitHub sign-in is unavailable in this browser.
Stargazer's docs compilation, wiki lint and formatting checks passed. Runtime
files have no diff.

## Outcome

Merged in Stargazer PR 188 and infra PR 70 with no review follow-ups. Dashboard
provider configuration is Claude-only; manual notebook secrets remain supported.
The guide documents Pi's notebook-local configuration and login. Both merged
worktrees and local branches were removed and the main checkouts updated.

Related: [[board]], [[pi-notebooks]], [[pi-auth-volume]], [[claude-token-secret]]
