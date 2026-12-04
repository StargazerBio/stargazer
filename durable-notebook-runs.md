---
title: durable-notebook-runs
status: done
priority: high
created: 2026-12-02
pr: 198
---

A notebook submits a complete remote parent workflow, while Flyte owns run state, child-action IDs, replay and recovery. The client displays its native run link before waiting, labels hosted submissions by notebook, and can attach to an explicitly selected run name through `Run.get`. Attachment uses the original inputs and never falls back to submission on lookup failure. Failed runs use the native `flyte.rerun(..., recover=True)` API. Ordinary submissions create ordinary new executions. Task-cache declarations remain unchanged.

## Changes under review

- Stargazer #198: native run attachment, run links/labels and concise workflow guidance. No custom execution journal, content fingerprints, execution keys or editor polling.
- Community-notebooks #12: the existing clustering notebook submits one parent and uses native bounded `flyte.map` for its independently callable stages. Unpublished scientific notebook drafts are outside this PR. Focused SLE/callus parent-workflow edits remain in the original local drafts, with backups under `/tmp/notebook-drafts-before-native-simplification`.
- Infra #78 is merged: the notebook pod template requests native Karpenter voluntary-disruption protection while preserving its settings and normal app idle scaling.

## Verification recipe: native attachment and parent composition

1. Submit or select an existing remote run. Reopen the client and call `dispatch` with its explicit run name and no replacement inputs; confirm the same execution returns its declared output types.
2. Make a selected run inaccessible; confirm attachment raises without submitting another run. Confirm task inputs cannot silently replace the recorded inputs of a selected run.
3. Run the notebook parent with tiny real Flyte tasks and the real map API; verify stage connections, ordered results and propagation of child failures. Local execution checks composition, not remote concurrency.
4. Run notebook syntax/layout checks and scientific helper checks. Inspect serialized notebook pod metadata for the native annotation and preserved settings.

## Evidence

The simplified SDK suite passed 339 unit tests. Native attachment to Union run `nb-939640e3ab3e2809cdb7cfec169` returned typed result `73` without invoking submission. Two composition/failure-propagation tests passed using native Flyte mapping, and marimo/layout checks passed. The original local scientific drafts passed 25 helper checks. The merged infra pod-factory tests passed 33 checks. Independent review approved the simplified diffs; SDK commit hooks passed lint, docstring coverage, docs compilation and unit tests.

The two open PRs remain drafts. No notebook image or dashboard was deployed in this simplification pass, and no new remote verification run or app was launched. Full remote scientific execution remains outside the recorded evidence.

## Outcome

Shipped in stargazer PR 198 (merge `ae204176`), with infra PR 78 for the pod's disruption protection: notebooks attach to native Flyte runs by name, show the run link and label hosted submissions, and recover failed runs with `flyte.rerun(..., recover=True)`. Verified as in Evidence above: 339 unit tests, native attachment to a real Union run returning its typed result without a new submission, and native-map composition tests. Left: community-notebooks PR 12 (clustering as one parent workflow) is still open, and full remote scientific execution wasn't run.

Related: [[board]]
