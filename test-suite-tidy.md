---
title: test-suite-tidy
status: done
priority: normal
created: 2026-12-10
pr: 236
---
Hand-built run fakes, copied fixtures, tests restating pins, unparametrized duplicates, an unread fixture file and redundant asyncio markers. Still to do after #233 merges: parametrize test_pin_python.py and move union_signer next to the proxy tests. Found by the 2026-12-10 audit (group S-5).

## Outcome

Merged as #236 (7643d4e): shared `fake_run`, `write` and read-count helpers, tests that read pins from the header under test, parametrized duplicates, one unused fixture file and redundant asyncio markers removed. Verified by the unit tier (391 passed after merging `main`), the general and gatk tasks tiers in their images, and pre-commit. Left: parametrizing `test_pin_python.py` and moving `union_signer` next to the proxy tests, now that #233 has merged.

Related: [[board]]
