---
title: notebook-run-name
status: review
priority: normal
created: 2026-12-10
pr: 227
---

`run_location()` and `dispatch()` in `stargazer.notebooks.ui` should handle `--run-name` themselves, so any notebook renders a finished cluster run headless (`marimo export html <nb> -- --run-name <run>`) with no code of its own. Four community notebooks each carry a copy of that handling today; they drop it once this ships in a release.

## Verification recipe

Render a notebook with no `--run-name` code of its own against a finished cluster run of its parent task: `marimo export html <nb> -- --run-name <run>` from a checkout, with the tenant config and the store's AWS profile. Expect exit 0, the run's results in the HTML, and an unchanged run list before and after. Measured on PR #227: diabetes-TB against `ugnclrt7m5r5wpkf2bc9` rendered 5,747/5,747 and 5,888/5,888, and `Run.get(...).action.task_name` equalled `task.name` (`diabetes-tb-run.analyze_tb`).

Related: [[board]]
