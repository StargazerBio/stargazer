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

The germline workflows on container tasks, one level deep: the workflow starts every tool's container itself, and no pod only waits for another.

Today it's workflow, `preprocess_sample`, tool. The waiting `preprocess_sample` parents are what hung big cohorts ([[bound-nested-fanout]]). Converted tasks run in their caller's pod ([[container-tool-runner]]), and `preprocess_sample` and `prepare_reference` can too, which leaves the workflow as the run's only parent. Then 9 of the 10 slots go to tools instead of 4, and no cohort size can hang it.

The cost is that one pod does the asset handling for every sample, above all reading each output back for its CID. At the 58 MiB/s measured, a 50 GB BAM is about 15 minutes of one CPU, and a sample has three BAMs. If that holds the run back at whole-genome size, keep one `preprocess_sample` action per sample, as today.

## Plan

- [ ] `preprocess_sample` and `prepare_reference` run in the caller's pod, like the tools. Both still run on their own from the MCP server
- [ ] The bound on samples goes, with its test, since no waiting parents are left. Keep a bound on how many outputs the workflow hashes at once, by its CPUs
- [ ] `prepare_reference` asks `ref.files()` which indexes exist. Today it downloads the reference and all its indexes to look
- [ ] Resources for the workflow pod, which now streams every output for its CID: measure a cohort at whole-genome size, and decide the per-sample level on it
- [ ] `docs/architecture/workflows.md` and `docs/guides/writing-a-workflow.md`: which tasks run in their caller's pod, and what still needs a bound
- [ ] Community notebooks: `crop-gmm` calls these tasks from its own. Run it against the branch, and count its slots

## Verification

- `tests/devbox/test_germline.py`, unchanged and passing.
- On the tenant, the three TP53 samples end in a cohort VCF whose records match `main`'s.
- The run's actions are the workflow and one container per tool call, nothing else.
- 25 small samples finish.
- Wall time and cost of that run against `main`'s, recorded here.
- The same workflow **On this machine** in a hosted notebook.

Related: [[board]], [[container-tasks]], [[bound-nested-fanout]], [[germline-notebook]], [[flyte-concurrency]], [[flyte-task-environments]]
