---
title: workspace-git
status: later
priority: normal
created: 2026-12-03
---

Hosted notebooks, where the terminal agent edits, and local work on the same
notebook meet only by hand today: Download the `.py`, change it, bring it
back in through Open from GitHub or Publish. Nothing merges, and two users
can't work on one notebook. A workspace notebook forgets where it came from
(Open from GitHub brings in one file), and Publish opens a PR as the App.

Make `StargazerBio/community-notebooks` the shared remote. A workspace
notebook opened from it is a git checkout in its own volume, on a branch of
its own. The pod pulls, pushes and opens PRs as the user. A local clone of
the same repo works on the same branches. Collaborators, hosted or local,
share a branch or a PR.

## Decided (2026-12-03)

- **One repo, the community repo.** Not a repo per notebook. Private repos
  and users' own repos are out of scope.
- **Users get write access as outside collaborators** on that one repo,
  added by GitHub username. They don't join the org or a team.
- **Pods act as the user** through the `stargazer-workspaces` App's user
  login, not as the App, so commits, pushes and PRs carry the user's name.
- **Git is opt-in.** A user who never connects GitHub keeps everything that
  works today: saving, Download, Publish through the App. Per-user GitHub
  login was removed once already for adding consent screens in front of
  saving (ticket [[workspace-state-object-storage]]), so connecting GitHub
  is never needed to save a notebook.
- **No pasted tokens.** GitHub's docs rule out fine-grained tokens for
  outside collaborators on an org's repos; only classic ones work there.
  A classic `public_repo` token can push to every public repo the user
  can write to, by default never expires, and every notebook could read
  it, including someone else's community notebook. The App's short-lived
  user tokens reach only this repo.
- **Until this ships, Publish goes through the App** (ticket
  [[publish-as-pr]]). Branches, commits and PRs are the bot's, crediting
  the user by name.
- **Volumes stay.** The volume holds the working tree between sessions.
  Its commits are the crash net for uncommitted work, and git is the
  shared history. Pushing work in progress to GitHub instead would rebuild
  autosave on a public remote.

## Deferred (2026-12-03)

Connecting GitHub brings back the extra sign-in screens Stargazer avoids,
so it waits until users ask for it. Until then, local work goes through the
usual fork workflow, entirely on GitHub: fork the repo, push to the fork,
open a PR into `main`, and bring a version back into a workspace with Open
from GitHub on the fork's link. Stargazer's `docs/architecture/notebook.md`
(Sharing Notebooks) documents it. Publish stays the App's PR for everyone.

## Plan

Pieces that ship as their own PRs become tickets of their own when this
moves to `backlog`.

- [x] **Protect `main` on `community-notebooks`.** Ruleset `28642702`
      (2026-12-03) on the default branch: changes through PRs, 1 approval
      from a code owner, stale approvals dismissed on push, the `layout`
      check required, no force-push or deletion. Org admins and the
      `stargazer-workspaces` App bypass it, so Publish's direct commits
      keep working. `.github/CODEOWNERS` naming the maintainers is
      community-notebooks PR 11. Until it merges, any approval counts.
      Publish under the bypass hasn't been run since the ruleset went on.
- [ ] **Connect GitHub in the dashboard (infra).** Settings offers Connect
      GitHub: the App's user authorization flow, a callback route, and the
      user's GitHub login and refresh token stored in their project. Only
      the dashboard refreshes, since refresh tokens are single-use (from
      memory, unchecked) and two pods refreshing at once would race.
- [ ] **A token endpoint for pods (infra).** A notebook pod presents its
      signed project token, as it does for `/issues`, and gets a fresh
      short-lived user access token. Its contract goes in Stargazer's pod
      contract.
- [ ] **Add collaborators (infra).** `stargazer-users` adds a connected
      user's GitHub login to `community-notebooks` with write access,
      using the admin's own GitHub credential rather than the App, which
      keeps the App without Administration permission.
- [ ] **Git in the pod (this repo, `runtime/`).** A git credential helper
      and a `gh` wrapper that set the token from the dashboard's endpoint.
      The author email is the user's GitHub noreply address, since the
      repo is public. Only notebooks checked out from the repo get them:
      a notebook opened from a community link runs someone else's code.
      Add `gh` to the image if it isn't there.
- [ ] **Open a community notebook as a checkout (infra and `runtime/`).**
      A partial clone (`--filter=blob:none`) that sparse-checks out only
      the notebook's file, on a new branch. Bringing in a community
      notebook becomes this when the user has GitHub connected.
- [ ] **Docs.** Infra's `docs/architecture/app.md` (GitHub connection,
      token endpoint), Stargazer's `docs/architecture/runtime.md` (the
      helper and the endpoint in the pod contract), and the sharing
      section of `docs/architecture/notebook.md`.

## Open questions

- **Who checks `owners`?** The dashboard refuses a write to a path whose
  header names other owners, but direct pushes skip the dashboard. Owners
  are Union subjects, and a PR's author is a GitHub login, so CI can't
  check them without a mapping. Lean: code-owner approval on every PR is
  the check for direct PRs, and the dashboard keeps checking its own
  Publish commits.
- **Where the checkout is made.** The dashboard makes volumes and needs the
  file's text for the manifest before any pod runs. The pod already has
  git and the user's token. Lean: the dashboard writes the file and
  manifest as Open from GitHub does now, and the pod makes the checkout
  on its first edit start, when the volume has no `.git`.
- **Path in the volume.** The repo's layout is `<domain>/<name>.py`, but
  the pod expects the notebook at `/workspace/<slug>/<file>`. Either the
  checkout's root is the volume's root and the notebook path gains its
  domain folder, or the sparse checkout's file is placed at the root.
- **Publish once git is in.** Keep the App's PRs for users without GitHub,
  or drop Publish for users who push and open PRs from the pod.
- **Autosave interval.** With git holding the shared history, the
  dashboard's manifest copy of a running notebook matters less. Fixing the
  commit interval at a few minutes and dropping it from Settings would
  simplify things. That's separate from this ticket.

## Risks

- A pod's token is readable by any code in that notebook for its lifetime
  (about 8 hours, from memory). A user token reaches only what both the
  user and the App can reach, and the App is installed on
  `community-notebooks` alone without the workflows permission. So it's
  limited to pushing branches and opening PRs there, and can't change CI.
- Everything pushed is public. Push and the docs say so. Work that should
  stay private stays uncommitted, in the volume.

Related: [[board]], [[notebooks-in-git]], [[publish-to-git]], [[open-from-github]], [[open-github-folder]], [[tighten-github-token-scope]], [[workspace-state-object-storage]], [[durable-notebook-runs]]
