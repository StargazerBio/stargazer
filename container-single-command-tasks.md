---
title: container-single-command-tasks
status: later
priority: normal
created: 2026-12-12
blocked_by:
  - container-tool-runner
---

The GATK tasks that run one command on single inputs, moved to `run_tool`. Each swaps `fetch`, `temp_dir` and `run` for one call, and passes the returned files to `store`. Signatures, keyvalues and tests don't change.

## Plan

- [ ] `create_sequence_dictionary`: output `<ref stem>.dict`. The reference's own `.dict`, if it has one, is staged in the input directory, so it can't clash
- [ ] `index_feature_file`: pass `-O <name>.idx`. Today it writes beside its input, and skips the run when an index is already there. Keep the skip, asking `files()` instead of the disk
- [ ] `sort_sam`: the `.bai` is an output only when `sort_order` is `coordinate`
- [ ] `mark_duplicates`: three outputs, the BAM, its `.bai` and the metrics. The `if metrics_file.exists()` goes, since a declared output that's missing is an error
- [ ] `merge_bam_alignment`: the aligned and unmapped BAMs can share a filename, which `run_tool` refuses. Check that the names our own tasks give don't
- [ ] `apply_bqsr`: three inputs, the BAM, the reference and the report
- [ ] Resources per task, from what each uses on the tenant, in place of `gatk_env`'s one setting. SortSam and MarkDuplicates also need a `disk` request: inputs and outputs are on the node's disk together
- [ ] The catalog and `docs/guides/` where they name an image

## Verification

- The tasks tier for `tests/tasks/gatk`, unchanged and passing.
- On the tenant, each task once on the TP53 fixtures: the output's records match the same call on `main`. Compare BAMs with `samtools view`, since headers carry the command line.

Related: [[board]], [[container-tasks]], [[container-tool-runner]], [[gatk]]
