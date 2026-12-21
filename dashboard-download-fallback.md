---
title: dashboard-download-fallback
status: backlog
priority: low
created: 2026-12-21
blocked_by:
  - data-aware-caching
---

The dashboard's download route (`app/assets.py` in infra) streams straight from the index row's location, so it fails when the stored file is gone even if the file was published. The SDK's `StorageClient.download` falls back to the public gateway in that case, once [[data-aware-caching]] ships. Do the same in the route, or say in the dashboard that the file is only public. Found by reading the code, not run.

Related: [[board]], [[data-aware-caching]]
