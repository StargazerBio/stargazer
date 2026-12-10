---
title: aligner-helper
status: review
priority: normal
created: 2026-12-10
pr: 230
---
`bwa.py` and `bwa_mem2.py` were the same code with the binary swapped; one helper module now holds the index and align bodies, with the pipe's paths quoted and run under pipefail. Found by the 2026-12-10 audit (group S-2).

Related: [[board]]
