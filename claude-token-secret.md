---
title: claude-token-secret
status: doing
priority: normal
created: 2026-11-29
---

A user's Claude Code sign-in is one long-lived token in a Union secret in their
project, put in every notebook pod's env, in place of the sign-in files the
proxy copies between the home directory and `users/<subject>/agents/` in S3.
Claude's sign-in file holds an OAuth token Claude refreshes and rewrites, so
any store for that file needs the same restore-and-save sync. `claude
setup-token` issues a token that doesn't change, which Claude Code reads from
`CLAUDE_CODE_OAUTH_TOKEN`, so nothing has to be copied anywhere.

## Measured on Union (u-pryce, 2026-11-29)

- A pod holding only its project's key (`UNION_API_KEY`, the project's
  `contributor` policy) can create and delete a secret, and it lands in the
  project's own scope (`project: u-pryce, domain: development`). A deleted
  secret's name can't be created again for a while ("already scheduled for
  deletion"), so a change updates it in place, as onboarding's
  `_update_secret` does.
- An app declaring a secret that doesn't exist never starts: Flyte's pod
  webhook rejects the pod ("none of the secret managers injected secret"). So
  a notebook declares the token only when the project has it.

## Plan

- [ ] Stargazer: delete the sign-in sync from the proxy (`AGENT_SIGN_INS`,
      `restore_sign_ins`, `save_sign_ins`, the seeding, its tests) and the
      launch script's restore step. `_agent_env` lets
      `CLAUDE_CODE_OAUTH_TOKEN` through. The image ships a `~/.claude.json`
      that marks Claude Code's first-run setup done, so the terminal doesn't
      walk through it in every pod. Docs: runtime doc's pod contract and
      behavior, the notebook agents guide (sign in with a token in the
      dashboard; OpenCode signs in per pod).
- [ ] Infra: a Claude Code token field in the dashboard's settings that creates
      or updates the secret `CLAUDE_CODE_OAUTH_TOKEN` in the owner's project
      with the dashboard's key; a notebook launch declares it as
      `CLAUDE_CODE_OAUTH_TOKEN` only when the project has it.
- [ ] Union, as the test account: a placeholder token saved in settings reaches
      a new notebook pod's terminal and agent env; a notebook launched with
      none starts. A real token's sign-in is the user's to paste.

OpenCode's sign-in stops persisting: it signs in per pod.

This changes `runtime/launch-notebook.sh`'s header, as
[[notebook-claude-sessions]] (PR 182) does, so whichever merges second rebases.

Related: [[board]], [[marimo-terminal]], [[notebook-claude-sessions]]
