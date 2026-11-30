# Agents in the Notebook

The notebook editor carries two coding agents, **Claude Code** and **OpenCode**, hosted and in the local image alike.

## Signing In

**Claude Code.** Run `claude setup-token` on your own machine and paste the token into your dashboard's settings. Every notebook you open after that is signed in.

**OpenCode with ChatGPT.** Open a workspace notebook in edit mode. Press ++ctrl+grave++ to open its terminal, run `opencode auth login --provider openai`, and choose **ChatGPT Pro/Plus (headless)**. Open the displayed link in your browser and enter the device code. Sign in once per workspace notebook. OpenCode saves refreshed credentials with that notebook.

**Other OpenCode providers.** To use one API key across notebooks, enter its OpenCode provider ID (for example, `openrouter`) and API key under **Settings → OpenCode** on your dashboard. Editors started after saving pick it up. To connect additional providers in one notebook, use `opencode auth login` in its terminal.

Locally, run `claude` in the terminal: it signs in for as long as the container runs.

## Starting a Session

Open the AI panel from the sidebar, switch to **Agents** and start a new Claude or OpenCode session. In an OpenCode session, use the model picker to select a model from your connected provider. The terminal and the agent are part of the editor, so a notebook opened to run has neither.

When you reopen the same workspace notebook, the panel can resume its previous session. In the terminal, use `opencode --continue` for the latest session, or `opencode session list` and `opencode --session <id>` to choose one. Workspace saves include the conversation. Built-in tutorials and local containers keep their history for the life of the pod or container.

## What the Agent Can Do

- **Work in the notebook's folder**, with the Stargazer SDK installed at `/stargazer`.
- **Edit the open notebook.** The changed cells show up in the editor, ready to run.
- **Add tools to the notebook's header**, the command-line tools a notebook needs ([Where Your Code Runs](where-your-code-runs.md#your-notebooks-header)).
- **Use Stargazer's own tools**, which list the tasks and workflows, run them, and find, upload and tag your files. They're the MCP server's tools; [Using the MCP Server](mcp-server.md) describes each one.
