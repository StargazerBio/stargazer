---
title: dispatch-recovers-runs
status: doing
priority: normal
created: 2026-12-04
---

Re-running a notebook cell that sends work to the cluster should recover its run, not start the work over: a restarted kernel, a reopened notebook or a dropped connection should cost nothing. Today `dispatch(..., run_name=...)` attaches only to a run name pasted in by hand (#198).

## Plan

`dispatch()` in remote mode, with no `run_name`:

- [ ] Key the run: a hash of the task's name, its module file's bytes (an edit to the notebook or an SDK upgrade gives a new key) and the inputs' repr. Submit with the label `stargazer-run: <key>`, beside the hosted `stargazer-notebook` label.
- [ ] Before submitting, look up the newest run with that label. Running, queued or succeeded: attach and return its typed output. Failed, aborted or timed out: `with_runcontext(mode="remote", labels=...).rerun(name, recover=True)`, so the recovered run carries the label and the next lookup finds it, then wait on it. None: submit.
- [ ] Show the run link before waiting in every branch.
- [ ] Unit tests in `tests/notebooks/test_ui.py`; docs (`docs/guides/where-your-code-runs.md`, `docs/architecture/notebook.md`), the template and `runtime/notebook_agent.md` say re-running the cell recovers.
- [ ] Verify on the Union tenant as the test account: submit, re-run the cell (attaches, no new run), fail a run and re-run (recovers, reusing succeeded actions), re-run again (attaches to the recovered run).

Related: [[board]]
