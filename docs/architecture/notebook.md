# Notebooks

The marimo notebook is Stargazer's primary user surface. Researchers think in analyses — load data, run a pipeline, look at a plot — and the notebook gives them that while everything underneath stays reproducible: the tasks a notebook calls use the same typed SDK code as production, and where they run is a config concern. Cluster tasks use their environment’s image and lock; local tasks use the notebook’s resolved environment ([Where Your Code Runs](../guides/where-your-code-runs.md)). The data they read and write is in the [asset graph](../index.md#the-asset-graph), so a notebook names its data by what it is, not where it sits.

The SDK (`src/stargazer/`) is a first-class surface too: importing tasks and authoring workflows in an IDE is a fully supported way to work. Notebooks are simply the more approachable entry point. The SDK exists so notebooks are trustworthy; notebooks exist so the SDK gets used and grown, since they are where new analyses and tasks are first written.

What runs in a notebook's pod is covered in [Notebook Runtime](runtime.md).

## Execution Context

A notebook imports what it uses from `stargazer` directly: the `Asset` base, the asset types, `assemble()`, `fetch_bundle()` and `init_flyte()`. Flyte is initialized by `init_flyte()`: opened locally, it reads the Flyte config it finds (`~/.flyte/config.yaml` when the checkout has none of its own); in a hosted notebook it connects to the user's own project on the cluster the notebook runs on. `dispatch()` calls it on its first run when nothing has, so a notebook that runs its tasks through `dispatch()` never calls it; one that calls `flyte.run` directly calls it first. Whether a run goes to a cluster or stays in the notebook's own process is decided where it's started, never in the task: the same task runs either way. So one notebook spans an exploratory scratchpad (run on its own machine) to a production workflow interface (run on a cluster).

`stargazer.notebooks.ui` provides `run_location()`, a switch between *On this machine* (the default) and *On the cluster*, and `dispatch()`, which runs a task or workflow wherever the switch is set and returns its result. The Execution tutorial introduces both. They aren't in the package root, which never imports marimo.

A notebook submits one complete parent workflow and renders its outputs. Tasks remain independently runnable; Flyte owns child-action identity and replay after a task restart. Remote dispatch displays the run link before waiting and labels each run with a key of the task, its module's code and its inputs, and hosted submissions by notebook. Re-running a dispatching cell recovers the run under its key: it attaches while the run is going or after it succeeded, and recovers a failed one through Flyte’s native rerun/recovery API, reusing its succeeded actions. An explicit run name attaches to a run from elsewhere through Flyte’s run lookup, using the execution’s recorded inputs. A notebook started with `--run-name <run>` (`marimo export html <notebook> -- --run-name <run>`) does the same for every `dispatch()` without notebook code: `run_location()` offers only *On the cluster* and `dispatch()` takes the name from the CLI args, ignores the inputs it is given and refuses a run of another task, so a finished run renders headless without a new submission. Run identity and execution metadata remain in the Flyte backend. See [execution and attachment](../guides/where-your-code-runs.md).

*On this machine* runs a task, and every task it calls, in the notebook's kernel, so **the notebook's header lists what its local runs import and call**, an SDK task's packages and tools included. *On the cluster* runs each task in its environment's image, whatever the header holds. [Where Your Code Runs](../guides/where-your-code-runs.md) is the user's view.

A cluster can only run tasks its pods can import: the SDK's, and those a notebook declares as top-level functions (`@app.function`). A task defined in a regular cell runs only on the notebook's own machine.

## Notebook Types

| Type | Directory | Source of truth | Purpose |
|------|-----------|-----------------|---------|
| **Tutorials** | `tutorials/` | Image-baked | Seeded into each new Workspace; learn the building blocks, in order: Assets → Tasks → Workflows → Execution |
| **Templates** | `templates/` | Image-baked | Starting points for a new Workspace notebook (`blank`, `basic`) |
| **Community** | `<domain>/<slug>.py` | The `StargazerBio/community-notebooks` repo | Production pipelines, parameterized — bring your own data (e.g. the scRNA-seq and germline pipelines) |
| **Workspace** | — | The user's volumes | The user's own notebooks, persisted across sessions |

