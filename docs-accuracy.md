---
title: docs-accuracy
status: done
priority: normal
created: 2026-12-10
pr: 229
---
Stale names in the code-reviewer agent (`_run`, `update()`), the blast-radius and architecture skills, AGENTS.md's structure list, and three docs. Found by the 2026-12-10 audit (group S-6).

## Outcome

Merged as #229 (b6d8d64): the code-reviewer agent, the blast-radius and architecture skills, AGENTS.md's structure list and three docs name what exists. Verified by checking every renamed identifier against `src/`, a clean `zensical build --clean` and wiki lint, and pre-commit. Left: a setup section for OpenCode in `docs/guides/notebook-agents.md`, which needs its sign-in steps verified in a pod.

Related: [[board]]
