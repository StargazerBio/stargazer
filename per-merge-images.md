---
title: per-merge-images
status: review
priority: high
created: 2026-12-05
pr: 215
---

Every merge to `main` that changes what the notebook image holds builds that image, and infra tracks `main` by commit rather than by release. Before this, a fix in `runtime/` or `src/` reached notebook pods only after a version bump PR, the release publish and infra's pin PR. On 2026-12-05 #209 (marimo waits for the mount) was merged but unreleased while `nb-crop-gmm-edit` served 503s from the bug it fixed.

## Plan

One commit pins both halves, as a release does now, so a dashboard and its pods still agree: infra pins `stargazer-bio @ https://github.com/StargazerBio/stargazer/archive/<sha>.tar.gz` (the form its AGENTS.md already documents for testing a branch), and the pods run `ghcr.io/stargazerbio/stargazer:<sha>`, published from that same commit.

- [x] **stargazer: `release.yml` builds per merge.** It runs on a push to `main` that changes `runtime/**`, `src/**`, `pyproject.toml` or `pixi.lock` (what `runtime/Dockerfile` copies, less `README.md` and `.dockerignore`). The image jobs run on every such push and tag the multi-platform manifest with the full commit SHA. When `pyproject.toml`'s version has no tag yet, the same run also tags `v<version>` and `latest` and publishes the package to PyPI, as now. Runs share one concurrency group without cancelling, so a run in progress (perhaps mid-release) finishes and only the newest pending run is kept.
- [x] **stargazer: the `pin` job tracks `main`.** After every image publish it moves infra's standing branch `track/stargazer-main` to the commit's archive pin (`uv lock`), force-pushes it, and opens the PR if none is open, else retitles it, naming the short SHA. Releases no longer open pin PRs.
- [x] **infra: the image follows the pin.** `app.deploy.notebook_image()` reads how `stargazer-bio` was installed (PEP 610's `direct_url.json`): from a StargazerBio/stargazer archive URL, the image is `ghcr.io/stargazerbio/stargazer:<sha>`; from PyPI, `:v<version>` as now. `stargazer_version()` reports `<version>-<short sha>` for an archive install, so a deploy names its commit. `STARGAZER_NOTEBOOK_IMAGE` still overrides.
- [x] **Docs.** stargazer `docs/architecture/runtime.md` (the release section) and the `release.yml` header; infra AGENTS.md (The Stargazer release), `app_internals.md` and the `verify-dashboard` skill (`ghcr.io/stargazerbio/stargazer` holds per-merge SHA tags and releases).

Releases keep publishing `stargazer-bio` to PyPI for SDK users and the `v<version>`/`latest` image for local use, cut whenever a milestone is worth naming. Infra no longer moves with them.

Order: infra's PR merges first, since a pin PR merged without it would pair a commit's package with the release image.

## Verification recipe

- infra: a unit test that `notebook_image()` maps an archive-URL install to the SHA tag and a PyPI install to the version tag. On the tenant, deploy the test account's dashboard from an infra worktree pinned to a `main` commit's archive whose `:<sha>` image exists, launch a notebook, and confirm the pod's image digest is that tag's.
- stargazer: `actionlint` on `release.yml`. The first merge after this lands is the real check: its run publishes `:<sha>` and opens or updates infra's `track/stargazer-main` PR, and a docs-only merge starts no run.

PRs: StargazerBio/stargazer#215 (workflow, docs) and StargazerBio/infra#85 (the image follows the pin; merges first). The tenant check waits for the first image-changing merge after #215.

Related: [[board]] [[publish-stargazer-image]] [[infra-sdk-pin-bump]] [[pypi-release]]
