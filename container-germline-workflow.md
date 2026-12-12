---
title: container-germline-workflow
status: later
priority: normal
created: 2026-12-12
blocked_by:
  - container-single-command-tasks
  - container-multi-input-tasks
  - container-alignment-tasks
  - bound-nested-fanout
---

The germline workflows on container tasks, with no pod that only waits for another.

Called as a task, a converted task is two actions: the wrapper, waiting, and its container. A run has 10 action slots, and a waiting parent holds one ([[bound-nested-fanout]]). Counting the workflow, a sample in preprocessing would then take three slots instead of two.

A workflow can run the wrapper in its own pod with `.forward()`, which calls the task's function directly (measured: it ran in the caller's action). Only the container is then a new action, so the slots are what they are today, and the workflow does the asset handling.

## Plan

- [ ] `preprocess_sample`, `prepare_reference` and `germline_short_variant_discovery` call the command-line tasks as `await sort_sam.forward(...)`. The workflows in between stay tasks: one per sample, for its own pod and its own retry
- [ ] `prepare_reference` asks `ref.files()` which indexes exist. Today it downloads the reference and all its indexes to look
- [ ] Resources for the workflow pods, which now stream every output for its CID. With `haplotype_caller` run in the parent, N GVCFs are hashed in one pod: measure with the bound [[bound-nested-fanout]] sets
- [ ] `docs/architecture/workflows.md` and `docs/guides/writing-a-workflow.md`: when to use `.forward()` and when to call the task
- [ ] Community notebooks: `crop-gmm` calls these tasks from its own. Run it against the branch, and count its slots

## Verification

- `tests/devbox/test_germline.py`, unchanged and passing.
- On the tenant, the three TP53 samples end in a cohort VCF whose records match `main`'s.
- The run's actions are the workflow, `prepare_reference`, one `preprocess_sample` per sample, and one container per tool. No wrapper is an action.
- Wall time and cost of that run against `main`'s, recorded here.
- The same workflow **On this machine** in a hosted notebook.

Related: [[board]], [[container-tasks]], [[bound-nested-fanout]], [[germline-notebook]], [[flyte-concurrency]], [[flyte-task-environments]]