Tutorials and templates are baked into the image and pinned by its release: they teach and scaffold the SDK of the same version. Hosted, each new Workspace is seeded once with the tutorials, which are ordinary notebooks from then on, and a template seeds each new notebook. Community notebooks live in git, outside the image: a pipeline notebook is meant to be run repeatedly on new data, so it's added to a Workspace and run from there. Every notebook is a Workspace notebook; the asset explorer holds data only. A Workspace notebook is a folder of its own, a [volume](runtime.md#the-pod-contract) holding the notebook and any data or helper files kept beside it, so it can import its own helpers but not another notebook's. **Notebooks share data through assets, not files**: a volume takes one writer at a time and each notebook runs in a pod of its own, so a folder two open notebooks shared would have two writers.

A notebook is served in **Edit** (full marimo UI) or **Run** (a read-only app view), one at a time; either mode can dispatch locally or to a cluster.

## Promotion

Work flows from experimentation toward the SDK along two paths, both starting in a Workspace notebook and happening in the repo, not on the dashboard:

```mermaid
flowchart LR
    W[Workspace notebook] -->|promote task| T[src/stargazer/tasks/]
    W -->|graduate pipeline| P[(community-notebooks)]
    P -.->|open from GitHub| W
    T -->|PR| U[(upstream Stargazer)]
```

**Task promotion.** Author a task in a notebook cell with the proper conventions (`@gatk_env.task`, asset types, async). Promotion moves the function into the right `src/stargazer/tasks/` subdirectory with a test, and PR review adds the polish. From there it's ordinary SDK work ([Contributing](../guides/contributing.md)).

