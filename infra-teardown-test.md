---
title: infra-teardown-test
status: review
priority: low
created: 2026-12-03
pr: 87
---

Infra's `tests/unit/test_deploy.py::test_verification_teardown_keeps_the_dashboard` fails on `main` (at `14028bd`) with an argparse `ArgumentError` from `union_dashboard.py teardown`: the test calls the verification teardown with arguments its parser no longer accepts, or the parser changed under it. Found while verifying infra PR 83, where it failed identically before and after the change. Fix the test or the script so `uv run pytest` is green on `main`.

Related: [[board]], [[unlimited-tier]]
