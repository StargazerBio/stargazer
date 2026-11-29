---
title: claude-token-secret
status: done
priority: normal
created: 2026-11-29
pr: 183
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

- [x] Stargazer: delete the sign-in sync from the proxy (`AGENT_SIGN_INS`,
      `restore_sign_ins`, `save_sign_ins`, the seeding, its tests) and the
      launch script's restore step. `_agent_env` lets
      `CLAUDE_CODE_OAUTH_TOKEN` through. The image ships a `~/.claude.json`
      that marks Claude Code's first-run setup done, so the terminal doesn't
      walk through it in every pod. Docs: runtime doc's pod contract and
      behavior, the notebook agents guide (sign in with a token in the
      dashboard; OpenCode signs in per pod).
- [x] Infra: a Claude Code token field in the dashboard's settings that creates
      or updates the secret `CLAUDE_CODE_OAUTH_TOKEN` in the owner's project
      with the dashboard's key; a notebook launch declares it as
      `CLAUDE_CODE_OAUTH_TOKEN` only when the project has it.
- [x] Union, as the test account: a placeholder token saved in settings reaches
      a new notebook pod's terminal and agent env; a notebook launched with
      none starts. A real token's sign-in is the user's to paste.

OpenCode's sign-in stops persisting: it signs in per pod.

PRs: stargazer 183, infra 62.

## Verification

Union, `u-pryce`, image `ghcr.io/stargazerbio/debug:claude-token-secret`, the
infra branch's dashboard: with no token a notebook started, its env had no
`CLAUDE_CODE_OAUTH_TOKEN` and `~/.claude.json` was the shipped one. Two
placeholder saves from settings created and then updated the project secret
(the modal went from "Not set" to "Set"); a notebook launched after had the
second value in its terminal (`claude -p` sent it: `401 Invalid bearer token`)
and in both `claude-agent-acp` processes, which still lacked `PINATA_JWT` and
`_UNION_EAGER_API_KEY`. The project's secret now holds a placeholder until the
owner pastes a real token. Torn down.

## Verification recipe: claude-token-secret

Claude Code in a notebook is signed in from the token the owner saved in the
dashboard's settings.

### Sub-features

- T1: a notebook launched with no token saved starts.
- T2: saving a token creates the project secret, and saving again updates it.
- T3: a notebook launched afterwards has the token in its terminal and agent env.

### Driving it

1. Push the branch's image to `ghcr.io/stargazerbio/debug:<slug>`; from the
   infra branch's worktree, deploy the test account's dashboard with
   `STARGAZER_NOTEBOOK_IMAGE` set to it (infra's `verify-dashboard`).
2. Launch a workspace notebook in edit mode; in its terminal (or a page
   websocket to `/terminal/ws`), `echo ${CLAUDE_CODE_OAUTH_TOKEN:-unset}` (T1).
   Stop it with `update app --deactivate`.
3. Settings: paste a placeholder, Save ("Set"); paste another, Save (T2). As
   admin, `Secret.get("CLAUDE_CODE_OAUTH_TOKEN")` in `u-pryce` finds it.
4. Launch the notebook again: the terminal echoes the second placeholder, and
   each `claude-agent-acp` process's `/proc/<pid>/environ` has it (T3).
5. `union_dashboard.py teardown`.

### Gotchas

- The pod has no `pgrep`; scan `/proc/*/cmdline`.
- Never type a real token; the owner pastes theirs.

## Outcome

Shipped in stargazer PR 183 and infra PR 62 (the settings panel's redesign,
infra PR 63, carries the field). Pods no longer sync sign-in files; Claude Code
signs in from `CLAUDE_CODE_OAUTH_TOKEN`, which a notebook gets from the
owner's project secret, saved once from the dashboard's settings. Verified on
Union with placeholder values (above). The first real use failed with a 401:
the sign-in page's one-time code had been saved as the token, so a format
check follows in ticket `claude-token-format`. No review comments. Left: the
folder trust prompt shows once per pod in the terminal; OpenCode signs in per
pod.

Related: [[board]], [[marimo-terminal]], [[notebook-claude-sessions]], [[claude-token-format]]
