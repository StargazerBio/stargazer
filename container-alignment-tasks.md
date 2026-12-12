---
title: container-alignment-tasks
status: later
priority: normal
created: 2026-12-12
blocked_by:
  - container-tool-runner
---

The `general/` tasks (bwa, bwa-mem2, samtools) moved to `run_tool`.

## Images

The aligners pipe into `samtools view`, so their image needs both tools. Biocontainers publishes the pairs, named by a hash:

| Tools | Image | Versions, measured 2026-12-12 |
|---|---|---|
| bwa, samtools | `mulled-v2-fe8faa35dbf6dc65a0f7f5d4ea12e31a79f73e40:f45ad9036aa41bb10f875a330fa877d8869018a1-0` | bwa 0.7.19, samtools 1.22.1 |
| bwa-mem2, samtools | `mulled-v2-e5d375990341c5aef3c9aff74f96f66f65375ef6:8f3ad900103a4eb7fde71bb8b4841b1f18683f3f-0` | bwa-mem2 2.2.1, samtools 1.22.1 |
| samtools | `samtools:1.25--h9dcdb79_0` | 1.25 by its tag, the lock's version |

`gatk_env`'s lock has bwa 0.7.19, bwa-mem2 2.3 and samtools 1.25, so bwa-mem2 differs. **Decide first:** pin the header to 2.2.1 to match the image, or ask BioContainers for the newer pair. An index and the aligner reading it have to come from one version's format.

## Plan

- [ ] `aligner.py`, `index_reference`: the prefix is `Output(ref.path.name)`, and the outputs are that name with each extension
- [ ] `aligner.py`, `align_reads`: the pipe becomes a script, and the hand-written subprocess code goes:

```python
cmd = ["bash", "-o", "pipefail", "-c",
       'out=$1; shift; "$@" | samtools view -bS -o "$out" -', "align", Output(bam),
       binary, "mem", "-R", read_group, "-t", threads, ref, r1, *([r2] if r2 else [])]
```

  Measured 2026-12-12 in both images under docker: 16025 alignments from the TP53 pair, a read group with a space in it intact, and a missing reference exits 1

- [ ] `-t` follows the task's CPU request. It's fixed at 4 today, with no CPU requested
- [ ] `samtools_faidx`: `--fai-idx` to the output
- [ ] `extract_contigs`: contigs are checked in the wrapper, against the `.fai` alone
- [ ] `subset_reads`: its three steps in one script, so the intermediate BAMs never leave the pod. The wrapper's two checks stay: it reads the first bytes of R1 to refuse an empty result, and it needs R2's CID before it stores R1
- [ ] The unit test that holds image and lock versions equal covers these tools. A hashed tag doesn't say its versions, so record them beside it

## Verification

- The tasks tier for `tests/tasks/general`, unchanged and passing.
- On the tenant: both aligners on the TP53 reads, alignments matching `main`'s by `samtools view`.
- A read group with a space in it reaches the BAM's header intact.
- An aligner that fails partway fails the task, with its own stderr.

Related: [[board]], [[container-tasks]], [[container-tool-runner]], [[aligner-helper]], [[region-subset]], [[tool-help]]
