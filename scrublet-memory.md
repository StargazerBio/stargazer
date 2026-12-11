---
title: scrublet-memory
status: done
pr: 224
priority: normal
created: 2026-12-08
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

## Findings 2026-12-09

The first check is done: nothing regressed. The pipeline was always within about a gigabyte of the pod's limit, and the pod now holds more besides the pipeline.

- **Pod limit unchanged (measured):** `NOTEBOOK_RESOURCES` is `memory=("2Gi", "6Gi")` since `cb1a5851` (2026-10-21), and infra's `app/per_notebook.py` applies it to both notebooks, since neither declares a `main_env`.
- **Scrublet unchanged (measured):** the 10-26 notebook (`90ea16bf`, `stargazer[bio]`) resolved scanpy 1.12.4 and today's resolves 1.13.0. Their `_scrublet/` defaults are identical (`mean_center=True`). s1d1's Scrublet peak is 5,550 MiB on 1.12.4 and 5,129 MiB on 1.13.0 (macOS `ru_maxrss`).
- **Not parallelism (measured):** today's `clustering_pipeline` uses `flyte.map.aio`, which runs items one at a time in local mode (`flyte/_map.py`, "run every task sequentially"). The 10-26 notebook gathered one local run per sample, so its two `qc_filter` calls overlapped. That was the heavier of the two.
- **Whole pipeline, both samples, Linux container with a cgroup limit (measured, arm64 `python:3.14-slim`):**

  | Stack | 6 GiB | 4.5 GiB | 4 GiB |
  |---|---|---|---|
  | Today | 4,960 MiB peak | passes | OOM |
  | 10-26, concurrent | 4,706 MiB peak | OOM | OOM |

- **What the pod carries now that it didn't on 10-26 (inferred, not measured in a real pod):**
  - The workspace volume's memory-backed staging `emptyDir`, up to 2 GiB. The plugin notes that tmpfs counts against the container's memory limit.
  - The volume mount.
  - The notebook terminal and agent processes.

  Any of these on top of a ~5 GiB pipeline plus marimo and the proxy can cross 6 GiB.

**Options measured through today's workflow** (both samples, 6 GiB container):

| Option | cgroup peak | s1d1 / s1d3 doublets | Cells kept |
|---|---:|---|---|
| Defaults | 4,500 to 5,000 MiB | 207 / 6 | 6,307 / 7,157 |
| `mean_center=False` | 2,613 MiB | 232 / 6 | 6,288 / 7,157 |
| Scrublet on 2,000 HVGs (seurat flavor) | 3,269 MiB | 0 / 1 | 6,504 / 7,162 |

- `mean_center=False` is the only option measured with real headroom.
- The HVG variant collapses the doublet calls and would need its own design.
- Doublet detection as its own task, or the cluster, moves the peak out of the notebook pod without lowering it.

Side finding: scanpy 1.12.4 with pynndescent 0.8.0 fails in `neighbors` (`'csr_array' object has no attribute 'getnnz'`). It doesn't affect today's resolution.

## Verification recipe

`qc_filter` on the scRNA demo samples s1d1 and s1d3 (the `*_raw.h5ad` bundle files).

- **Peak memory:** run `qc_filter`'s body in the `stargazer-scrna` image with `docker run --platform linux/amd64 --memory 6g`, one container per sample, and read `/sys/fs/cgroup/memory.peak` at the end. Passes: under ~3.4 GiB per sample (`main`: ~4.5 GiB for s1d1).
- **Results:** count `predicted_doublet` from a spy around `sc.pp.scrublet`, and `n_obs` from the output. Passes: s1d1 232 doublets and 6,288 cells; s1d3 6 doublets and 7,157 cells.
- **Union:** `flyte.run(mode="remote")` of `qc_filter` on each sample from the branch's checkout, as the test account in `u-pryce`/`development`. Passes: SUCCEEDED, with the same `n_obs` as the container runs. Then list `get run --in-phase running` and confirm none of yours is left.

## Outcome

Merged as #224 (b14bd3d): `qc_filter` runs Scrublet with `mean_center=False`, which moves s1d1's calls from 207 to 232 doublets (6,307 to 6,288 cells kept) and leaves s1d3 unchanged. Verified by cgroup peaks in the `stargazer-scrna` image (s1d1 about 3.3 GiB against 4.5 GiB on `main`) and by `qc_filter` SUCCEEDED on both samples on the tenant with the same cell counts. Left: a whole-pipeline "On this machine" run in a real hosted pod, which also carries the workspace's staging volume, the terminal and the agents, hasn't been driven.

Related: [[board]], [[scrna-clustering]], [[scrna-notebook-hosted-deps]]
