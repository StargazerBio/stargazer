# Agents in the Notebook

**Claude Code is Stargazer’s primary supported agent.** Configure it once in dashboard settings to use it across your notebooks. **Pi** is also available in the terminal, with configuration and login kept separately for each notebook.

## Signing In

**Claude Code.** Run `claude setup-token` on your own machine and paste the token into your dashboard's settings. Every notebook you open after that is signed in using the same account.

**Pi.** To use your ChatGPT subscription, run `pi` in the terminal, enter `/login openai`, and choose **Sign in with ChatGPT**. Pi saves the login with that workspace notebook, so it survives reopening the notebook after its pod stops. See [Pi’s subscription login options](https://docs.pi.dev/latest/subscriptions).

For API-key authentication, use `/login` inside Pi, or supply [Pi’s documented environment variables](https://docs.pi.dev/latest/providers). Create a secret in your project and expose it through `main_env` in the notebook’s setup block, for example:

```python
import flyte
from stargazer.notebooks import notebook_env

main_env = notebook_env.clone_with(
    secrets=[flyte.Secret(key="my-provider-key", as_env_var="ANTHROPIC_API_KEY")],
)
```

Pi inherits those variables from the terminal environment. **Pi configuration and login are per notebook:** another notebook does not inherit that setup or sign-in. Saved state survives that notebook’s pod restarting, but it is not synchronized across notebooks. `/logout` removes the saved provider login from that notebook.

Locally, run `claude` in the terminal: it signs in for as long as the container runs.

## Starting a Session

The external Agents tab is hidden by default because its stock setup commands
expect separate ports that hosted notebooks do not expose. Use the notebook
terminal for agents; marimo’s regular AI chat remains available. Claude Code
and Pi are preconfigured to connect to the notebook’s Stargazer MCP server.

Agent conversations, settings and saved sign-ins are kept with each workspace notebook and are available when it is reopened.

Open the terminal with ++ctrl+grave++ and run `pi` or `claude`. Resume a Pi conversation with `pi --continue` for the latest session or `pi --resume` to choose one. The terminal is available in edit mode.

## What the Agent Can Do

- **Work in the notebook's folder**, with the Stargazer SDK installed at `/stargazer`.
- **Edit the open notebook.** The changed cells show up in the editor, ready to run.
- **Add tools to the notebook's header**, the command-line tools a notebook needs ([Where Your Code Runs](where-your-code-runs.md#your-notebooks-header)).
- **Use Stargazer's own tools**, which list the tasks and workflows, run them, and find, upload and tag your files. They're the MCP server's tools; [Using the MCP Server](mcp-server.md) describes each one.
