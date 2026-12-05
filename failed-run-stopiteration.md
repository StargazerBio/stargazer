---
title: failed-run-stopiteration
status: backlog
priority: normal
created: 2026-12-04
---

A cluster `dispatch()` whose run fails raises `RuntimeError: coroutine raised StopIteration` instead of the run's error. `collect_outputs` (`src/stargazer/execution.py`) awaits `run.wait.aio()`, which returns normally for a failed run, then `typed_outputs` fails on the missing outputs. Measured 2026-12-04 on run `uhzgzngp6xjxbd9rhrd8` in `u-pryce` (the task raised `RuntimeError: before deadline`). The fix raises the run's own failure (`run.raise_for_status` or the first failed action's error) before reading outputs.

Related: [[board]] [[dispatch-recovers-runs]]
