---
title: tutorials-in-workspace
status: review
priority: high
created: 2026-12-09
pr: 220
---

The Stargazer side of [[workspace-assets-split]]: hosted, the tutorials are
seeded into each user's Workspace as ordinary notebooks, and the Assets
section holds only data.

Branch `feat/tutorials-in-workspace`.

- [x] Each tutorial declares its tile in its setup block, `main_name` and
  `main_description`, so the dashboard seeds it like any notebook with no
  registry of its own. Names keep the reading order (`1. Assets` …
  `4. Execution`).
- [x] Docs say notebooks live in the Workspace and data in Assets:
  `docs/getting-started.md` (Hosted, Where to Go Next, the Assets screenshot
  and its caption), `docs/architecture/overview.md`,
  `docs/architecture/notebook.md` (the taxonomy and built-in notebooks),
  and any module docstring that says the explorer lists notebooks
  (`notebooks/tutorials/__init__.py`, the Assets tutorial).
- [x] The Assets screenshot retaken from the test account once the infra
  branch is deployed.

Related: [[board]], [[workspace-assets-split]].
