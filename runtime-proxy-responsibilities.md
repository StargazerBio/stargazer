---
title: Separate notebook runtime persistence and socket lifecycle
status: later
priority: normal
created: 2026-12-01
---

The standalone runtime proxy contains notebook persistence, authentication, agent processes, websocket handover and HTTP forwarding. Extract persistence and channel lifecycle into focused standalone runtime modules, keeping the runtime independent of the SDK. Before moving code, cover save/commit/finalize/abandon behavior, failed-manifest retries and cancellation during shutdown. Existing manifest-only tests do not cover that lifecycle.

Related: [[board]], [[audit-findings]]
