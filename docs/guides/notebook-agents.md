# Agents in the Notebook

The notebook editor carries two coding agents, **Claude Code** and **Pi**, hosted and in the local image alike.

## Signing In

**Claude Code.** Run `claude setup-token` on your own machine and paste the token into your dashboard's settings. Every notebook you open after that is signed in.

**Pi.** Paste an OpenAI API key into your dashboard’s Pi settings. Every notebook you open after that uses it. Other providers use [Pi’s documented environment variables](https://docs.pi.dev/latest/providers). Create a secret in your project and expose it through `main_env` in the notebook’s setup block, for example:

```python
import flyte
from stargazer.notebooks import notebook_env

main_env = notebook_env.clone_with(
    secrets=[flyte.Secret(key="my-provider-key", as_env_var="ANTHROPIC_API_KEY")],
)
```

Pi receives those variables in the agent panel and terminal. Provider login through `pi` and `/login` in the terminal lasts until the pod stops.

Locally, run `claude` in the terminal: it signs in for as long as the container runs.

## Starting a Session

Conversations in workspace notebooks are saved with the notebook and can be resumed after reopening it.

Open the AI panel from the sidebar, switch to **Agents** and start a new Claude or Pi session. The terminal and the agent are part of the editor, so a notebook opened to run has neither.

## What the Agent Can Do

- **Work in the notebook's folder**, with the Stargazer SDK installed at `/stargazer`.
- **Edit the open notebook.** The changed cells show up in the editor, ready to run.
- **Add tools to the notebook's header**, the command-line tools a notebook needs ([Where Your Code Runs](where-your-code-runs.md#your-notebooks-header)).
- **Use Stargazer's own tools**, which list the tasks and workflows, run them, and find, upload and tag your files. They're the MCP server's tools; [Using the MCP Server](mcp-server.md) describes each one.
