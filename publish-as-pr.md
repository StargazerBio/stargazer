---
title: publish-as-pr
status: done
priority: normal
created: 2026-12-03
pr: 79
---

The dashboard's Publish, Republish and Unpublish commit straight to `main`
of `StargazerBio/community-notebooks` as the `stargazer-workspaces` App
([[publish-to-git]]). `main` now has a ruleset that sends every other
change through a PR with a maintainer's approval, and the App bypasses it.
Publishing should follow the same path: one workflow for everything that
reaches `main`, and no bypass for the App.

## Plan

- **Publish** opens a PR from `publish/<domain>/<slug>`, made from `main`'s
  head, with the user's message and name. The owners check is unchanged.
- **Republish** while that PR is open commits the new version to its
  branch, so the PR updates in place. Once the PR is merged or closed, a
  republish resets the branch to `main` and opens a new PR.
- **Unpublish** opens a PR from `unpublish/<domain>/<slug>` that deletes
  the file. The file must be on `main` (404 otherwise), and the owners check
  is unchanged.
- **Unpublish during review** closes the open publish PR, and the notebook
  stops being published.
- **The tile** reads "Submitted as <path>" and links to the PR it opened. The dialogs say a maintainer
  reviews each change before it appears in the repo.

Pieces:

- [x] Infra: `app/community_notebooks.py`, the routes and tile in
      `app/workspace.py`, the dialogs, unit tests against the fake GitHub.
- [x] Infra docs: `docs/architecture/app.md` (Publishing Notebooks) and
      `.claude/reference/architecture/app_internals.md`.
- [x] Verified on the tenant as the test account.
- [ ] After the new dashboard is deployed to every user, remove the App's
      bypass from ruleset `28642702`: ticket [[ruleset-app-bypass]].
- [x] Stargazer's `docs/architecture/notebook.md` Sharing Notebooks:
      review, Publish as a PR, and the fork workflow. Stargazer PR 199,
      to merge after this deploys.
- [ ] community-notebooks README's Publish paragraph says it's committed
      here. READMEs are the user's to edit: the drift is listed in
      community-notebooks PR 11's description.

## Outcome

Shipped in infra PR 79 (merge 69ca086d): Publish, Republish and Unpublish
open PRs into `main` of `community-notebooks` as the App, Unpublish during
review closes the publish PR, and the tile reads "Submitted as". Stargazer
PR 199 (merge 4620d231) documents review, Publish as a PR and the fork
workflow in `docs/architecture/notebook.md`.

Verified with infra's unit tier (516 passed) and on the tenant as the test
account: publish, republish into the open PR, a reset branch after close,
and unpublish closing a PR in review (community-notebooks PRs 13 to 16,
closed with their branches deleted). The deletion PR for a file already on
`main` is covered by unit tests only.

Left: the App's bypass on `main` until every dashboard runs the new code
([[ruleset-app-bypass]]), and the community-notebooks README's Publish
paragraph, which is the user's to edit.

Related: [[board]], [[ruleset-app-bypass]], [[publish-to-git]], [[notebooks-in-git]], [[workspace-git]]
