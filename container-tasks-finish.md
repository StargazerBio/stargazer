---
title: container-tasks-finish
status: later
priority: low
created: 2026-12-12
blocked_by:
  - container-germline-workflow
---

What's left once every command-line task runs its tool in a container.

## Plan

- [ ] **`gatk_env` on an image with only the SDK.** Its pods no longer run tools, so they can drop from `stargazer-gatk` (1052 MB compressed) to the SDK's own (282 MB measured for the released package on Flyte's base). The header in `tasks/gatk/env.py` stays: the tasks tier builds its image from it, and it's the list a notebook copies to run these tasks on this machine. Split the two in `images.py`
- [ ] **Anyone using `gatk_env` for a tool of their own breaks.** `docs/architecture/notebook.md` and the tasks tutorial tell authors to decorate with `@gatk_env.task`. Point them at `run_tool`, or at their notebook's own image, as `crop-gmm` does
- [ ] **Where the tool images come from.** Every node pulls them from quay.io, anonymously. Find out whether that's limited or has failed, and if it has, put an ECR pull-through cache in infra's `aws/`
- [ ] **Memory.** `gatk_env`'s 1Gi request was sized for tool pods on the devbox. Set it from what the wrappers use
- [ ] `docs/architecture/configuration.md` (Container Images), the `gatk` and `tool-help` wiki pages, and the `tasks-and-workflows` skill

## Verification

- The tasks tier and the devbox tier pass.
- A cold germline run on the tenant, with the time spent pulling images before and after.

Related: [[board]], [[container-tasks]], [[release-task-images]], [[run-modes]], [[flyte-images]], [[tool-help]]
