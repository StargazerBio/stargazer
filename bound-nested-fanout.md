---
title: bound-nested-fanout
status: done
priority: high
created: 2026-12-12
pr: 238
---

`germline_short_variant_discovery` hangs on the tenant with 9 or more samples. It starts one `preprocess_sample` per sample at once, and each of those waits on tasks of its own. A run may have 10 actions going at a time (`run.max_action_concurrency`, set for the org), and a waiting parent counts. With 9 samples, the workflow and 9 parents take all 10 slots, so no child ever starts. Nothing fails or times out: the pods idle until somebody aborts the run.

Measured 2026-12-12 in `u-pryce` with a stand-in: a task that starts 10 others, each awaiting one child. Over two minutes in, the top task and 9 parents were running, and 9 children and the tenth parent were queued. It was aborted. The germline workflow itself then hung the same way with 10 samples (run `ufxf55hxscz9kl9hn277`): 9 parents running, 9 `bwa_mem2_mem` queued, unchanged for over 6 minutes.

## Plan

- [x] Bound the samples in preprocessing with an `asyncio.Semaphore` around the `preprocess_sample` calls. 4 at a time uses 9 slots (the workflow, 4 parents, 4 children), and leaves one for a notebook's own parent workflow
- [x] The `haplotype_caller` calls have no children, so they can't deadlock and need no bound
- [x] `docs/guides/writing-a-workflow.md`: a parent holds a slot while it waits, so bound any fan-out of tasks that call tasks
- [x] Check the community notebooks' workflows for the same shape: `crop_variant_discovery` in `variant-recalibration/crop-gmm.py` has it, for `preprocess_crop_sample`, and a fix is in progress on that repo's `crop-gmm-flatten` branch (its PR 26), not pushed yet. `tepary-bean-resequencing.py` already runs 2 samples at a time, and `clustering-pipeline.py` submits each sample as its own run

## Verification recipe: germline fan-out

A cohort bigger than a run's action slots finishes.

### Sub-features

- FANOUT-1: 10 samples reach a cohort VCF that holds all 10.
- FANOUT-2: at most 4 `preprocess_sample` and 9 actions at once during preprocessing.

### How to get to it (user POV)

Run `germline_short_variant_discovery` on the tenant with 9 or more sample IDs.

### Driving it

1. From the branch's worktree, with `STARGAZER_API_KEY_SECRET=UNION_API_KEY` exported, seed one reference and 10 R1/R2 pairs from a pod, under a build and sample IDs nothing else uses (`seed` in `tests/devbox/pod_tasks.py` is the model).
2. Submit the workflow with the 10 IDs and list its actions every 20 s. Passes when no poll shows over 4 `preprocess_sample` going, and the run succeeds.
3. Fetch the cohort's VCF in another pod (`check` in the same file). Passes when its header lists all 10 samples.
4. Delete every asset with that build or those sample IDs.

### Gotchas

- The index holds one row per CID, so storing a fixture as it is would take over a row the project already has. Append bases to the reference and rename each sample's reads.
- `flyte.init_from_config` needs the worktree root as `root_dir`; any other fails with "not relative to source directory".

### Evidence

2026-12-12, run `uqh6xth6972fq4r9m8jp`: succeeded in 3 min 43 s, at most 4 parents and 9 actions at once, 48 records, all 10 samples.

## Outcome

Shipped in #238 (merge `8442a2a`): the germline workflow preprocesses 4 samples at a time, and the guide, spec, wiki and skill say when a fan-out needs a bound. Verified on the tenant with 10 samples, which hung on the old code and finished on the new, and by a unit test that deadlocks without the bound. No comments on the PR.

Left: the crop notebook's fix, on its own repo's `crop-gmm-flatten` branch.

Related: [[board]], [[container-tasks]], [[germline-notebook]], [[project-limits]], [[flyte-concurrency]]
