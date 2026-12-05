---
title: hidden-tab-idle
status: doing
priority: normal
created: 2026-12-04
---

A notebook tab left open keeps its pod up for good. The page's socket shim (`runtime/sockets.html`) hands every socket to a new connection every 19 minutes, whether or not anyone is looking, and the platform counts an open websocket as a request in flight, so the "Keep running" timer (`notebook_idle_minutes`, 30 by default) never starts. Measured 2026-12-04: `nb-crop-gmm-edit` on the test account woke at 22:46 PST and stayed up about 19 hours. Its pod log shows nothing overnight but marimo session `s_blkz1h`'s `/ws` being handed over with `__sg_resume=0` every 19 minutes, and no `/api/usage` polls (marimo stops those while the tab is hidden).

## Plan

The shim lets go of an unattended page: once the tab has been hidden and no frame has crossed any of its sockets, in either direction, for 30 minutes (the default Keep running), every routed socket closes its connection and tells the page it closed, with no reason, which marimo treats as retryable. While the page stays hidden, any socket the page opens (marimo's retries) stays CONNECTING and opens nothing. When the tab is shown again, those sockets open. With nothing connected, the pod's own Keep running timer starts.

What survives: in edit mode marimo keeps the session and kernel when its socket closes (no `--session-ttl`), so a pod still up reattaches on return. marimo's terminal kills its shell when its socket closes, so an idle terminal is lost along with the socket. A pod that scaled down starts fresh on return, as it does today once the tab is closed.

- [ ] `runtime/sockets.html`: the idle let-go and the deferred opens
- [ ] `runtime/proxy.py` docstring and `docs/architecture/runtime.md` (long-lived connections) say a hidden, silent page lets go
- [ ] Verified on the tenant (recipe below)

## Verification recipe

1. Build a debug image from the branch and launch the test account's notebook pod on it.
2. Open the notebook in the browser, check the pod log shows `/ws` handovers every 19 minutes while the tab is shown.
3. Hide the tab (another tab in front). After 30 minutes the log shows no further handovers and no reconnects; the app scales to zero a Keep running window later.
4. Show the tab: the page reconnects, the pod wakes, and a cell runs.

Related: [[board]], [[notebook-scaledown-setting]], [[notebook-ws-timeout]].
