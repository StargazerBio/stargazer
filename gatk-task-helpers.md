---
title: gatk-task-helpers
status: review
priority: normal
created: 2026-12-10
pr: 231
---
The GATK tasks stored their index eight times two ways, repeated one GVCF check, wrapped `run()` args in `str()`, and phrased missing-input errors without naming the producing task; one helpers module and consistent errors. Found by the 2026-12-10 audit (group S-3).

Related: [[board]]
