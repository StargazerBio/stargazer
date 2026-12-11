---
title: scrna-step-helper
status: done
priority: normal
created: 2026-12-10
pr: 235
---
The six scRNA tasks repeated their write-and-store tail and the scanpy core setting; one `steps.py` holds both, and the task docstrings gain scanpy references. Found by the 2026-12-10 audit (group S-4).

## Outcome

Closed without merging: PR #235 (moving the six scRNA tasks' store step into `AnnData.store`) was dropped, and its branch is deleted. Nothing shipped. Left: none.

Related: [[board]]
