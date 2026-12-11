---
title: pinata-client-trim
status: done
priority: normal
created: 2026-12-10
pr: 228
---
`PinataClient` carried `tus_create`, `tus_patch`, `sign_upload`, `update_metadata` and `delete`, which only tests called: the MCP tools go through `StorageClient`'s own methods, and the publisher signs uploads on a tenant. Remove them, fold `upload()`'s two forwarders inline, and keep the pinata tier's cleanup and signing as test helpers. Found by the 2026-12-10 audit (group S-1).

## Outcome

Merged as #228 (b242c9a): the work changed course from the ticket, and `PinataClient` keeps `update_metadata`, `delete`, `sign_upload`, `tus_create` and `tus_patch` as the supported surface for users bringing their own Pinata key. Only the two private upload wrappers are folded inline, and the docstring and configuration architecture doc separate this direct CRUD from the publisher's hosted writes. Verified by 31 Pinata unit tests, 11 passing in the real-API tier and zero leftover probe records. Left: none.

Related: [[board]]
