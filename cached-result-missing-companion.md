---
title: cached-result-missing-companion
status: done
priority: normal
created: 2026-12-12
---
A cached step checks that the assets it returns are still stored, but not
their companions: `sort_sam` returns a BAM and stores its `.bai` beside it, and
the result names only the BAM. Delete the `.bai` on its own, which the asset
manager allows, and the next workflow run reuses the BAM, then fails in the
step that needs the index. Running the workflow again fails the same way,
since the BAM still hits. The ways out are deleting the BAM too, or a run with
`overwrite_cache=True`, which a notebook's "Run" has no control for.

Found in review of [[data-aware-caching]], by reading the code, not run.

Listing the companions left in the index doesn't show it, because a deleted one
has no row. The result has to say which companions it was stored with, or
deleting a companion has to reach its parent. Options to weigh:

- `Asset.store()` notes the companions' CIDs on the asset it returns, and the
  check looks each one up.
- Deleting a companion on its own also drops its parent, or warns.
- The step that finds an index missing says how to get it back.

## Outcome

Won't be built, decided 2026-12-21: [[data-aware-caching]] no longer checks any
cached result against the store, so a companion is no special case. A published
one is fetched from the public copy. Otherwise the tool that needs it fails, and
running the workflow with `overwrite_cache=True` makes it again, which the
workflow guide says.

Related: [[board]], [[data-aware-caching]], [[stale-companion-cache]]
