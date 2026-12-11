---
title: workspace-assets-split
status: done
priority: high
created: 2026-12-09
pr: 89
---

The dashboard's two sections get one job each: **every notebook lives in the
Workspace, and the Assets section holds only data.** Today the asset explorer
still lists the built-in tutorials (`app.notebooks.builtin_entries`, made-up
records with a CID and `asset=notebook` keyvalues) and the community repo's
notebooks (Featured and Community sources), and launches tutorials from
explorer cards in a `tutorials` section. Notebooks stopped being assets with
[[drop-notebook-asset]] and [[retire-public-notebooks]]; this finishes the
split in the dashboard, in `StargazerBio/infra`.

Branch `feat/workspace-assets-split` in infra. Merges after PR 88
([[dashboard-respects-holder]], also changes `app/workspace.py`) and after
the Stargazer side, [[tutorials-in-workspace]], whose tutorials declare
their own tiles.

## Plan

- **Tutorials are seeded into a new workspace, once.** On the owner's
  dashboard load, after the terms are accepted, if the state table has no
  seeded marker, every notebook in the installed `stargazer.notebooks.tutorials`
  package is created as an ordinary workspace notebook, named and described
  by its own `main_name`/`main_description`; a name already taken is skipped.
  The marker is written after, so a failed seed retries next load and a
  concurrent one only meets 409s. Deleting a seeded tutorial never brings it
  back. Existing users get them on their next visit. Where workspace writes
  aren't possible (the devbox), nothing is seeded and no marker is written.
- **Nothing marks a tutorial as special.** No `tutorials` section in
  launch, copy, per-notebook paths or the explorer; no registry of titles
  (`NOTEBOOKS`, `by_slug`, `builtin_*`); no slugs reserved for them.
- **Community notebooks are browsed from the Workspace.** The Featured and
  Community listing moves from the explorer into the Workspace section, each
  notebook with Add to workspace (`/workspace/copy` from `community`, as now)
  and View on GitHub. `community_listing` returns notebook listings, not
  asset-shaped entries.
- **The explorer is data only.** Sources are Mine and Public; notebook cards,
  their launch, the `notebook_keyvalues`/`NOTEBOOK_KEY` plumbing and the dead
  `NOTEBOOK_KEY` skip in `/assets/schema` go. The built-in default filter is
  Mine. A saved default naming a removed source keeps working (dropped, as
  now).
- `docs/architecture/app.md` and `.claude/reference/architecture/app_internals.md`
  say the same.

Pieces:

- [x] Seeding on first load, with tests
- [x] Remove the tutorials section and registry
- [x] Community browser in the Workspace
- [x] Explorer data only
- [x] Docs
- [x] Verified on the tenant as the test account (all but Add to workspace making a tile: the test account already held every community notebook; evidence in infra PR 89)

## Verification recipe

On the tenant, as the test account, with the branch's dashboard deployed
(the infra `verify-dashboard` skill):

1. Clear the test account's seeded marker, load the dashboard: the four
   tutorials appear as Workspace tiles, with the gear, delete and publish
   like any notebook. Time the first load.
2. Launch one in Edit; it opens and saves like any workspace notebook.
3. Delete one, reload: it stays gone.
4. The Assets section lists no notebook under any filter.
5. The Workspace's community browser lists Featured, and Add to workspace
   makes a tile.

## Outcome

Merged as infra#89 (ed9f825): tutorials are seeded once into a new workspace as ordinary notebooks, the community browser lives in the Workspace, and the explorer lists only data (Mine and Public). Verified on the tenant as the test account: the four tutorials seeded, one launched in Edit, a deleted one stayed gone, and no notebook appeared in the explorer; the unit tier passed apart from the devbox test fixed by infra#90. Left: Add to workspace creating a tile wasn't driven (the test account already holds every community notebook) and is covered by unit tests only.

Related: [[board]], [[tutorials-in-workspace]], [[drop-notebook-asset]], [[retire-public-notebooks]], [[community-explorer-listing]], [[dashboard-respects-holder]], [[workspace-slug-shadows-shipped]].