**Workflow graduation.** A notebook that proves out a reusable pipeline first has its tasks promoted, then the notebook itself, now a thin parameterized UI over SDK calls, is published to the community repo (see [Sharing Notebooks](#sharing-notebooks)). The scRNA-seq notebook there is the template.

**Copy to workspace.** The reverse: Open from GitHub, given a link to a community notebook at a commit, drops an editable copy into the Workspace that names exactly which version it came from. The original is untouched.

Once promoted, the next image release bakes a task into every notebook, where anyone can import it.

## Boundary rules

**The SDK never imports notebooks.** Notebooks import the SDK; production code never depends on a notebook, so notebook changes can't break tasks or workflows. Notebook-to-notebook reuse is allowed: a notebook can export importable definitions via `app.setup` + `@app.function`, as the Execution tutorial does with the Workflows tutorial's workflow.

**Notebooks in the image run the image's SDK.** Each notebook's header installs `stargazer-bio` from the image's `/stargazer` as a package, not editable, so a saved notebook can't change which SDK it runs, and its SDK tasks run on images built with that release on top ([Notebook Runtime → The Image](runtime.md#the-image)). Opened from a checkout with `pixi run marimo edit`, a notebook imports the checkout instead, editable, and images build from its source.

## Notebook Environment

A notebook runs in the Stargazer image unless it says otherwise. That image is kept lean: the SDK, marimo and the agents, with no bioinformatics tools. A notebook adds what it needs in one of two places:

- **Packages and tools** go in the notebook's PEP 723 header and install when it opens, with no image to rebuild, wherever it runs. Python packages from PyPI are its `dependencies`; conda packages, bioconda's command-line tools among them, are its `[tool.pixi.dependencies]`, with their channels in `[tool.pixi.workspace]`. marimo builds each notebook an environment of its own from its header with pixi, so a tool one notebook declares is on that notebook's path, and a run in its own process can use it.
- **System packages and the pod itself** go in the setup block as `main_env`, a `flyte.app.AppEnvironment` cloned from `notebook_env`. Its image holds what conda doesn't have (`notebook_base.with_apt_packages(...)` and the other `flyte.Image` layers); its resources size the pod. The image must be built on `notebook_base`, which carries the runtime the pod needs. It's the same API production tasks and apps use, and notebooks created from the templates start with one to edit.

Where the notebook runs decides which of these apply:

- **Hosted**, the pod runs `main_env`'s image, with the header's environment on top.
- **Locally**, `docker run` starts the Stargazer image as it is, and `main_env` isn't used. The header's packages and tools still install. The container doesn't run as root, so system packages can't be added.
- **On the cluster**, a run submitted from either one runs each task in its own `TaskEnvironment`'s image, whatever the notebook's image holds. A notebook's own tasks get an image built from its header ([Where Your Code Runs](../guides/where-your-code-runs.md#on-the-cluster)).

The setup block also declares the dashboard tile's `main_name` and `main_description` as plain strings, and the tile's gear edits the whole block while the notebook is stopped. A declared image is built at launch if needed and reused after; a change takes effect the next time the notebook launches, and an environment that can't evaluate or build fails the launch with the reason. Building an image needs the hosted deployment.

## Adding Notebooks

- **Workspace notebooks** are created from the dashboard (the blank or basic template in `notebooks/templates/`) and live in the user's own volumes, one per notebook, with no repo change.
- **Built-in notebooks** are a `.py` file (standard marimo format, importing only public `stargazer` APIs) under `src/stargazer/notebooks/tutorials/` or `templates/`. It ships in the next release's image. A tutorial declares its own tile like any notebook, and is seeded into each new Workspace; a template seeds new notebooks.
- **Community notebooks** are published to the community repo (below), with no release of Stargazer needed.

## Sharing Notebooks

Notebooks are code, so they're shared through git: the `StargazerBio/community-notebooks` repository holds the pipeline notebooks anyone can run, Stargazer's own included, one file per notebook, organized by topic as `<domain>/<slug>.py`.

- **A maintainer reviews every change.** `main` takes changes only through pull requests, each approved by a maintainer and passing the repo's CI, which checks its layout.
- **Publishing opens a pull request.** A workspace notebook's Publish, on the dashboard, proposes it under a name and domain the user picks, through Stargazer's GitHub App, crediting the user by name; no GitHub account is needed. Unpublish proposes deleting the notebook, or, while its publish PR is still open, closes that PR. Once merged, a notebook's history stays.
- **A published notebook syncs.** Once published, Publish becomes Sync, which brings the workspace and GitHub level: it pushes the workspace's changes to the notebook's pull request, or pulls changes made there, such as a maintainer's fix in review or a co-owner's edit, into the workspace. After the PR merges, Sync follows `main`, and the next change it pushes opens a new pull request. A notebook changed in both places asks which version to keep, and the other stays in its history.
- **Anyone can contribute through a fork.** Fork the repo, commit a notebook at `<domain>/<slug>.py`, and open a pull request into `main`. It's also how local work reaches the repo: edit and run the notebook in a clone of the fork, push, and open the PR. Open from GitHub, given a link to the file on the fork, brings that version into a hosted workspace.
- **Each notebook carries its metadata.** A `[tool.stargazer]` table in its script header, beside its dependencies, names who may publish updates to it from the dashboard. Its setup block declares its dashboard tile (`main_name`, `main_description`), as any notebook does, and imports only public `stargazer` APIs.
- **Authors are encouraged to pin a published notebook once it's final.** A pinned notebook's header names an exact SDK release, and its setup block sets the image of every task environment it uses, the SDK's included, to a digest, so its tasks run the same software whatever the platform has moved on to; floating-point results can still differ slightly between runs. Its kernel still installs from its header, so results come from tasks. [Where Your Code Runs](../guides/where-your-code-runs.md#pinning-a-published-notebook) has the steps.
- **A catalog is the curation.** `catalog.yaml` lists the featured notebooks, each at the commit its maintainers reviewed; the rest of the repo is there to browse and open.
- **Running one** is Open from GitHub with a link to the notebook at a commit.

## In-Notebook AI

Claude Code, OpenCode and Pi are available in marimo's terminal (Ctrl+`) in edit mode. Each works in the open notebook's folder, with a condensed context file (`runtime/notebook_agent.md`) as `AGENTS.md`, and the editor watches the notebook's file so agent edits show up in it. marimo's regular AI chat remains available. The Stargazer MCP server provides tools such as `list_tasks`, `run_task` and `query_files` for agents configured to use it.

Claude Code is the primary supported agent, with its dashboard-configured token shared across the user’s notebooks. Pi is available as `pi` in the notebook terminal; its sessions, configuration and logins belong to that notebook and are not shared across notebooks. Provider environment variables can be declared by the notebook. Pi reads the local Stargazer MCP connection from its user configuration.

The mechanics behind this page are in the docstrings of `src/stargazer/notebooks/__init__.py` (`main_env`) and `src/stargazer/notebooks/ui.py` (dispatch).
