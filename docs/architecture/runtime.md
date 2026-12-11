# Notebook Runtime

What runs in a notebook pod: one image holding the SDK, marimo and the agents (Claude Code, OpenCode and Pi), with a small proxy in front of marimo. The same image runs everywhere a notebook does. Locally `docker run` starts it on the notebooks it ships with; on a cluster a pod manager launches it once per notebook, signed in, with the notebook's own volume mounted. Stargazer's own pod manager is the hosted dashboard, kept in the infra repository; anything that keeps to [the pod contract](#the-pod-contract) can launch it.

For what the notebooks themselves are, see [Notebooks](notebook.md). The launch, signal and save protocols are documented where they're implemented: the volume, saving and the `/__sg__/*` endpoints in `runtime/proxy.py`, the signal chain in `runtime/launch-notebook.sh`, the header fixes in `runtime/notebook_header.py`, the working directory and default `AGENTS.md` in `runtime/Dockerfile`, and instruction seeding in `runtime/launch-notebook.sh`.

## Agent Instructions

The image keeps abbreviated Stargazer instructions at `/workspace/AGENTS.md`.
After the notebook volume mounts, startup seeds `AGENTS.md` in the notebook’s
working directory and a `CLAUDE.md` that imports it. Broker mounts resolve
outside `/workspace`, so agents cannot rely on finding the image’s file by
walking parent directories. Existing instruction files and symlinks are left
untouched. Seeded files live with the notebook and are saved with its edits.

## The Image

`runtime/Dockerfile` builds it, from the repository root. It holds:

- **The SDK's source at `/stargazer`.** Notebooks don't run in the image's Python: each notebook's PEP 723 header installs `stargazer-bio` from `/stargazer` as a package, not editable, and marimo's pixi sandbox builds the notebook an environment from that header when it opens, conda packages and PyPI ones. So a notebook's kernel runs the image's release, the SDK's tasks on images built from their domains' headers with that release on top, and a notebook's own tasks on an image built from its header. The built-in notebooks are under `/stargazer/src/stargazer/notebooks/`.
- **pixi**, which builds those environments, newer than the pixi Flyte's image builder uses, since marimo needs its `install --script`.
- **A warm cache** at `/opt/pixi-cache` and `/opt/uv-cache`: the built-in notebooks' packages, each domain's packages and tools (in the `amd64` image), and the marimo layer marimo puts over the server. A notebook's environment is built from it where the notebook is opened, tutorials included, so it downloads only what its header adds. How the cache is built and kept matching is commented in `runtime/Dockerfile`.
- **The runtime venv**: `flyte` and its volume plugin `flyteplugins-union`, the launcher marimo (pinned, and put into every sandbox, so the kernel and the launcher are the same build), `pydantic-ai-slim` with the OpenAI and Anthropic providers for marimo's AI chat and completions, and the proxy's web packages.
- **No bioinformatics tools installed.** A task run on the cluster gets its tools from its own environment's image. A notebook that runs a tool in its own process, in a cell or in a task run on its own machine, declares it in its header ([Notebook Environment](notebook.md#notebook-environment)).
- **marimo's dark theme.** marimo's user config sets the dark theme and a stylesheet baked beside it that maps the dashboard's palette and fonts onto marimo's own theme variables, so a notebook looks like the rest of the product. marimo injects the stylesheet into the editor and the app alike; the proxy's pages are styled apart from it.
- **Claude Code and OpenCode**, pinned, for the notebook terminal, with `/workspace/AGENTS.md` telling them where they are and how Stargazer notebooks, tasks and runs work. OpenCode's config gives an MCP request an hour, since a run's tools answer when the run ends.
- **Pi**, pinned, in the notebook terminal. Its user configuration connects to the pod’s MCP server with an hour per request. It inherits provider variables declared by the notebook. Pi’s configuration and saved logins are per notebook, with no synchronization across notebooks.
- **The [MCP server](mcp-server.md)** in a venv of its own, built from the lock and installed from `/stargazer`, for terminal clients.

**Images build on native runners.** AMD64 and ARM64 build in parallel, with separate build caches, then publish together under the commit's tag. Separate Docker stages build the runtime environment, SDK environment and agent tools from the commit’s real manifests and source. Locked SDK dependencies install before its source is copied, so source edits reuse that dependency layer. Notebook caches are warmed from the complete SDK, then agent tools and runtime files are added. BuildKit caches package downloads when installation layers rebuild.

### Where a notebook's packages come from

A notebook's header is the only thing that says what it runs on. When it opens, its environment is built from that header, and each package comes from the nearest of three places:

1. **The release's SDK, in the image.** `stargazer-bio` is installed from `/stargazer`, so the SDK is never downloaded and always matches the image.
2. **The warm cache.** The packages the built-in notebooks list, and each domain's (GATK and its tools, scanpy) in the `amd64` image, are already on disk. Building an environment from them is a copy and a link, with nothing fetched.
3. **The network.** Anything else a header lists, including a package a user installs from marimo's interface, is fetched when the environment is built. marimo adds an installed package to the header, so it's fetched again whenever that notebook's environment is rebuilt, for example on a new pod.

No environment is prebuilt, tutorials included, because a header can change at any time: an environment kept for a header would serve only a notebook nobody has edited, at the one path it was built for. The cache holds packages, so a header that adds one package to a cached set still downloads only that one. A new domain's packages join the cache through its `env.py` header, and the notebooks themselves never grow the image.

**Run locally**, the image's entrypoint copies its notebooks into `/workspace` (a file already there is left alone, so a mounted directory keeps the user's edits) and opens the first tutorial in edit mode. Runs stay in the notebook's own process, with their records in SQLite. There's no sign-in, no volume and no store, so the proxy only forwards.

