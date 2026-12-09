---
title: failed-run-stopiteration
status: review
priority: normal
created: 2026-12-04
pr: 219
---

A cluster `dispatch()` whose run fails raises `RuntimeError: coroutine raised StopIteration` instead of the run's error. `collect_outputs` (`src/stargazer/execution.py`) awaits `run.wait.aio()`, which returns normally for a failed run, then `typed_outputs` fails on the missing outputs. Measured 2026-12-04 on run `uhzgzngp6xjxbd9rhrd8` in `u-pryce` (the task raised `RuntimeError: before deadline`). The fix raises the run's own failure (`run.raise_for_status` or the first failed action's error) before reading outputs.

## Verification recipe

From a checkout, against a user project that has its `UNION_API_KEY` secret: a module with an env declaring `flyte.Secret(key="UNION_API_KEY", as_env_var="_UNION_EAGER_API_KEY")` and a task raising `RuntimeError("check failure <tag>")`; a driver that sets a `run_location()` to remote, runs `flyte.init_from_config("~/.flyte/union.yaml", project=<project>)` and awaits `dispatch(where, task, x=<new input>)` (a new input so dispatch submits rather than recovering). Expect the run FAILED and `dispatch` to raise `flyte.errors.RuntimeUserError: RuntimeError: check failure <tag>`.

Evidence (2026-12-08, `u-pryce`): on `main`, run `u9t4c959rmm4dh7sz9r7` FAILED and `dispatch` raised `RuntimeError: coroutine raised StopIteration`; on the branch, run `ux9nfs49674g58xlpmq6` FAILED and it raised `RuntimeUserError: RuntimeError: check failure tag-stopiter-7731`.

Related: [[board]] [[dispatch-recovers-runs]]
