# MCP Server

Stargazer exposes its bioinformatics capabilities through a [Model Context Protocol](https://modelcontextprotocol.io/) server, consumed by Claude Code or OpenCode.

## Transport Modes

| Transport | Client | Use Case |
|-----------|--------|----------|
| **stdio** (default) | Claude Code, OpenCode | Local. The client spawns `stargazer` as a subprocess. |
| **Streamable HTTP** | Remote MCP clients, terminal Pi, the optional agent panel | Remote. `stargazer --http`. |

The same server implementation supports both transports, selected at startup by the `--http` flag. The `stargazer` command needs the `mcp` extra installed. Over stdio, stdout carries only JSON-RPC: the server's logging, Flyte's included, goes to stderr.

A notebook pod in edit mode runs the server over HTTP on loopback, Pi's configuration connects to it, and the optional agent-panel bridge adds it to every session ([Notebook Runtime → The Proxy](runtime.md#the-proxy)). Its runs go to the pod's backend, in a hosted pod the owner's own project.

## Tools

### Discovery

| Tool | Description | Inputs |
|------|-------------|--------|
| `list_tasks` | List available tasks and workflows with signatures | `category: str \| None` (filter by `"task"` or `"workflow"`) |

Returns a catalog of registered tasks with name, category, description, parameters, and output types.

### Execution

| Tool | Description | Inputs |
|------|-------------|--------|
| `run_task` | Execute a single task (ad-hoc) | `task_name: str, inputs: dict \| None` |
| `run_workflow` | Execute a named workflow (reproducible) | `workflow_name: str, inputs: dict` |

**`run_task`** is for experimentation — every parameter goes in `inputs` by name. A parameter whose type hint is an asset type takes a CID, which the server looks up in the user's index and specializes; a `list[Asset]` parameter takes a list of CIDs. A CID the index doesn't hold, or whose asset isn't the parameter's type, is refused naming the parameter, as is an input the task has no parameter for and a required one left out. Other parameters pass through as JSON values. A CID that is only public is stored first, with `upload_file` or `fetch_resource_bundle`.

**`run_workflow`** is for production — it passes scalar `inputs` straight through. Workflows handle their own assembly internally.

Tasks and workflows are not registered as individual MCP tools. The client discovers what's available via `list_tasks`, then invokes them through `run_task` or `run_workflow`.

### Storage

| Tool | Description | Inputs |
|------|-------------|--------|
| `query_files` | Find files by metadata | `keyvalues: dict[str, str]` |
| `upload_file` | Upload a file with metadata | `path: str, keyvalues: dict[str, str]` |
| `download_file` | Download a file by CID to the local cache | `cid: str` |
| `delete_file` | Delete a file's index row and stored bytes by CID | `cid: str` |
| `update_file` | Merge a metadata patch onto an existing file | `cid: str, keyvalues: dict[str, str]` |
| `publish_file` | Upload one of the user's stored files to the public tier, same CID | `cid: str` |

`upload_file` and `update_file` validate through `build_asset()` ([Types](types.md)): `keyvalues["asset"]` is required, underscore-prefixed keys are reserved, and a registered kind must parse to its declared fields (other keys become [extras](types.md)). `update_file` merges its patch onto the existing row (keys added or overwritten, none removed, CID untouched) so mis-tagged records can be fixed in place. `download_file` falls back to the public gateway for a CID not in the user's index. `publish_file` needs a Pinata key ([Configuration → The public tier](configuration.md#the-public-tier)).

### Bundles

| Tool | Description | Inputs |
|------|-------------|--------|
| `list_bundles` | List available resource bundles | (none) |
| `fetch_resource_bundle` | Download a predefined bundle into local storage | `bundle_name: str` |

`fetch_resource_bundle` registers a bundle's public files in the user's index ([Configuration → Resource Bundles](configuration.md#resource-bundles)).

### Issue reporting

`prepare_issue_report(title, body)` returns a local draft with a report ID and
MCP server package versions. These versions are labeled separately from the
notebook kernel, which can use a different environment. The agent supplies a
minimal reproduction, expected and actual behavior, and a sanitized traceback.
Preparation reads no notebook files, data or logs and makes no network request.
Known environment credential values are redacted; the caller remains responsible
for removing private data and identifiers from the supplied text.

`submit_issue_report(report_id, title, body)` publishes the authorized public
report to `StargazerBio/stargazer` through the hosted dashboard, as the same
GitHub App that publishes community notebooks. It uses the notebook project's
existing Union credential. The GitHub App key stays in the dashboard, whose
installation must cover the SDK repository with Issues write permission.
Local SDK clients can prepare drafts but cannot submit without a hosted dashboard
and its project credential. Submission does not upload notebooks or data.

The report ID and exact title/body are preserved on retries. The dashboard stores
a durable reservation before contacting GitHub, returns a recorded issue on a
successful retry, and refuses another submission when the outcome is unknown.
An unknown outcome requires checking existing issues for the report ID before
filing again; a new ID bypasses this protection.

## Resources

| Resource | URI | Description |
|----------|-----|-------------|
| Server configuration | `stargazer://config` | Whether a Pinata key is set, the store root, the index, the local directory, and task/workflow counts |

## Type Serialization

MCP tools accept and return JSON. Asset dataclasses serialize via `to_dict()`. Execution awaits Flyte without blocking other requests and restores remote outputs to their declared Python types. Task outputs are marshalled through `marshal_output` — single outputs are returned directly, multi-output tasks return `{"o0": ..., "o1": ...}`.

## Error Handling

A tool that raises returns an MCP error result, and the server keeps running. A bad call the caller can fix is refused with a `ToolError`, whose message reaches the client. `run_task` and `run_workflow` raise theirs directly: an unknown task or workflow names the available ones, and a `run_task` input that can't fill its parameter names the parameter. The storage and bundle tools pass on the refusals of the layers below them, which raise `ValueError` or `FileNotFoundError`: keyvalues `build_asset()` rejects (no `asset` key, a reserved key, a typed field that doesn't parse), a path with no file, a CID the index doesn't hold, no public tier or metadata over its limits on publish, an unknown bundle. `download_file` names a CID that neither the index nor the public gateway serves. Any other exception is a crash: it reaches the client as a bare "Error executing tool", its message and traceback kept in the server's log.
