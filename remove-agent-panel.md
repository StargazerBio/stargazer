---
title: remove-agent-panel
status: done
priority: normal
created: 2026-12-04
pr: 211
---

# Remove marimo's agent panel and its plumbing

marimo 0.26.1 marks `experimental.external_agents` deprecated ("prefer marimo pair") and its frontend defaults it to off, so `runtime/marimo.toml`'s `external_agents = false` only adds a deprecation warning. Agents in a notebook run in marimo's terminal. Everything that served the panel goes:

- [x] the flag in `runtime/marimo.toml`
- [x] the proxy's `/__sg__/agent/<name>` bridge, `AGENT_COMMANDS`, `_agent_env`, the MCP-server injection into panel sessions, and the panel redirect in `sockets.html` (the socket handover stays: marimo's own sockets use it)
- [x] Claude Code's ACP adapter in the image; `claude` comes from `@anthropic-ai/claude-code` at the version the adapter shipped (2.1.312). OpenCode and Pi stay, for the terminal
- [x] tests, `docs/architecture/runtime.md`, `docs/architecture/mcp-server.md`, the wiki
- [x] verified in a locally built image: notebook opens, terminal has `claude`, `opencode`, `pi`

## Verification recipe

Build `runtime/Dockerfile` and `docker run -p 8080:8080` it. `docker logs` has no `external_agents` warning; `docker exec <c> sh -c 'claude --version; opencode --version; pi --version'` prints all three; `curl -s localhost:8080/ | grep -c __sg__/agent` is 0. In the browser the editor renders and the terminal (ctrl+`) runs `claude`. Evidence is in PR 211.

`StargazerBio/infra`'s `app/per_notebook.py` mentions the agent panel in a comment; that's left for the infra repo.

## Outcome

Shipped in PR 211: the `external_agents` setting, the proxy's agent bridge, the panel redirect in `sockets.html` and the ACP adapter are gone; `claude` is the `@anthropic-ai/claude-code` 2.1.312 binary. Verified in a locally built arm64 image rebased on notebook-env-on-path: unit tier passes, `claude mcp list` shows the Stargazer server connected, `claude` and `pi` run in the terminal, no `external_agents` warning. Not run: the amd64 build, and an authenticated agent session. Left: the agent-panel mention in a comment in `StargazerBio/infra`'s `app/per_notebook.py`.

Related: [[board]] [[notebook-env-on-path]] [[marimo-sandbox]]
