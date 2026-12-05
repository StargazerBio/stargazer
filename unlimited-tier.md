---
title: unlimited-tier
status: done
priority: high
created: 2026-12-03
pr: 83
---

Every user is held to the free tier's limits ([[project-limits]]): their
project's queue caps runs, actions and the CPU, memory and GPUs running
tasks request, and their dashboard refuses notebook launches past the same
CPU, memory and GPU totals. Some users need more: on 2026-12-03 crop-gmm's
4 GiB notebook pod was OOM-killed, mid-session, on an r7i.2xlarge with
~60 GiB free, and it can't be sized past 4 CPU / 16 GiB under the limits.

A user can be put on an unlimited tier instead. `u-pryce` is the first.

## Plan

In infra, on `feat/unlimited-tier`:

- [x] **The tier is a project label**, `stargazer-tier=unlimited`; no label
      is the free tier. Onboarding keeps it.
- [x] **`stargazer-users set-tier --email … --tier unlimited|free`** labels
      the user's project, then applies the tier as `upgrade` does for one
      user: their runs' queue and their dashboard.
- [x] **Unlimited runs**: the project's runs aren't held to the free tier's
      run and action counts or resource totals.
- [x] **Unlimited notebooks**: the user's dashboard doesn't hold their open
      notebooks to the free tier's totals.
- [x] `onboard`, `upgrade` (one user or all) and `resume` apply each
      user's own tier, so a redeploy never puts an unlimited user back on
      the free tier.
- [x] Docs: `docs/architecture/app.md` (Onboarding, the notebook budget) and
      `AGENTS.md`'s onboarding section.
- [x] Applied to `u-pryce` from `main` once merged, then crop-gmm's
      `main_env` raised to fill an r7i.2xlarge (7 CPU / 56Gi) in the
      workspace copy.

## Verification recipe

After `./stargazer-users set-tier --email pryce@stargazer.bio --tier unlimited` from infra's `main`: `Project.get("u-pryce")` carries `stargazer-tier=unlimited`; `Settings.get_settings_for_edit(project="u-pryce", domain="development").local_overrides()` has no `run.default_queue` or `task_resource.default_accelerator`, and its other overrides are intact; the dashboard's app env has `STARGAZER_TIER=unlimited` and no `STARGAZER_LIMIT_*`; crop-gmm at 7 CPU / 56Gi launches from the dashboard and a run submitted from it starts on the `default` queue. Infra PR 83 is the infra half.

## Outcome

Shipped in infra PR 83 (merge `043346b0`): the `stargazer-tier=unlimited` project label, `stargazer-users set-tier`, uncapped runs (no project queue override) and an unbudgeted dashboard for unlimited users. Verified by unit tests and tenant reads (the org `default` queue is uncapped, no `task_resource` max anywhere). Applied: `u-pryce` carries `stargazer-tier=unlimited` and its settings have no `run.default_queue` or `task_resource.default_accelerator`, other overrides intact (read 2026-12-05), and crop-gmm launched at 2 CPU / 16 GiB, past the old budget. Left: [[infra-teardown-test]].

Related: [[board]], [[project-limits]], [[free-tier-4cpu-16gi]], [[agent-heavy-work]]
