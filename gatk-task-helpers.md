---
title: gatk-task-helpers
status: done
priority: normal
created: 2026-12-10
pr: 231
---
The GATK tasks stored their index eight times two ways, repeated one GVCF check, wrapped `run()` args in `str()`, and phrased missing-input errors without naming the producing task; one helpers module and consistent errors. Found by the 2026-12-10 audit (group S-3).

## Outcome

Merged as #231 (8400433): the work changed course from the ticket, and no helpers module was added; `Asset.store(path, companions={IndexType: index_path}, **fields)` stores a parent and its index in one call, and the eight GATK call sites use it. Verified by two new storage tests that failed first, the unit tier, and the gatk tasks tier (15 passed in the rebuilt image with real GATK tools). Left: none.

Related: [[board]]
