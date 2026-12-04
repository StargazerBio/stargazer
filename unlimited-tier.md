---
title: unlimited-tier
status: doing
priority: high
created: 2026-12-03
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

- [ ] **The tier is a project label**, `stargazer-tier=unlimited`; no label
      is the free tier. Onboarding keeps it.
- [ ] **`stargazer-users set-tier --email … --tier unlimited|free`** labels
      the user's project, then applies the tier as `upgrade` does for one
      user: their runs' queue and their dashboard.
- [ ] **Unlimited runs**: the project's runs aren't held to the free tier's
      run and action counts or resource totals.
- [ ] **Unlimited notebooks**: the user's dashboard doesn't hold their open
      notebooks to the free tier's totals.
- [ ] `onboard`, `upgrade` (one user or all) and `resume` apply each
      user's own tier, so a redeploy never puts an unlimited user back on
      the free tier.
- [ ] Docs: `docs/architecture/app.md` (Onboarding, the notebook budget) and
      `AGENTS.md`'s onboarding section.
- [ ] Applied to `u-pryce` from `main` once merged, then crop-gmm's
      `main_env` raised to fill an r7i.2xlarge (7 CPU / 56Gi) in the
      workspace copy.

Related: [[board]], [[project-limits]], [[free-tier-4cpu-16gi]], [[agent-heavy-work]]
