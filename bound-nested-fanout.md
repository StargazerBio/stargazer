---
title: bound-nested-fanout
status: backlog
priority: high
created: 2026-12-12
---

`germline_short_variant_discovery` should hang on the tenant with 9 or more samples. It starts one `preprocess_sample` per sample at once, and each of those waits on tasks of its own. A run may have 10 actions going at a time (`run.max_action_concurrency`, set for the org), and a waiting parent counts. With 9 samples, the workflow and 9 parents take all 10 slots, so no child ever starts. Nothing fails or times out: the pods idle until somebody aborts the run.

Measured 2026-12-12 in `u-pryce` with a stand-in: a task that starts 10 others, each awaiting one child. Over two minutes in, the top task and 9 parents were running, and 9 children and the tenth parent were queued. It was aborted. The germline workflow itself wasn't run that way, so its case is inferred from having the same shape.

## Plan

- [ ] Bound the samples in preprocessing with an `asyncio.Semaphore` around the `preprocess_sample` calls. 4 at a time uses 9 slots (the workflow, 4 parents, 4 children), and leaves one for a notebook's own parent workflow
- [ ] The `haplotype_caller` calls have no children, so they can't deadlock and need no bound
- [ ] `docs/guides/writing-a-workflow.md`: a parent holds a slot while it waits, so bound any fan-out of tasks that call tasks
- [ ] Check the community notebooks' workflows for the same shape

## Verification

Run the workflow on the tenant with 10 samples, the TP53 reads stored under 10 sample IDs. On `main` it hangs with every child queued (abort it). On the branch it ends in a cohort VCF with 10 samples.

Related: [[board]], [[container-tasks]], [[germline-notebook]], [[project-limits]], [[flyte-concurrency]]
