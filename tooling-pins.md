---
title: tooling-pins
status: done
priority: normal
created: 2026-12-10
pr: 232
---
Redundant `mcp-server-import` hook, unpinned docs CI and a `master` trigger, stale ruff-ignore reasons, a `sys.path` hack. Version bounds split into `dependency-bounds-relock`. Found by the 2026-12-10 audit (group S-8).

## Outcome

Merged as #232 (56aec3f): the redundant `mcp-server-import` hook, the `master` trigger and the `sys.path` insert are gone, the docs CI pins `zensical` and `mkdocstrings` to the ranges `pixi.lock` resolves, and the ruff-ignore reasons name their real sites. Verified by `cli/lock_envs.py --check` with no lock in the diff, the unit tier (355 passed), clean ruff, and `zensical build --clean`. Left: the version bounds, the unused `docs` extra and the runtime venv install, now ticket `dependency-bounds-relock`.

Related: [[board]]
