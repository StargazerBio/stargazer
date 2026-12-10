---
title: pinata-client-trim
status: review
priority: normal
created: 2026-12-10
pr: 228
---
`PinataClient` carried `tus_create`, `tus_patch`, `sign_upload`, `update_metadata` and `delete`, which only tests called: the MCP tools go through `StorageClient`'s own methods, and the publisher signs uploads on a tenant. Remove them, fold `upload()`'s two forwarders inline, and keep the pinata tier's cleanup and signing as test helpers. Found by the 2026-12-10 audit (group S-1).

Related: [[board]]
