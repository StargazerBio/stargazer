---
title: Pi in notebook editors
status: doing
priority: normal
created: 2026-11-29
---

Replace OpenCode with Pi in the notebook image and agent panel. User requested
closing Stargazer PR 185 and implementing the simpler approach of PRs 182
and 183. The companion infra OpenCode PR 66 is closed too.

## Plan

- Ship pinned Pi and the existing pi-acp adapter; register Pi in marimo’s fixed agent registry
  and transport table. Pi’s native MCP configuration connects to
  the pod’s Stargazer server with the existing hour-long request allowance.
- Link Pi’s session directory and ACP index into the notebook volume once
  mounted, beside Claude’s sessions. No custom checkpoint or restore code.
- Add an OpenRouter API key to dashboard settings, as a project secret
  passed to notebook pods only when present, like Claude’s token. Other
  provider logins remain pod-local. Credentials stay outside the volume.
- Update runtime and infra docs and verify through the actual agent panel.

## Verification recipe: Pi notebook sessions

Pi sessions started in the panel or terminal survive a notebook pod restart.
Provider credentials arrive from project secrets, outside the notebook volume.

### Sub-features

- P1: Pi appears in marimo’s panel and completes a turn through ACP.
- P2: Model choice and transcript replay after a fresh process or pod.
- P3: Pi sees the Stargazer MCP tools.
- P4: Only the owner can set the provider key; a missing key never blocks launch.

### How to get to it (user POV)

Save an OpenRouter key in dashboard settings. Edit a notebook, open Agents,
and select Pi. Close and reopen the notebook to resume the conversation.

### Driving it

Run runtime and infra unit suites. Build the Linux notebook image. Use a
synthetic OpenAI-compatible provider to drive an ACP turn, switch models,
restart the agent and replay its session. Open the marimo Agents panel in
Chrome and inspect the Pi entry and model picker. Check Pi’s native MCP tool
listing. If reachable, deploy the debug image to the Union test account,
restart a workspace notebook and confirm its transcript and session ID
survive the volume commit. Stop all apps started by verification.

### Gotchas

The ACP adapter stores its session index separately under ~/.pi/pi-acp, so
both that index and ~/.pi/agent/sessions must link into the notebook volume.
Pi’s native MCP config is shipped because pi-acp does not forward ACP MCP
server declarations. Marimo’s fixed agent registry requires a build-time
Pi registration in its warmed frontend as well as its runtime copy.

Related: [[board]], [[notebook-claude-sessions]], [[claude-token-secret]], [[agent-mcp]]

## Evidence so far

- New runtime provider-key test failed first with KeyError OPENROUTER_API_KEY.
- New infra tests failed first on absent pi_key launch input, absent pod
  argument, and accepting a visitor’s key. After implementation: runtime
  unit tier 315 passed; infra unit tier 476 passed.
- Pi 1.7.0 with pi-acp 0.0.35 opened an ACP session and returned both models
  and modes in marimo’s supported shape.
- Independent code review approved both diffs after correcting the full Pi
  frontend registration rather than only its menu label.