**Run on a cluster**, Flyte replaces the entrypoint with its own, which runs the launch command the pod manager gives it.

## Releases

Every merge to `main` that changes the image (`runtime/`, `src/`, `pyproject.toml` or `pixi.lock`) or how it is published (`.github/workflows/release.yml`) publishes it as `ghcr.io/stargazerbio/stargazer:<commit sha>`, the full 40-character SHA. A pod manager pins a commit: the package comes from that commit's source archive and the pods run that commit's image, so a dashboard and the pods it launches agree on the asset keyvalues, the index and this contract.

Stargazer is also released by calendar: the tag `v2026.10.28` is version `2026.10.28`, and a second release that day is `2026.10.28.1`. Merging a version bump to `main` tags it, publishes the package to PyPI as `stargazer-bio`, and tags that commit's image `v<version>` and `latest`. The image under a release tag is the one under its commit's SHA.

## The Launch

A pod starts as `launch-notebook.sh <mode> <path>`: `edit` or `run`, and the notebook's path in the pod. It starts the MCP server in edit mode over HTTP on a loopback port, with the pod's whole env so it can start runs in the owner's project, and hands over to the proxy on port 8080, whose startup mounts the notebook's volume. marimo starts in the background once the notebook's file exists, which for a workspace notebook is when the mount is up, however long the proxy first waits for the previous pod to let go. If the proxy exits before then, marimo is never started. Before it does, the launch pins Python in the notebook's header to the image's Python version when the header pins none, since pixi would otherwise install the newest Python, and copies a header's `[tool.uv.sources]` path for `stargazer-bio` to the table pixi reads, so a notebook saved with one runs the image's SDK. It installs the notebook's environment from the header for the terminal, which marimo's own install then finds done. marimo then starts in a sandbox on a loopback port, in the notebook's folder, watching the notebook's file in edit mode so an agent's edits reach the editor. The launch command must start with `exec` so the signal that stops the pod reaches the proxy and its last commit runs.

## The Proxy

`runtime/proxy.py` is the pod's public port. It imports no Stargazer code and runs in the runtime venv.

