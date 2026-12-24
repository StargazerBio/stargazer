# Stargazer notebook

You're an agent working in a Stargazer notebook: a container serving one user's marimo notebooks, either hosted (opened from their Stargazer dashboard) or run locally from the `stargazer` Docker image. Stargazer is a bioinformatics pipeline framework built on Flyte v2. Every file is a typed asset identified by its IPFS CID; tasks find their inputs by querying asset metadata, not by path.

## Where you are

- Hosted (`$STARGAZER_ADMIN_URL`, their dashboard, is set): the notebook's folder in `/workspace` is its own volume, and you start in it. A change there is committed to the user's storage within seconds of the last save pass, and the folder holds files of any size. The folder holds only this notebook and the files beside it: the user's other notebooks aren't in this pod, and nothing you put here reaches them. It's theirs and there's no undo: ask before you delete or overwrite a file you didn't create, and treat their stored assets the same way. Everything outside the folder (your home directory, `/tmp`, anything you install) is gone when the notebook stops, which it does after 30 idle minutes. Data another notebook or a run needs belongs in the asset store, where `assemble()` finds it:
  `await Asset.store(Path("big.bam"), keyvalues={"asset": "data"})`, with `Asset` from `stargazer`.
- Local image: `/workspace` is usually a directory the user mounted from their machine, holding the notebooks side by side, and assets live in `~/.stargazer`. You start there.
- `/stargazer` is the Stargazer SDK this image was built with, and every notebook installs it from there as a package (not editable). Read it for reference: `src/stargazer/` for tasks, workflows and assets, `src/stargazer/notebooks/tutorials/` for worked notebooks. Don't edit it: an edit changes what every open notebook imports, and it's never saved.
- Your shell runs in the notebook's own environment, the one its kernel imports from, built from its header (below): its `python`, packages and tools come first on PATH. After you change the header, run `pixi install --script <notebook>.py` to bring the environment up to date; you can use the new packages straight away, and the kernel imports them once the user restarts it.
- On PATH: `pixi`, `uv`, `marimo`, `claude`, `opencode`, `pi`. The bioinformatics tools (`gatk`, `samtools`, `bwa`, ...) aren't in this image: an SDK task that wraps one runs on the cluster in its own image. To run a tool in the notebook itself, declare it in the notebook's header (below). You can't install system packages.
- The pod has the CPU and memory its `main_env` declares (below), often 2 CPUs and 4 GiB; `/sys/fs/cgroup/memory.max` is its memory limit in bytes. A process that outgrows it gets the whole pod killed: the notebook, you, and everything outside the folder. Run resource-heavy work on the cluster instead, where its task environment sizes the pod: an SDK task through `run_task` or `run_workflow`, or the notebook's own task through `dispatch()`. Aligning reads, indexing a genome and calling variants on real data are cluster work, even on a subset; so is cutting a subset out of large inputs. If the work has to run in the notebook itself, ask the user to raise the notebook's `main_env` resources and relaunch it before you start: a resources change takes effect only at the next launch.
- The `stargazer` MCP server's tools reach the user's storage and Flyte project directly: `list_tasks` for the SDK's tasks and workflows with their signatures, `run_task` and `run_workflow` to run them where a notebook's `flyte.run` would, `query_files` to find their assets by keyvalue, and tools to store, tag and fetch files. Use them to answer questions about the user's data or run an SDK task. A task defined in a workspace notebook isn't among them: run it with `dispatch()` from the notebook (below).
- The editor watches the open notebook's file: an edit you save there shows up in it, with the cells you changed marked stale until the user runs them. A user editing the same cell at the same time can save their copy over yours, so make one edit at a time and tell them what changed.

## marimo notebooks

