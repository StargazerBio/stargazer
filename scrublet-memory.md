---
title: scrublet-memory
status: backlog
priority: normal
created: 2026-12-08
blocked_by:
  - scrna-numba-threads
---

`qc_filter` runs `sc.pp.scrublet` with scanpy's defaults, and on one demo sample (s1d1, 8,713 cells × 21,675 genes after `filter_genes`) it peaks at about 5.4 GiB, against 0.73 GiB for the same sample loaded and filtered without it (measured 2026-12-08, scanpy 1.13.0, `ru_maxrss` on macOS). Almost all of it is `mean_center=True`, which densifies the matrix:

| `sc.pp.scrublet(...)` | Peak MiB | Predicted doublets |
|---|---:|---:|
| defaults | 5,385 | 207 |
| `mean_center=False` | 2,060 | 231 |
| `sim_doublet_ratio=1.0` | 4,236 | 231 |
| `use_approx_neighbors=True` | 4,920 | 252 |

So "On this machine" in a hosted notebook pod (6 GiB limit, shared with marimo and the proxy) can't run the scRNA pipeline, and on the cluster `scrna_env`'s pods carry it with little headroom. The demo is small; real samples will be bigger.

On 2026-10-26 the hosted scRNA notebook ran both demo samples "On this machine" without an OOM (ticket `scrna-notebook-hosted-deps`), so either the pod's memory or scanpy's scrublet changed since: check that first.

Options, each changing results and so needing a decision: `mean_center=False` (the doublet calls shift, 207 → 231 here), running Scrublet on the HVG subset or a cell subsample, or making doublet detection its own task with its own resources. Whatever ships, compare the doublet calls against the current defaults on the demo samples and record the difference.

Found while fixing the community clustering notebook, which ran the whole pipeline in its pod on load and was OOM-killed on every open (branch `clustering-run-button` in community-notebooks).

Related: [[board]], [[scrna-clustering]], [[scrna-notebook-hosted-deps]]
