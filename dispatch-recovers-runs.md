---
title: dispatch-recovers-runs
status: done
priority: normal
created: 2026-12-04
pr: 212
---

Re-running a notebook cell that sends work to the cluster should recover its run, not start the work over: a restarted kernel, a reopened notebook or a dropped connection should cost nothing. Today `dispatch(..., run_name=...)` attaches only to a run name pasted in by hand (#198).

## Plan

`dispatch()` in remote mode, with no `run_name`:

- [x] Key the run: a hash of the task's name, its module file's bytes (an edit to the notebook or an SDK upgrade gives a new key) and the inputs' repr. Submit with the label `stargazer-run: <key>`, beside the hosted `stargazer-notebook` label.
- [x] Before submitting, look up the newest run with that label. Running, queued or succeeded: attach and return its typed output. Failed, aborted or timed out: `with_runcontext(mode="remote", labels=...).rerun(name, recover=True)`, so the recovered run carries the label and the next lookup finds it, then wait on it. None: submit.
- [x] Show the run link before waiting in every branch.
- [x] Unit tests in `tests/notebooks/test_ui.py`; docs (`docs/guides/where-your-code-runs.md`, `docs/architecture/notebook.md`), the template and `runtime/notebook_agent.md` say re-running the cell recovers.
- [x] Verify on the Union tenant as the test account: submit, re-run the cell (attaches, no new run), fail a run and re-run (recovers, reusing succeeded actions), re-run again (attaches to the recovered run).

## Verification recipe

From a checkout, against a user project that has its `UNION_API_KEY` secret (`flytesnacks` has none):

1. A module with an env declaring `flyte.Secret(key="UNION_API_KEY", as_env_var="_UNION_EAGER_API_KEY")`, a workflow `wf(x)` calling `step_one` then `step_two`, and `step_two` raising while `time.time() < DEADLINE` (a module constant ~2 min ahead).
2. A driver that sets a `run_location()` to remote (`where._value = "remote"`), `flyte.init_from_config("~/.flyte/union.yaml", project=<project>)`, and calls `dispatch(where, wf, x=4)` three times: once at once, once after the deadline, once more. After each, list `Run.listall(with_labels={"stargazer-run": _run_key(wf, {"x": 4})})`.
3. Expect: the first call fails and leaves one labeled run; the second creates a recovered run whose `step_one` action is `RECOVERED`, returns the output, and that run carries the label; the third returns the output and adds no run.

Evidence (2026-12-04, `u-pryce`): key `1e31397737e284a0fb457d5714ceab19`. Call 1: run `uhzgzngp6xjxbd9rhrd8` FAILED ("before deadline"). Call 2: run `uj2skzrp6mbb554hmvst` SUCCEEDED, result 50, actions a0 SUCCEEDED, step_one RECOVERED, step_two SUCCEEDED. Call 3: result 50, runs under the key still those two. A marimo `@app.function`'s module is `__main__` with `__file__` the notebook path (`marimo export html` probe), so a notebook edit changes the key.

## Outcome

Shipped in PR 212 (merged 2026-12-05): `dispatch()` on the cluster keys each run by task, module bytes and inputs, labels it `stargazer-run: <key>`, and on a re-run attaches to a live or succeeded run or recovers a failed one with `recover=True`. Verified on the tenant in `u-pryce` (the recipe above): fail, recover with `step_one` RECOVERED, then attach with no new run. Unit suite 354 passed. Left: a failed run surfaces as `coroutine raised StopIteration`, ticket [[failed-run-stopiteration]]. No review comments.

Related: [[board]]
