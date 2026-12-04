---
title: stale-notebook-session
status: done
priority: normal
created: 2026-12-03
pr: 201
---

Crop GMM's pod stayed healthy after relaunch, but the open page posted its old Marimo server token. At 21:10:42 UTC on December 3, the pod logged a skew-protection rejection and returned 401 for `/api/kernel/instantiate`; the page displayed "failed to instantiate" and its terminal closed. The pod had zero restarts. Marimo's explicit rejection is JSON `{"error":"Invalid server token"}`.

The proxy marks only this API POST response with `X-Stargazer-Reload: true`, retaining the error status and body. An injected page script shows "Your notebook restarted" with a Reload notebook button. Reload requires a click so the user can copy visible work. Other authorization failures remain unchanged.

## Verification recipe: stale session recovery

### Sub-features

- `recognition`: only the explicit 401 skew response offers recovery.
- `prompt`: the page offers one reload prompt without reloading automatically.
- `recovery`: clicking Reload notebook loads the current page and reconnects.

### How to get to it (user POV)

Open a notebook in edit mode, then restart its server while leaving the tab open.

### Driving it

1. Run `pixi run pytest tests/unit/test_proxy.py tests/unit/test_dockerfile.py -q`. The original code fails the stale-token marker and injection tests; the fixed code passes. Missing tokens, ordinary auth errors and malformed JSON retain their status and body.
2. Build `docker buildx build --platform linux/arm64 -f runtime/Dockerfile -t stargazer:stale-notebook-session --load .` from the feature worktree.
3. Run a small notebook in the image on localhost through `launch-notebook.sh` and the real proxy. Open its page in the browser, restart the container with the tab open, and observe the prompt when Marimo rejects the old page's token. It must not reload automatically. Click Reload notebook; the editor must reconnect without the prompt.
4. Stop and remove the local verification container. No production notebook is restarted or modified.

### Gotchas

A running pod alone doesn't prove a browser's token is current. The mismatch is in Marimo's server token, not the platform login. The prompt needs the updated image loaded before the restart; an existing page running the old injection cannot gain the new script until reloaded.

## Review evidence

PR 201, commit `1d663e81`. Before implementation, the new unit cases reported `2 failed, 4 passed`: the missing stale-response marker and recovery script were the expected failures. Afterwards, focused proxy/image tests report `46 passed`; the full unit tier reports `348 passed, 82 deselected`. Ruff, docs compilation, all commit hooks and independent code review passed. The wiki's image/sandbox references were reread and remain accurate.

Measured in the browser on December 3 with the Linux ARM64 image and real `launch-notebook.sh` / pixi sandbox: the notebook first rendered its cell output. Restarting local container `sg-stale-session-check` left the old tab open. At 21:24:33 UTC the real Marimo server logged the invalid skew token and `/api/kernel/instantiate` returned 401. The page displayed its original failure plus one reload prompt despite several rejected requests. It did not reload automatically. Clicking Reload notebook restored the editor, a Reconnected notice and rendered "The notebook is connected" output. The verification container was stopped and removed; no hosted app was changed. The final source also built successfully as `stargazer:stale-notebook-session`.

## Outcome

Shipped in stargazer PR 201 (merge `762cbd1b`): the proxy marks Marimo's invalid-server-token 401 and the page offers a Reload notebook prompt. Verified by the unit tier and in the browser against a local container restart, as in Review evidence above. Nothing left.

Related: [[board]], [[notebook-ws-timeout]].
