---
title: notebook-run-name
status: doing
priority: normal
created: 2026-12-10
---

`run_location()` and `dispatch()` in `stargazer.notebooks.ui` should handle `--run-name` themselves, so any notebook renders a finished cluster run headless (`marimo export html <nb> -- --run-name <run>`) with no code of its own. Four community notebooks each carry a copy of that handling today; they drop it once this ships in a release.

Related: [[board]]
