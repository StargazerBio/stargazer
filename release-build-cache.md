---
title: Build release images natively and reuse dependency layers
status: doing
priority: normal
created: 2026-11-30
---

Build each release architecture on its native GitHub runner in parallel, then
assemble the existing multi-platform release tags. Separate dependency inputs
from SDK source and release metadata so source edits and version bumps reuse
the runtime environment, MCP dependencies and warmed notebook package caches.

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

Related: [[board]], [[release-2026-11-30]], [[pi-notebooks]]
