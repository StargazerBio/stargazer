---
title: notebook-sync
status: done
priority: normal
created: 2026-12-03
pr: 80
---

Once a workspace notebook is published, its tile's Publish becomes
Republish, which only pushes: it commits the workspace's copy to the
publish branch and never brings anything back. A maintainer's fix in
review, a co-owner's change, or an edit made on `main` after the merge
never reaches the workspace. Replace Republish with **Sync**, which pushes
or pulls between the workspace and the notebook's copy on GitHub. Once the
publish PR is merged (or closed), Sync works against `main` and pushes to a
new branch cut from it, opening a new PR.

## Plan

**What Sync compares against.** The notebook's remote copy is the file on
`publish/<domain>/<name>` while that branch's PR is open, else the file on
`main`. A push after the PR closed resets the branch to `main`'s head and
opens a new PR, as Republish does today, so the branch is cut only when
there's something to push.

**Which way it goes.** The published row (`published:<slug>` in the user's
state table) gains two git blob SHAs recorded at every publish and sync:
`local_sha`, of the workspace source, and `remote_sha`, of the file on
GitHub. Two are needed because the pushed file isn't the workspace's text:
publishing writes the owners into its `[tool.stargazer]` table.

- Neither changed: nothing to do, "Up to date".
- Only the workspace changed: push. The commit goes to the publish branch
  with the owners check Publish runs, and opens a PR when none is open.
- Only GitHub changed: pull. The remote file becomes a new version of the
  workspace notebook, through the same conditional manifest write the
  gear's settings use. A notebook a pod has is a 409 ("Stop the notebook
  before syncing"), since the pod writes its own volume.
- Both changed: a 409 the dialog turns into a choice, keep mine (push over
  it, theirs stays in the branch's history) or take GitHub's (pull over
  it, mine stays in the volume's versions). The route takes
  `prefer=local|remote` for the second request.
- No remote file (a first PR closed unmerged): push.

A row without the SHAs, from before Sync, reads as both changed and gets
the choice.

**The tile.** Sync replaces Republish, one click, no dialog; Unpublish and
the "Submitted as" link stay. A push's commit message is
`Sync <path>` crediting the user, like Publish's. The page reloads after a
push or pull, since a pull can retitle the tile.

Pieces:

- [x] Infra: `sync()` in `app/community_notebooks.py`, `/workspace/sync`
      in `app/workspace.py`, Sync on `_tile.html`, the conflict choice in
      `dashboard.html`; unit tests against the fake GitHub for each case.
- [x] Infra docs: `docs/architecture/app.md` (Publishing Notebooks) and
      `.claude/reference/architecture/app_internals.md`.
- [x] Stargazer's `docs/architecture/notebook.md` Sharing Notebooks: Sync
      after publishing.
- [x] Verified on the tenant as the test account: publish, push an edit,
      pull a commit made on the branch, the conflict choice, and a push
      after the PR closed opening a new one.

Infra PR 80; Stargazer docs PR 200, to merge after infra 80 deploys.

## Verification recipe

On the tenant as the test account, with the branch's dashboard deployed
(infra `verify-dashboard`): create a workspace notebook, publish it as
`test/<name>`, then drive Sync: nothing changed (`current`), a gear edit
(`pushed`, a commit on the same PR), a `gh api -X PUT .../contents/<path>`
commit on `publish/test/<name>` (`pulled`, then `current`), both changed
(the dialog; Keep mine pushes, Take GitHub's pulls), a remote edit while
running in edit mode (409), and after `gh pr close` a local edit (`pushed`,
a new PR). Close every PR with `--delete-branch`, unpublish and delete the
notebook, and run teardown.

Ran 2026-12-03: all seven passed (community-notebooks PRs 19 and 20,
closed, branch deleted). A merged PR is covered by unit tests only.

## Outcome

Shipped in infra PR 80 (merge 1b54ce3): Sync replaces Republish, pushing to
the open publish PR or a new one after it closes, pulling GitHub's changes
into the workspace, and asking which to keep when both changed. Verified with
infra's unit tier (536 passed) and on the tenant as the test account (see the
recipe). The same PR scoped `union_dashboard.py teardown` to named apps.

Left: Stargazer PR 200 documents Sync in `docs/architecture/notebook.md`,
to merge now that infra 80 is out. A merged publish PR followed by Sync is
covered by unit tests only.

Related: [[board]], [[publish-as-pr]], [[workspace-git]], [[ruleset-app-bypass]]
