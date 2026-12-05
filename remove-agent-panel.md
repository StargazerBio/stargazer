---
title: remove-agent-panel
status: review
priority: normal
created: 2026-12-04
blocked_by:
  - notebook-env-on-path
pr: 211
---

# Remove marimo's agent panel and its plumbing

marimo 0.26.1 marks `experimental.external_agents` deprecated ("prefer marimo pair") and its frontend defaults it to off, so `runtime/marimo.toml`'s `external_agents = false` only adds a deprecation warning. Agents in a notebook run in marimo's terminal. Everything that served the panel goes:

- [x] the flag in `runtime/marimo.toml`
- [x] the proxy's `/__sg__/agent/<name>` bridge, `AGENT_COMMANDS`, `_agent_env`, the MCP-server injection into panel sessions, and the panel redirect in `sockets.html` (the socket handover stays: marimo's own sockets use it)
- [x] Claude Code's ACP adapter in the image; `claude` comes from `@anthropic-ai/claude-code` at the version the adapter shipped (2.1.312). OpenCode and Pi stay, for the terminal
- [x] tests, `docs/architecture/runtime.md`, `docs/architecture/mcp-server.md`, the wiki
- [x] verified in a locally built image: notebook opens, terminal has `claude`, `opencode`, `pi`

Its PR conflicts with notebook-env-on-path's in one bullet of `docs/architecture/runtime.md`, so it merges second and is rebased first.

## Verification recipe

Build `runtime/Dockerfile` and `docker run -p 8080:8080` it. `docker logs` has no `external_agents` warning; `docker exec <c> sh -c 'claude --version; opencode --version; pi --version'` prints all three; `curl -s localhost:8080/ | grep -c __sg__/agent` is 0. In the browser the editor renders and the terminal (ctrl+`) runs `claude`. Evidence is in PR 211.

`StargazerBio/infra`'s `app/per_notebook.py` mentions the agent panel in a comment; that's left for the infra repo.

Related: [[board]] [[notebook-env-on-path]] [[marimo-sandbox]]
