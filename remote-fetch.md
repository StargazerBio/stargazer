---
title: remote-fetch
status: done
priority: normal
created: 2026-12-09
pr: 221
---

Every paper notebook in community-notebooks hand-writes the same download code: stream a public file, verify its pinned size and checksum, skip when a valid copy is already there, rename atomically, and keep `{url, bytes, sha256}` as provenance. diabetes-TB and cx3cr1 carry identical copies (`download_input`), SLE a weaker one with no verification, tepary an md5 variant with a custom User-Agent. Two of them also cap cells per library with the same order-invariant hash sample (`bounded_indices` / `capped_indices`). None of this is notebook-specific: any workflow that ingests public data needs it. So it moves into the SDK's storage layer, with core dependencies only, so it runs in every image.

## Plan

- [x] `stargazer/utils/fetch.py`: a `RemoteFile` dataclass (`url`, optional `size`, `sha256`, `md5`) and `async fetch_remote(file, directory, headers=None) -> Path`: aiohttp stream to a `.part`, verify whatever is pinned, atomic rename, skip when the destination already verifies, raise naming the URL and the mismatch; with no hash pinned it computes sha256. `RemoteFile.provenance()` (or the fetch's return) gives `{url, bytes, sha256}` for manifests. `geo_supplementary_url(accession, filename)` builds GEO's `.../geo/{samples,series}/<prefix>nnn/<acc>/suppl/<file>` URL for GSM and GSE accessions. HTTPS only.
- [x] `stargazer/utils/sampling.py`: `capped_sample(names, cap, seed) -> list[int]`: the hash sample both notebooks use (sha256 of `"{seed}:{name}"`, ties by name), order-invariant, rejects `cap < 1` and duplicate names, returns indices sorted by position. Standard library only.
- [x] Unit tests (unit tier): fetch against a local aiohttp test server (pinned match, mismatch raises and leaves nothing, skip-when-valid makes no request, md5, no-hash computes sha256), GEO URL shapes, sampling determinism and order invariance with literal expected indices.
- [x] Docs: the storage architecture doc names the helpers; reproduce-paper guidance points at them (outreach side, already done).

Store lookup stays `Asset.find(required=False, ...)`; no wrapper, since the parse-and-store step between fetch and store is domain-specific.

## Outcome

Merged as #221: `fetch_remote`, `RemoteFile`, `FetchedFile`, `geo_supplementary_url` and `capped_sample` in `stargazer.utils`. Verified by a real GEO fetch (download, pinned skip, wrong-pin refusal) and by the four trimmed community notebooks fetching through it on the tenant. Left: none; the notebooks raise their `stargazer-bio` floor once a release ships it.

Related: [[board]], [[region-subset]]
