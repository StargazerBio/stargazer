---
title: Build release images natively and reuse dependency layers
status: done
priority: normal
created: 2026-11-30
pr: 190
---

Build each release architecture on its native GitHub runner in parallel, then
assemble the existing multi-platform release tags. Separate dependency inputs
from SDK source and release metadata so source edits and version bumps reuse
the runtime environment, MCP dependencies and warmed notebook package caches.

PR: https://github.com/StargazerBio/stargazer/pull/190

## Verification recipe: release build caching

### Sub-features

- A1: dependency input extraction ignores source bodies and release versions,
  but preserves dependency headers, locks and dependency changes.
- A2: a real image builds and imports the current SDK with correct metadata.
- A3: rebuilding after a source edit and version bump reuses expensive layers.
- A4: native architecture builds produce digests merged into one release tag.

### How to get to it (user POV)

Merge a release bump. The release workflow builds AMD64 and ARM64 in parallel,
publishes their combined image, then opens infra's release pin PR.

### Driving it

Run extraction unit tests before implementation. Build the Dockerfile locally
on native ARM64, inspect the installed SDK version, CLI tools and proxy import.
Build again with a temporary source edit and version bump; inspect BuildKit's
cache-hit output and the changed SDK inside the image. Validate workflow syntax
with actionlint. The GitHub-native runner and registry manifest path is verified
in CI; do not claim local Docker verifies that orchestration.

### Gotchas

The local host is ARM64. Domain tool warming is AMD64-only and must remain so.
Pi and Claude configuration, marimo behavior and notebook volume links stay
unchanged. Do not publish test images to the release package.

## Evidence

- A1: tests failed before extraction existed; all 316 unit tests passed after
  implementation. Actionlint and all repository commit hooks passed.
- A2: built ARM64 natively and AMD64 under local emulation. ARM smoke passed
  Pi/Claude versions, MCP/SDK and proxy imports. A basic notebook installed
  offline and imported SDK version 2026.11.30. AMD64's locked GATK environment
  installed offline and samtools executed successfully.
- A3: a temporary source edit and version bump to 2026.11.30.99 rebuilt ARM64
  in 3.5 seconds. Runtime installation, MCP dependencies and notebook warming
  were all CACHED. The variant image imported the changed source and version;
  temporary source changes were restored.
- A4: independent review approved the matrix, digest merging and pin job
  dependencies. Native GitHub execution and registry manifest publication
  await a release run after merge; local timing does not measure CI duration.

The first warm attempt excluded the SDK and inadvertently omitted some notebook
packages. Full offline installation caught it; normal warm-script installation
was restored. Only the MCP dependency layer skips the SDK. All probe containers
removed themselves; no test image was published or tenant app launched.

## Outcome

Shipped as StargazerBio/stargazer#190 (7612e83a): release images build on native AMD64 and ARM64 runners in parallel with per-architecture caches, then the release and latest tags are assembled, and dependency inputs sit in a separate Docker stage so source edits and version bumps reuse the expensive layers.

Verified with 316 unit tests, Ruff, actionlint, commit hooks and an independent review. Both architectures were built locally and smoke-tested; a source edit with a version bump rebuilt ARM64 in 3.5 s with the dependency and warming layers cached.

Left: the native runner orchestration and the combined registry publication are only linted and reviewed, and need a release run to confirm. The 3.5 s figure is a warmed local rebuild, not CI duration.

Related: [[board]], [[release-2026-11-30]], [[pi-notebooks]]
