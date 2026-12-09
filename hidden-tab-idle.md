---
title: hidden-tab-idle
status: done
pr: 217
priority: normal
created: 2026-12-04
---

A notebook tab left open keeps its pod up for good. The page's socket shim (`runtime/sockets.html`) hands every socket to a new connection every 19 minutes, whether or not anyone is looking, and the platform counts an open websocket as a request in flight, so the "Keep running" timer (`notebook_idle_minutes`, 30 by default) never starts. Measured 2026-12-04: `nb-crop-gmm-edit` on the test account woke at 22:46 PST and stayed up about 19 hours. Its pod log shows nothing overnight but marimo session `s_blkz1h`'s `/ws` being handed over with `__sg_resume=0` every 19 minutes, and no `/api/usage` polls (marimo stops those while the tab is hidden).

A sleeping machine does the same in a different way, measured 2026-12-08 on the same app. The Mac's Power Nap and TCP keep-alive wake it for about 45 seconds every few minutes ("DarkWake" in `pmset -g log`). The sleep drops the page's connection, and on each wake marimo reconnects, which wakes the pod from zero. Each of the pod's `/ws` reconnects for session `s_y0f8jv` (19:15, 19:20, 19:24, 19:27, 19:39 and 19:43 UTC) landed within a minute of a dark wake, and its earlier wake-ups at 03:53 and 05:07 PST match dark wakes too. A silence rule alone can't catch this, because each reconnect's own traffic restarts the 30 silent minutes.

## Plan

The shim lets go of an unattended page: once the tab has been hidden and no frame has crossed any of its sockets, in either direction, for 30 minutes (the default Keep running), every routed socket closes its connection and tells the page it closed, with no reason, which marimo treats as retryable. While the page stays hidden, any socket the page opens (marimo's retries) stays CONNECTING and opens nothing. When the tab is shown again, those sockets open. With nothing connected, the pod's own Keep running timer starts. A page hidden for 30 minutes also opens no new socket whatever traffic came before, so the reconnect after a sleep waits for the tab to be shown.

What survives: in edit mode marimo keeps the session and kernel when its socket closes (no `--session-ttl`), so a pod still up reattaches on return. marimo's terminal kills its shell when its socket closes, so an idle terminal is lost along with the socket. A pod that scaled down starts fresh on return, as it does today once the tab is closed.

- [x] `runtime/sockets.html`: the idle let-go and the deferred opens
- [x] `runtime/sockets.html`: no new socket after 30 minutes hidden (the sleep case)
- [x] `runtime/proxy.py` docstring and `docs/architecture/runtime.md` (long-lived connections) say a hidden, silent page lets go
- [x] Verified on the tenant and locally (recipe below; evidence in the PR)

## Verification recipe

1. Build a debug image from the branch and launch the test account's notebook pod on it.
2. Open the notebook in the browser, check the pod log shows `/ws` handovers every 19 minutes while the tab is shown.
3. Hide the tab (another tab in front; the built-in browser pane keeps background tabs visible, so there set `Object.defineProperty(document, 'visibilityState', {get: () => 'hidden'})` and dispatch `visibilitychange`). After 30 minutes the log shows no further handovers and no reconnects; the app scales to zero a Keep running window later. marimo's package panel sends one `POST /api/packages/sandbox` when the let-go changes its connection state, so the window counts from that request.
4. Show the tab: the page reconnects, the pod wakes, and a cell runs.
5. The sleep case, locally: run the debug image with `docker run -d --platform linux/amd64 -p 8091:8080`, open `localhost:8091`, and hide the tab. On the hidden tab, move its clock forward 31 minutes (`const real = Date.now.bind(Date); Date.now = () => real() + 31*60*1000`), then `docker restart` the container to drop the connection. The container log shows no `/ws` while the tab stays hidden, where a visible tab reconnects within seconds. Showing the tab reconnects it.

## Outcome

Shipped in PR #217: the socket shim lets go of a page hidden and silent for 30 minutes, and a page hidden for 30 minutes opens no new socket, which covers a sleeping machine's dark wakes. Verified on the tenant (test account, `nb-diabetes-tb-lung-edit` on the debug image): after the let-go the pod reached `SCALED_TO_ZERO` about 30 minutes later, and showing the tab reconnected it and a cell ran. Locally, in that image, a hidden tab sent no `/ws` to a restarted container until it was shown. The shim logic was also checked in a Node harness with a fake clock. Nothing is left open.

Related: [[board]], [[notebook-scaledown-setting]], [[notebook-ws-timeout]].
