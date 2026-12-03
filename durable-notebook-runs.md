---
title: durable-notebook-runs
status: review
priority: high
created: 2026-12-02
pr: 198
---

Notebook eviction loses the in-memory run handle and notebook-side orchestration, even though submitted remote runs survive. Remote dispatch must recover the same execution after a process restart, including an ambiguous submission response, and preserve typed outputs. A named execution is derived from the notebook, task code, effective inputs, project/domain, and an explicit execution key. Record its identifier in owner-scoped durable storage before submission; backend named-run uniqueness closes the submission race. Existing failed runs remain visible; a new execution requires a different key. Local dispatch keeps local behavior.

The editor detects a changed server incarnation and offers a reload with a warning to preserve unsaved text, instead of retrying stale tokens indefinitely. Notebook pods request Karpenter voluntary-disruption protection through their Flyte pod template, preserving declared pod settings and volume mounts. Community analysis notebooks submit parent workflows; tasks remain independently callable. Human review can separate complete analysis stages.

## Verification recipe: durable workflow recovery

- Submission: interrupt after backend acceptance; start a fresh client with identical code and inputs; confirm one run ID and typed outputs.
- Concurrency: simultaneous clients for the same execution return the same run; changed input/code/key select another execution.
- Failures: authentication and transport errors propagate; failed executions are not silently replaced.
- Editor: simulate a changed server ID and confirm a reload prompt; unchanged ID and ordinary authentication failures do not trigger it.
- Protection: serialize the Flyte app pod and inspect tenant audit data for retained annotations; no tenant kubectl mutations.
- Workflows: exercise parent workflows with fixtures and inspect their task graph; notebook import/layout checks preserve independently exported tasks.
- Drive isolated probes on the devbox and tenant; stop only apps/runs started for these checks. Leave the user's current notebook and runs alone.

## Review evidence

Draft PRs: Stargazer #198 (ae9b7b7c), infra #78 (ece63e5), community-notebooks #12 (6e66e3f). SDK unit suite: 342 passed; infra unit suite: 502 passed; community checks: 28 passed. SDK commit hooks passed, including docs compilation, docstring coverage, lint and unit tests. Independent review approved the changes.

Real Union run `nb-939640e3ab3e2809cdb7cfec169`: the submission process exited after acceptance; a fresh process attached to the same run and retrieved typed output `73`. Resume-latest also recovered that run with different supplied widget defaults and execution label. A local browser drive restarted the proxy, observed the restart banner and verified the reload action. Debug notebook image: `ghcr.io/stargazerbio/debug@sha256:1d2f3e4c916829e20d2e3002734876d838ae60eb005919f4cfde1f98fd2988d2`.

The user requested wrap-up before the live tenant annotation/pod-restart drive and full scientific parent reruns. Those remain outstanding; all PRs are drafts and nothing is released or deployed into the user's notebook/dashboard. No verification apps were deployed. Final live runs in u-pryce: empty. Local verification servers were stopped. The original community notebook drafts and dirty checkout were preserved.

Related: [[board]]
