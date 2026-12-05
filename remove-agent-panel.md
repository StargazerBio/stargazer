---
title: remove-agent-panel
status: doing
priority: normal
created: 2026-12-04
---

# Remove marimo's agent panel and its plumbing

marimo 0.26.1 marks `experimental.external_agents` deprecated ("prefer marimo pair") and its frontend defaults it to off, so `runtime/marimo.toml`'s `external_agents = false` only adds a deprecation warning. Agents in a notebook run in marimo's terminal. Everything that served the panel goes:

- [ ] the flag in `runtime/marimo.toml`
- [ ] the proxy's `/__sg__/agent/<name>` bridge, `AGENT_COMMANDS`, `_agent_env`, the MCP-server injection into panel sessions, and the panel redirect in `sockets.html` (the socket handover stays: marimo's own sockets use it)
- [ ] Claude Code's ACP adapter in the image; `claude` comes from `@anthropic-ai/claude-code` at the version the adapter shipped (2.1.312). OpenCode and Pi stay, for the terminal
- [ ] tests, `docs/architecture/runtime.md`, `docs/architecture/mcp-server.md`, the wiki
- [ ] verified in a locally built image: notebook opens, terminal has `claude`, `opencode`, `pi`

`StargazerBio/infra`'s `app/per_notebook.py` mentions the agent panel in a comment; that's left for the infra repo.

Related: [[board]] [[notebook-env-on-path]] [[marimo-sandbox]]
