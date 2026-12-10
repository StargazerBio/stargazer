---
title: infra-teardown-test
status: done
priority: low
created: 2026-12-03
pr: 87
---

Infra's `tests/unit/test_deploy.py::test_verification_teardown_keeps_the_dashboard` fails on `main` (at `14028bd`) with an argparse `ArgumentError` from `union_dashboard.py teardown`: the test calls the verification teardown with arguments its parser no longer accepts, or the parser changed under it. Found while verifying infra PR 83, where it failed identically before and after the change. Fix the test or the script so `uv run pytest` is green on `main`.

## Outcome

Shipped in infra PR #87: the verify-dashboard teardown test matches the script, which now takes the apps a check started and refuses the dashboard. Infra's unit tier is green again (461 passed). Nothing left.

Related: [[board]], [[unlimited-tier]]
