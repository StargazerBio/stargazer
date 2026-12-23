# MCP Server

Stargazer exposes its bioinformatics capabilities through a [Model Context Protocol](https://modelcontextprotocol.io/) server, consumed by Claude Code or OpenCode.

## Transport Modes

The server speaks **stdio** (the default: the client spawns `stargazer` as a subprocess) and **streamable HTTP** (`stargazer --http`), selected at startup. The `stargazer` command needs the `mcp` extra installed. Over stdio, stdout carries only JSON-RPC: the server's logging, Flyte's included, goes to stderr. Client setup is in [Using the MCP Server](../guides/mcp-server.md#connecting-a-client).

A notebook pod in edit mode runs the server over HTTP on loopback, and the terminal agents' configurations connect to it ([Notebook Runtime](runtime.md)). Its runs go to the pod's backend, in a hosted pod the owner's own project.

## Tools

Tasks and workflows are not registered as individual MCP tools. The client discovers them with `list_tasks`, then invokes them through `run_task` (ad-hoc: every parameter by name, asset parameters as CIDs the server looks up and specializes) or `run_workflow` (scalar inputs; workflows assemble their own assets). The storage tools (`query_files`, `upload_file`, `download_file`, `delete_file`, `update_file`, `publish_file`) and bundle tools (`list_bundles`, `fetch_resource_bundle`) work on the user's index. What each tool takes and how to call it is in [Using the MCP Server](../guides/mcp-server.md).

`upload_file` and `update_file` validate through `build_asset()` ([Types](types.md)): `keyvalues["asset"]` is required, underscore-prefixed keys are reserved, and a registered kind must parse to its declared fields (other keys become [extras](types.md)). `update_file` merges its patch onto the existing row (keys added or overwritten, none removed, CID untouched). `download_file` falls back to the public gateway for a CID not in the user's index. `publish_file` needs a Pinata key ([Configuration → The public tier](configuration.md#the-public-tier)). `fetch_resource_bundle` registers a bundle's public files in the user's index ([Configuration → Resource Bundles](configuration.md#resource-bundles)).

### Issue reporting

`prepare_issue_report(title, body)` returns a local draft with MCP server package versions. These versions are labeled separately from the notebook kernel, which can use a different environment. The agent supplies a minimal reproduction, expected and actual behavior, and a sanitized traceback. Preparation reads no notebook files, data or logs and makes no network request. Known environment credential values are redacted; the caller remains responsible for removing private data and identifiers from the supplied text.

`submit_issue_report(title, body)` publishes the report through the hosted dashboard, which holds the GitHub credential, and returns the issue's URL and number. Each call files a new issue, so when no response comes back, the report may have been filed: check the repository's issues before sending it again. Local SDK clients can prepare drafts but cannot submit without a hosted dashboard and its project credential. Submission does not upload notebooks or data.

## Resources

| Resource | URI | Description |
|----------|-----|-------------|
| Server configuration | `stargazer://config` | Whether a Pinata key is set, the store root, the index, the local directory, and task/workflow counts |

## Type Serialization

MCP tools accept and return JSON. Asset dataclasses serialize via `to_dict()`. Execution awaits Flyte without blocking other requests and restores remote outputs to their declared Python types. Task outputs are marshalled through `marshal_output` — single outputs are returned directly, multi-output tasks return `{"o0": ..., "o1": ...}`.

## Error Handling

A tool that raises returns an MCP error result, and the server keeps running. A bad call the caller can fix is refused with a `ToolError`, whose message reaches the client. `run_task` and `run_workflow` raise theirs directly: an unknown task or workflow names the available ones, and a `run_task` input that can't fill its parameter names the parameter. The storage and bundle tools pass on the refusals of the layers below them, which raise `ValueError` or `FileNotFoundError`: keyvalues `build_asset()` rejects (no `asset` key, a reserved key, a typed field that doesn't parse), a path with no file, a CID the index doesn't hold, no public tier or metadata over its limits on publish, an unknown bundle. `download_file` names a CID that neither the index nor the public gateway serves. Any other exception is a crash: it reaches the client as a bare "Error executing tool", its message and traceback kept in the server's log.
