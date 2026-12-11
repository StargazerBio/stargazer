---
title: aligner-helper
status: done
priority: normal
created: 2026-12-10
pr: 230
---
`bwa.py` and `bwa_mem2.py` were the same code with the binary swapped; one helper module now holds the index and align bodies, with the pipe's paths quoted and run under pipefail. Found by the 2026-12-10 audit (group S-2).

## Outcome

Merged as #230 (05aab0f): `src/stargazer/tasks/general/aligner.py` holds the shared index and align bodies behind `bwa_index`, `bwa_mem`, `bwa_mem2_index` and `bwa_mem2_mem`, with the pipe's paths quoted and run under pipefail. Verified by the unit tier (355 passed) and the tasks tier in the gatk image (10 passed, covering bwa, bwa-mem2, samtools and the two gatk tasks that consume an alignment). Left: none.

Related: [[board]]
