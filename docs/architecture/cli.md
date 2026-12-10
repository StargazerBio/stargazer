# CLI Interface

Stargazer does not ship a custom terminal UI. CLI users connect to the MCP server through Claude Code or OpenCode ([Using the MCP Server](../guides/mcp-server.md#connecting-a-client)); building a custom TUI would duplicate what those tools already provide with no domain-specific value.

## Flyte CLI

All Stargazer tasks and workflows are standard Flyte v2 entities and can be managed directly through the Flyte CLI without the MCP server: registering, running, and inspecting them, plus a local TUI (`flyte start tui`) for browsing and launching them interactively. See the [Flyte CLI reference](https://www.union.ai/docs/v2/flyte/api-reference/flyte-cli/) for the full command set.
