---
title: attribution-cell
status: done
priority: low
created: 2026-12-09
pr: 223
---

The notebook agent's instructions (`runtime/notebook_agent.md`) ask for a full `## Attribution` cell as the last cell of any notebook that reproduces or reanalyses published work: the paper, the authors' code at a pinned commit, the datasets' accessions, the reference and its release, the main tools with versions, and the notebook's own license. The community reproductions already follow it; the rule makes the pod's agent write it by default.

## Outcome

Merged as #223 (f10f2e2): `runtime/notebook_agent.md` asks for a `## Attribution` cell as the last cell of any notebook that reproduces or reanalyses published work. Verified by the three merged community reproductions each carrying an `## Attribution` cell, and by `runtime/Dockerfile` copying the file to `/workspace/AGENTS.md`; no image build. Left: none.

Related: [[board]]