- **Auth.** With `SG_AUTH_ISSUER` set, every request must carry a token that issuer signed, for the owner or an admin, because an app's in-cluster address can skip the cluster's login. Without an issuer (locally, the devbox) every request goes through. The login's cookies and identity headers are stripped before a request reaches marimo, so notebook code never sees the visitor's credentials.
- **The volume.** With `SG_NOTEBOOK_MANIFEST`, the proxy's startup reads the notebook's manifest and mounts its volume at the notebook's folder before marimo starts. In edit mode it first claims the notebook by writing its pod name into the manifest as `holder`, and if another pod holds it, waits for that pod to let go (up to `SG_HOLDER_WAIT_SECONDS`), then forks the latest version and mounts the fork read-write. Every `SG_SAVE_INTERVAL_SECONDS` (30 by default, 0 for only at shutdown) it commits a new version if a file changed since the last commit, and writes the manifest to name it, keeping the holder. When the pod stops it finalizes the volume, which commits and unmounts, and writes the manifest once more without the holder; if nothing changed since the last commit it abandons the volume instead and still lets go of the holder, so a session that only looked at a notebook adds no version. A pod that dies without warning loses what changed since its last commit. In run mode it mounts a throwaway fork of the latest version read-write, since the launch's header fixes and marimo's session caches write beside the notebook. It never commits or writes the manifest, and its edits, the caches included, are thrown away when the pod stops. The proxy holds the mount because the process that mounts is the one that commits. Without a manifest nothing is mounted, and the notebook is a plain file, as locally.
- **The holder.** A pod can start while the previous pod of the same notebook is still shutting down, and that pod's last write names the newest version. So the manifest's `holder` says which pod has the notebook, and a new edit pod that finds another's name there polls the manifest every 2 seconds until it is gone, then forks the version the manifest names then. After `SG_HOLDER_WAIT_SECONDS` (360 by default) it takes over anyway and logs from whom. A holder with the pod's own name is an earlier container of the same pod that died, so it takes over at once. Run mode never waits.
- **A refused manifest write.** The manifest is written only if it is still the version the pod last read or wrote. If the dashboard or another pod wrote or deleted it since, the write is refused: the pod stops writing the manifest for the rest of its life, keeps committing so every version exists, logs each by locator, and the page shows a banner saying changes made there no longer save to the notebook.
- **Agent state.** `~/.claude`, `~/.claude.json` and `~/.pi` link to their counterparts in the workspace notebook’s folder. Claude stores its user-level MCP registrations and other configuration in `.claude.json`, outside its `.claude` directory. Sessions, provider sign-ins, refreshed credentials, settings and other files in those directories are saved with the notebook and restored in its next pod. Startup seeds image-provided configuration without replacing saved user settings. Pi’s state is private to that notebook; Claude Code’s dashboard token is supplied separately from a per-user project secret and works across the user’s notebooks.
- **Big files.** The volume holds any size a notebook writes, so there is no cap and no banner. Data worth sharing is still better stored as an asset.
- **The agents.** Agents run in marimo's own terminal, in edit mode. Claude Code's image-provided user config and Pi's and OpenCode's MCP configs connect terminal sessions to the local Stargazer server. The terminal inherits the pod's env, including `CLAUDE_CODE_OAUTH_TOKEN`: Claude Code signs in from it, and the pod manager sets it from the owner's secret when they have one. Nothing else of an agent's sign-in is kept, so OpenCode is signed in again in each pod. The terminal works in the notebook's environment, activated as marimo activates it for the kernel, so an agent there runs the Python, packages and tools the kernel imports, and an install it runs after editing the header updates that same environment.
- **Long-lived connections.** The platform cuts every request to the pod at its request timeout, and counts an open websocket as one request. Only the browser's connection to the proxy is cut, so the proxy keeps each socket's other end (marimo's socket) apart from the connection carrying it, and the same script hands each of the page's sockets over to a new connection every 19 minutes, inside the 20-minute timeout the pod contract asks for. The proxy moves the socket once it has every frame the page sent on the old connection, then closes the old one, so nothing is lost or reordered, and the editor's session and its terminal stay up while the page is in use. A page hidden for 30 minutes with no traffic on its sockets closes them, so the pod's idle timer can start, and a page hidden that long opens no new socket either, so a machine that sleeps and wakes briefly doesn't reconnect and wake a stopped pod. Once shown, the page opens them again. In edit mode marimo keeps the session while its socket is closed, so a page shown again before the pod stops picks up where it was; the terminal's shell ends with its socket. A connection the network drops still closes, as it did.
- **Starting.** Until marimo is up, a browser gets a self-refreshing page; `/__sg__/ready` says when marimo answers.
- **A restarted notebook.** When an open page carries the previous server's token, the page offers **Reload notebook**. Reloading is explicit so the user can copy visible unsaved work first. Other authentication failures retain their own errors.

## The Pod Contract

What a pod manager relies on from a commit's image and package, and what it gives each pod. A change to any of it lands in a commit and in the pod manager's pin bump together.

**The image and its command.** `ghcr.io/stargazerbio/stargazer:<commit sha>` (or a release tag), launched as `exec /usr/local/bin/launch-notebook.sh <mode> <path>` on port 8080, with a request timeout of at least 20 minutes: the page hands its sockets over every 19, so a shorter one cuts them first. Built-in notebooks are under `/stargazer/src/stargazer/notebooks/`, a workspace notebook at `/workspace/<slug>/<file>`, its own volume's mount.

**The environment.** All optional: unset, the pod runs as it does locally.

| Variable | What it does |
|---|---|
| `SG_OWNER_SUBJECT` | The owner's subject: who the gate lets in |
| `SG_ADMIN_SUBJECTS` | Comma-separated subjects the gate also lets in |
| `SG_AUTH_ISSUER` | The issuer whose signed token (`X-User-Token`) every request must carry; unset turns the gate off |
| `SG_NOTEBOOK_MANIFEST` | The URI of a workspace notebook's manifest; unset mounts no volume |
| `SG_SAVE_INTERVAL_SECONDS` | Seconds between commits of the notebook's volume; 0 saves only at shutdown |
| `SG_HOLDER_WAIT_SECONDS` | Seconds an edit pod waits for the previous pod to let go of the notebook before taking over; 360 by default |
| `STARGAZER_ADMIN_URL` | The pod manager's dashboard, where the MCP server submits issue reports |
| `STARGAZER_INDEX_URL`, `STARGAZER_STORE_ROOT`, `STARGAZER_OWNER` | The owner's asset index and store, for the notebook and the runs it starts ([Configuration](configuration.md#environment-variables)) |
| `AWS_ROLE_ARN`, `AWS_WEB_IDENTITY_TOKEN_FILE` | The cloud role the pod, and every client in it, acts as: on Union the owner's, which reaches their files and index and no one else's ([Configuration](configuration.md)) |
| `STARGAZER_API_KEY_SECRET` | The secret holding the project's API key, which every task environment then declares ([Configuration](configuration.md#environment-variables)) |
| `STARGAZER_NOTEBOOK_IMAGE` | The image the pod runs, which `notebook_base` builds a notebook's declared image on ([Notebooks](notebook.md#notebook-environment)) |

**A workspace notebook's manifest and volume.** A notebook is its own volume, since a volume takes one writer at a time and each notebook has a pod of its own, and one small object names its latest version: the manifest, at `<STARGAZER_WORKSPACE_ROOT>/users/<subject>/notebooks/<slug>.json`, holding the latest version's `locator`, the notebook's `file` name and that file's text as `source`, and, while an edit pod has the notebook, that pod's name as `holder`. The dashboard's tiles, download, publish and launch read the manifest and never mount a volume. A volume is named `vol-<subject>-<8 hex>`, in the workspace root's bucket, with its version metadata under `<root>/users/<subject>/volumes`, so each user's role can write only their own. The pod gets the manifest's URI as `SG_NOTEBOOK_MANIFEST` and the notebook at `/workspace/<slug>/<file>`: it mounts the volume at `/workspace/<slug>`, which must not exist beforehand, since the mount is a link made there. Startup seeds the agents' instructions inside that mounted folder.

Who writes when: a pod in edit mode claims the notebook by writing its name as `holder` before it mounts, writes the manifest after each commit with the holder kept, and writes it a last time without the holder when it stops (a run-mode pod mounts a throwaway fork and writes nothing, and its edits are discarded), and the dashboard only while no pod has it (to create, copy or edit the notebook's settings, which forks the latest version, writes and finalizes a new one, or to delete it). Every write is conditional on the ETag the writer last read or wrote (`If-None-Match: *` for a new notebook's), so a refused write means someone else wrote or deleted it, and the refused writer stops and says so. Its versions stay reachable by locator. Every version is kept.

**The asset keyvalues and the index** are the package's: a pod manager that lists or uploads assets does it through the same commit's `stargazer.utils` and `build_asset()`, so it accepts exactly what the SDK does ([Types](types.md)).

The MCP server can submit public SDK issue reports through the dashboard at
`STARGAZER_ADMIN_URL`, authenticating with the notebook project’s existing Union
API key. GitHub credentials stay in the dashboard; see [MCP issue reporting](mcp-server.md#issue-reporting).
