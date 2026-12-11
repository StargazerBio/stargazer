---
title: docs-dedupe
status: done
priority: normal
created: 2026-12-10
pr: 234
---
The MCP surface, the notebook-image rule and the issue-report protocol were explained in several docs, and three wiki pages restated code; each now has one home. Still to do after #233 and #231 merge: runtime.md vs proxy.py, the release process in three docs, the tasks-and-workflows skill vs the authoring guides. Found by the 2026-12-10 audit (group S-7).

## Outcome

Merged as #234 (dd8b8e7): the MCP surface, the notebook-image rule and the issue-report protocol each have one home, and three wiki pages point at code instead of restating it. Verified by `zensical build --clean`, wiki lint, every doc still in the nav, every MCP tool still documented, and pre-commit. Left: `runtime.md` against `proxy.py`, the release process told in three docs, and the `tasks-and-workflows` skill against the authoring guides.

Related: [[board]]
