---
title: data-aware-caching
status: review
priority: normal
created: 2026-05-19
pr: 240
---

Turn on Flyte's task cache, keyed on what a task's assets contain, so a
workflow re-run only runs the tasks whose inputs are new. Workflows run the
queries (`assemble()`), so their inputs change as the index grows and they
stay uncached. Tasks take fixed assets, so when a query returns one more
sample, the fan-out re-runs only that sample's tasks, and only the steps
that gather across samples (`combine_gvcfs`, `joint_call_gvcfs`) run again.

**Today nothing caches.** Neither `gatk_env` nor `scrna_env` sets `cache=`,
`TaskEnvironment` defaults to `"disable"`, and no task overrides it, so every
run re-runs every task. Because tool outputs aren't byte-stable (GATK writes
a `Date=` into VCF headers; inferred), each re-run also uploads new CIDs and
adds rows to the index.

## How Flyte keys the cache

Read in Flyte 2.10.7 (`flyte/_internal/runtime/convert.py`), not measured:
the key is a hash of the inputs, the task name, its interface and a cache
version. A dataclass input is hashed as its whole msgpack bytes, unless its
literal carries a `hash`, which is used in place of the bytes. With
`cache="auto"`, the version is `FunctionBodyPolicy`: a hash of the task
function's own source.

## What breaks the key, and what to do

- **Metadata edits miss.** An `Asset` input is hashed with its `keyvalues`,
  which a user can edit on a stored file (and which carry `_owner`). The same
  bytes with a changed note miss. Key assets on their CID: set the literal's
  `hash` to the CID (or the CIDs of a list), so only content counts. Check
  that a typed field a task reads (`sample_id`, `duplicates_marked`) changes
  only along with the CID, or keep the fields it reads in the key.
- **`path` changes with where the bytes live.** A public asset's `path` is
  the IPFS gateway; the user's own copy of the same CID is
  `{store_root}/users/{owner}/assets/{cid}/{name}`. Keying on the CID covers
  this too.
- **Tool upgrades don't clear it.** `FunctionBodyPolicy` sees only the
  function body: not the image, so a GATK bump keeps serving old results, and
  not the helpers a task calls. Add a cache policy that hashes the image
  (`VersionParameters.image`) beside the function body.
- **Companions aren't inputs.** `fetch()` finds an asset's companions (the
  `.fai`, `.dict`, aligner index) by querying at run time. A hit returns a
  result that was right when it ran; a miss can pick up different
  companions. Leave it unless it bites, and see ticket
  [[stale-companion-cache]].
- **Scope.** `flyte.run` looks the cache up across projects by default
  (`cache_lookup_scope="global"`, read in 2.15.0). One task run directly in
  two projects didn't share a result (measured), but workflow steps weren't
  tried, so the key carries the store and the owner instead of relying on it.

## Plan

Measured on the tenant, 2026-12-12 (flyte 2.15.0), with a toy task: the same
step in a second run hit; a task class that checks its output file re-ran
after the file was deleted, and the run after that hit the re-run's result. A
task run directly and the same task as a workflow step don't share a key when
no input carries a hash.

### Piece 1: assets keyed on content

- [x] A Flyte type transformer for `Asset`, a subclass of Flyte's dataclass
      one, found through the MRO for every asset type. With a `cid`, the
      literal's `hash` covers the asset key, the CID and the declared fields.
      Declared fields stay in: a task copies `sample_id` onto its output, so a
      corrected one has to re-run it. `path`, extra keyvalues and `_owner`
      stay out.
- [x] An asset with no `cid` is a local file that was never stored, and can
      change under the same path. Its `File.hash` is set to the file's content
      CID, and the literal gets no `hash`, so a changed file misses.
- An optional asset (`R2 | None`) is a union literal, whose nested hash Flyte
  doesn't read (read in source). Its extras and path stay in the key: an edit
  there re-runs the task, which is safe.

### Piece 2: the version

- [x] `task_cache(__file__)`, set on `gatk_env` and `scrna_env`: Flyte's `auto`
      (the task function's body) under a salt of `CACHE_VERSION`, the domain's
      lock (the tools), the store root and the owner. Decided 2026-12-21, for
      simplicity, over hashing the task's folder, `assets/` and `utils/`: a
      shared helper change that alters results needs `CACHE_VERSION` bumped by
      hand. Not the image digest: every release would clear the cache.
- [x] Every workflow, `prepare_reference` and `preprocess_sample` included,
      says `cache="disable"`, since it queries.

### Piece 3: a hit whose file is gone

- [x] A cached result isn't checked. `StorageClient.download` falls back from
      an asset's path to its index row, then the public gateway, and raises an
      error naming the file when it's nowhere. Decided 2026-12-21, in place of
      a task class that checked every result.
- [x] `dispatch` and the MCP server start one task with Flyte's defaults, so
      it reuses its own stored result. Decided 2026-12-22, over always running
      it: a rerun doesn't restore a deleted result for a workflow, since Flyte
      keeps the two under separate entries (measured 2026-12-21, cause unknown).

### Piece 4: docs

- [x] How caching works in `docs/architecture/`, when a step re-runs and how
      to force one in the guides, the wiki's `flyte-caching`, and the
      `tasks-and-workflows` skill.

## Verification recipe: cached steps

A workflow run again runs only the steps whose inputs, own body or tools changed.

### Driving it

Submit `germline_short_variant_discovery` to the tenant from the checkout, with a reference and samples nothing else uses (seeding and cleanup as in [[bound-nested-fanout]]'s recipe). Read each action's `pb2.status.cache_status` and count the probe's index rows after each run.

- CACHE-REPEAT: the same samples again, from a script that imports more of the SDK first (`stargazer.notebooks.ui`, `stargazer.utils.publisher`). Passes when every tool step hits and no row is added. The extra imports are the point: they change the code bundle.
- CACHE-ADD: one more sample. Passes when only its steps and `joint_call_gvcfs` run.
- CACHE-NOTE: an extra keyvalue on a stored R1. Passes when every step hits.
- CACHE-NOPOD: during CACHE-REPEAT, list the run's pods. Passes when no tool step that hit has one.
- CACHE-GONE: delete one unpublished step's output, and change an input of the step after it. Passes when that step fails with the error naming the file, and the workflow succeeds once run with `overwrite_cache=True`.
- CACHE-CODE: change a task's body, then a comment in the domain's `env.py`. Passes when the first runs that task and the second runs nothing.

### Gotchas

- Import the SDK before `flyte.init_from_config`: `stargazer.server` initialises Flyte itself.
- A rebuilt BAM or VCF gets a new CID, so the steps after it run too.

### Evidence

2026-12-21, on the current key: CACHE-REPEAT, CACHE-NOPOD (from Union's action records) and CACHE-GONE passed; runs in PR 240. CACHE-ADD, CACHE-NOTE and CACHE-CODE weren't rerun.

2026-12-12, on the earlier key and result check, all passed; the run names and times are in PR 240. One repeat run had four hits that took 20 to 40 s each to come back, cause unknown.

Related: [[board]], [[cached-result-missing-companion]], [[flyte-caching]]
