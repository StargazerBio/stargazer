---
title: scrna-numba-threads
status: done
pr: 218
priority: high
created: 2026-12-08
---

`qc_filter` fails on the Union tenant with `ValueError: The number of threads must be between 1 and 2` (run `utdgbq5p25sjcsmt772f` in `u-pryce`, from the community clustering notebook's "On the cluster"). `sc.pp.scrublet` builds a kNN graph through `pynndescent`, which calls `numba.set_num_threads(n_jobs)`; scanpy passes `settings.n_jobs`, whose default is a fixed 4, and numba's pool in that pod is 2 (the pod's CPU count). The pool is the machine's, the request is scanpy's constant, so any pod with fewer than 4 CPUs fails, and `sc.pp.neighbors` in `reduce_dimensions` goes through the same transformer. The tasks set `sc.settings.n_jobs = -1` (scanpy's "all available cores", which pynndescent skips `set_num_threads` for), so the thread count follows the pod instead of a constant.

Measured: traceback ends `pynndescent_.py", line 1098, in __init__: numba.set_num_threads(self.n_jobs)`; in the scrna image `scanpy.settings.n_jobs` is 4 and `--cpuset-cpus=0,1` gives affinity 2 and numba pool 2. The pod's own CPU count is inferred from the pool of 2 (the task requests no CPU).

## Verification recipe

1. Build the scrna image locally (`cli/docker_task_tests.py`'s `build_image(scrna_env.image)`).
2. On 2 CPUs, `docker run --platform linux/amd64 --cpuset-cpus=0,1 --entrypoint "" <image> python repro.py`, where `repro.py` runs `sc.pp.scrublet` on a random 6000 x 300 Poisson AnnData (smaller sets fall to brute force and never reach `set_num_threads`). Before: the ValueError. With `sc.settings.n_jobs = -1`: it completes. `sc.pp.neighbors` on 20000 x 30 behaves the same.
3. On Union: `flyte.run(qc_filter, adata=<raw s1d1 AnnData>)` from the checkout with `--config ~/.flyte/union.yaml`, `STARGAZER_API_KEY_SECRET=UNION_API_KEY`, project `u-pryce`, domain `development`. Before the fix it fails with the ValueError, after it succeeds.
4. Tear down: list running runs and apps in `u-pryce`.

## Outcome

Shipped in PR #218 (merge `ee7268dc`): `qc_filter` and `reduce_dimensions` set `sc.settings.n_jobs = -1`, so the thread count follows the pod. Verified on the Union tenant: the community clustering notebook's "On the cluster" run `u6lflfr9qjj8dn4nggsm` in `u-pryce`, submitted from a checkout at `ee7268dc`, passed `qc_filter` and ended SUCCEEDED in 7m35s (measured 2026-12-09). The README GIF in community-notebooks PR #25 was recorded from that run. Left: Scrublet's memory peak, ticket `scrublet-memory`.

Related: [[board]] [[scrublet-memory]]