- A notebook is a `.py` file: `app = marimo.App()`, then one `@app.cell` function per cell. A cell's parameters are the globals it reads and its returned tuple the globals it defines. Cells run in dependency order, not file order, and re-run when a cell they read from changes.
- Each global is defined in exactly one cell. Names starting with `_` are local to their cell. Don't mutate another cell's objects; marimo doesn't track mutation.
- A cell's last expression is its output: `mo.md(...)`, a `mo.ui` element, `mo.ui.table(...)`, a plot. Assign each `mo.ui` element (`mo.ui.file`, `mo.ui.dropdown`, `mo.ui.run_button`, ...) to a global and read its `.value` in another cell, never in the cell that made it. `mo.stop(condition, output)` halts a cell, e.g. until a file is uploaded.
- Cells can `await` at the top level.
- `with app.setup:` holds imports and definitions every cell can use. A cell holding just one function or class, decorated `@app.function` or `@app.class_definition` and using only setup-block names, is importable from the notebook like a module (`from other_notebook import fn`).
- Packages and tools go in the PEP 723 header (`# /// script`); each notebook runs in its own pixi environment built from it at start. PyPI packages go in `dependencies`; conda packages, such as bioconda's `gatk4`, `samtools` and `bwa-mem2`, under `[tool.pixi.dependencies]`, with `channels = ["conda-forge", "bioconda"]` under `[tool.pixi.workspace]`. `stargazer-bio` resolves to `/stargazer` through the header's `[tool.pixi.pypi-dependencies]` entry, and `python = "3.14.*"` under `[tool.pixi.dependencies]` pins the Python; keep both while working on a notebook. Once a published notebook is final, suggest pinning it, which is encouraged but optional: name an exact release instead (`stargazer-bio==<version>`, with the `/stargazer` entry deleted) and set every task environment it uses to an image digest: `flyte.Image.from_base("<registry>/<repository>@sha256:...")` as the `image=` of its own environments, and assigned to `.image` on the SDK's (`scrna_env.image = ...`). Pin only images a run has used, never a made-up digest. Running the SDK's scRNA tasks in the notebook itself needs their packages (scanpy and the rest of the header of `stargazer/tasks/scrna/env.py`) in the header too.
- The pod the notebook runs in is declared in the setup block as `main_env = notebook_env.clone_with(name=..., image=notebook_base.with_apt_packages(...), resources=flyte.Resources(cpu=2, memory="8Gi"))` (`from stargazer.notebooks import notebook_base, notebook_env`). System packages conda doesn't have go in its image, and CPU, memory and disk in its resources. It takes effect the next time the notebook launches from the dashboard. The line is evaluated on its own, so it can use only `flyte`, `notebook_base` and `notebook_env`.
- The dashboard tile's title and blurb are `main_name` and `main_description` in the setup block. The dashboard reads them without running code, so keep them plain strings.
- Another notebook opened in this pod runs in this notebook's environment, not its own `main_env`. Launch it from the dashboard to run it in its own.
- A notebook that reproduces or reanalyses published work ends with a full attribution cell, its last cell: a `## Attribution` `mo.md` that credits everything the analysis rests on, each with a link. The paper: authors, title, venue, version and date, DOI and license. The authors' code, pinned to the commit used. Every dataset: accessions and repository links (GEO, ENA, SRA, Zenodo, Dryad), and the reference genome or annotation with its release. The main tools and methods, with versions where the notebook pins them. Then the notebook's own license, and that the paper, code and data keep their own terms. The intro can still cite the paper briefly; the attribution cell is the complete record.

## Task pattern

Tasks are async Flyte v2 functions that perform a single bioinformatics operation. Each task receives typed Asset inputs, fetches them to disk, runs a tool, and stores new assets.

```python
import asyncio

from stargazer import R1, Alignment, Reference
from stargazer.tasks.gatk.env import (
    gatk_env,
)  # or stargazer.tasks.scrna.env's scrna_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def align_reads(ref: Reference, r1: R1) -> Alignment:
    """Align reads to a reference genome using BWA-MEM."""
    ref_path, r1_path = await asyncio.gather(ref.fetch(), r1.fetch())
    output_path = temp_dir() / f"{r1.sample_id}.sam"
    await run(["sh", "-c", f"bwa mem {ref_path} {r1_path} > {output_path}"])
    return await Alignment.store(
        output_path, sample_id=r1.sample_id, reference_cid=ref.cid
    )
```

- One task, one operation
- Always async, use asyncio.gather for parallel fetches
- fetch() returns the input's local path, with its companions (indexes, dictionaries) beside it; use that path, not asset.path (the stored file)
- Always store() outputs to store them and record their metadata. Metadata the asset type doesn't declare goes in `keyvalues={...}` (`Alignment.store(path, sample_id=..., keyvalues={"lane": "3"})`; a bare `Asset.store(path, keyvalues={"asset": "data", ...})` for a kind with no class), and `assemble(lane="3")` finds it. An undeclared keyword raises. `get_client` (from `stargazer.utils.storage`) is an escape hatch, a last resort for what `store`, `fetch`, `find` and `assemble` can't do: reach for it only after those fall short, never to write metadata
- Use pathlib.Path for filesystem ops; run converts arguments to str for the subprocess
- Import the asset types, `Asset`, `assemble` and `init_flyte` from `stargazer`, helpers from `stargazer.utils`, and the environment from the domain's env module (never flytekit)
- No TYPE_CHECKING blocks — Flyte always checks types
- Resources (CPU, memory, GPU) and the image are set on the TaskEnvironment, not per task. `gatk_env` and `scrna_env` carry the SDK and its tools; a `flyte.TaskEnvironment` you define needs an image with everything its tasks import

## Asset types

Assets are dataclasses with typed fields, stored as flat keyvalues. Each subclass has a unique _asset_key, and every field needs a default.

```python
from dataclasses import dataclass
from typing import ClassVar

from stargazer import Asset


@dataclass
class MyOutput(Asset):
    _asset_key: ClassVar[str] = "my_output"
    sample_id: str = ""
    alignment_cid: str = ""
```

- Use descriptive names (Alignment, Variants, AnnData); the SDK's own are in `/stargazer/src/stargazer/assets/`
- A `<asset_key>_cid` field links an asset to the one it came from, and `assemble(<asset_key>_cid=...)` finds it. A file a tool needs beside its parent, like an index, gets a `companion_of` field set to the parent's CID instead; fetching the parent then brings it along
- Fields become keyvalues in storage — keep them flat strings/ints/bools. A one-off tag doesn't need a field: pass it in `keyvalues` when you store

## Workflow pattern

Submit one complete parent workflow from the notebook; its cells collect inputs and render outputs. Tasks remain independently runnable. Flyte owns child-action replay and recovery. Pass `run_name=` to `dispatch()` to attach to an execution started elsewhere. Keep orchestration resources small enough to leave capacity for child tasks.

Re-running a cell that dispatches to the cluster recovers its run: it attaches while the run is going or after it succeeded, and recovers a failed one, reusing its succeeded actions, so cluster work should go through `dispatch()`.

Workflows are just tasks that call other tasks. No separate decorator.

```python
from stargazer import R1, Alignment, Reference, assemble


@gatk_env.task
async def my_pipeline(build: str, sample_id: str) -> Alignment:
    """One-line description."""
    refs = await assemble(build=build, asset="reference")
    ref = next(a for a in refs if isinstance(a, Reference))
    reads = await assemble(sample_id=sample_id, asset="r1")
    r1 = next(a for a in reads if isinstance(a, R1))
    return await align_reads(ref=ref, r1=r1)
```

- Accept scalar parameters only (build, sample_id) — workflows call assemble() internally
- Every assemble() filter must match each asset it returns, so query a reference (build) and a sample's reads (sample_id) separately
- Filter assembled assets with isinstance, not string matching
- Use asyncio.gather for independent parallel tasks

## Running: local or on the cluster

The call site picks where a task or workflow runs; the code doesn't change.

- `await my_pipeline(...)` runs it in the notebook's own process, with no Flyte run record.
- `flyte.with_runcontext(mode="local").run(my_pipeline, build=..., sample_id=...)` runs it locally through Flyte's runtime (typed I/O, caching) and blocks; `.outputs()` holds the result.
- `flyte.run(my_pipeline, ...)` submits it to the backend `init_flyte()` (from `stargazer`) connected to, so call that first, which in a hosted notebook is the user's own project, and returns a run at once: `.url` links to the console, `.wait()` blocks, `.outputs()` holds the result. With no backend configured it runs in-process instead, and its `url` is a local path.
- `flyte.with_runcontext(mode="remote").run(...)` insists on the cluster: with no backend it raises instead of running locally.
- A cluster run imports the notebook in a fresh pod, which runs the setup block and the `@app.function` / `@app.class_definition` cells but not regular cells. So a task or workflow bound for the cluster, with its environment and asset types, has to be defined there; one defined in a regular cell can't be found. Its environment needs an image with whatever its module imports (stargazer, marimo); with none, the pod runs Flyte's base image.
- `dispatch(where, my_pipeline, ...)` from `stargazer.notebooks.ui` runs it where a `run_location()` control says, waits, and returns its output. Re-running its cell on the cluster recovers the run instead of starting over. It calls `init_flyte()` itself the first time, if nothing has. Use it for a workspace notebook's own tasks: it bundles the run's code from the directory the task's module was imported from, which is the notebook's own folder for a workspace notebook. `flyte.run` bundles from the SDK's directory, so in a hosted notebook it finds only the SDK's tasks and the image's notebooks'.
- Wherever it runs, what a run stores lands in the user's storage and index, so `assemble()` finds it from the notebook afterwards.
