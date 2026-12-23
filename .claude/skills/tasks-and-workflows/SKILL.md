---
name: tasks-and-workflows
description: "Write or change any Stargazer task or workflow: where it lives, its TaskEnvironment and image, assets as I/O, async composition with find() and asyncio.gather, docstrings and exports. Use when adding or changing anything in src/stargazer/tasks/ or src/stargazer/workflows/."
---

# Tasks and workflows

A task wraps one bioinformatics tool and does one thing. A workflow composes tasks into a pipeline, and in Flyte v2 it is itself a task, so the rules below hold for both. The Stargazer MCP server's `list_tasks` lists every task and workflow with its signature; read the closest existing one in `src/stargazer/tasks/` or `src/stargazer/workflows/` before writing another.

## Before writing

- The agent wiki (`.claude/context/`, the `wiki` skill) has the help text of the tools tasks wrap, the source of truth for their parameters (its `tool-help` and `gatk` pages), and the Flyte v2 SDK (its `flyte` page and the pages it links)
- Tests come first, with the `write-tests` skill

## Both

1. **Async, on a TaskEnvironment.** Every task and workflow is an `async def` decorated with a `TaskEnvironment` from its domain's `env.py` (`gatk_env` in `tasks/gatk/env.py`, `scrna_env` in `tasks/scrna/env.py`). Resources are set on the environment, shared by every task on it, not per task. The devbox node has ~7.75 GiB allocatable and a workflow's pods must fit together in ~6 GiB (the header of `devbox/setup.sh`).
2. **Caching.** A task is cached through its environment (`task_cache()` in the domain's `env.py`, keyed on its inputs' content and its own body), so a task says nothing about it. Bump `CACHE_VERSION` in `src/stargazer/caching.py` when a change to a shared helper alters results. A workflow queries, so it says `cache="disable"` on its own decorator.
3. **Assets for I/O.** Inputs and outputs are `Asset` subclasses from `src/stargazer/assets/`, every field with a default.
4. **Imports.** `import flyte` and `flyte.io`, never `flytekit`; `from stargazer.<module>`, never relative; no `TYPE_CHECKING` blocks. There is no `@workflow` decorator.
5. **Paths.** `pathlib.Path` throughout; `run` converts arguments to `str` at the subprocess boundary.
6. **Docstrings.** The module docstring opens with a `###` heading and ends with a `spec:` line (`docs/architecture/tasks.md` or `workflows.md`). The function docstring says what it does, its args and returns, and for a task the tool's reference URL.
7. **Exports.** Add it to `__all__` in `src/stargazer/tasks/__init__.py` or `src/stargazer/workflows/__init__.py`, which the MCP registry and the catalog read.

## Tasks

- **Where:** the domain subdirectory of `src/stargazer/tasks/` (`gatk/`, `general/`, `scrna/`), one file per tool. Related tasks can share a module (`bwa_index` and `bwa_mem`).
- **Name:** `{action}_{tool}` or the tool's own verb (`bwa_mem`, `sort_sam`, `haplotype_caller`).
- **Image:** the tool, and any package the core doesn't have, must be in the header of the environment's `env.py`: conda-forge and bioconda packages under `[tool.pixi.dependencies]`, PyPI ones under `dependencies`. If it isn't, add it, run `pixi run python cli/lock_envs.py`, and say so. A domain's packages import inside the task body, so importing the task never needs them.
- **Inputs:** check that the required ones are there first, with errors that say what to fix. Don't re-check what `fetch()`, `run()` and `store()` already raise on. A missing input is never made up for by doing another task's work: raise, naming the task that produces it.

```python
# src/stargazer/tasks/{domain}/{tool}.py
"""
### {Tool} task for Stargazer.

{What the tool does, in a sentence.}

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import {InputType}, {OutputType}
from stargazer.tasks.gatk.env import gatk_env  # or stargazer.tasks.scrna.env's scrna_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def {action}_{tool}(input_data: {InputType}) -> {OutputType}:
    """
    {What this task does}.

    Args:
        input_data: {Description of input}

    Returns:
        {Description of output}

    Reference:
        {URL to tool documentation}
    """
    input_path = await input_data.fetch()  # local path, companions beside it

    output_dir = temp_dir()
    output_path = output_dir / f"{input_data.sample_id}_{tool}.{ext}"
    await run(["{tool}", "-I", input_path, "-O", output_path], cwd=output_dir)

    return await {OutputType}.store(
        output_path,
        sample_id=input_data.sample_id,
        tool="{tool}",
        {input_key}_cid=input_data.cid,
    )
```

`store()` stores the file and sets `cid` and `path`; a task that returns an asset it never stored returns nothing anyone can fetch. `temp_dir()` makes a fresh directory per call, so samples fanned out in one process never write the same file.

## Workflows

- **Where:** one module per pipeline in `src/stargazer/workflows/`, named for the pipeline; related workflows can share a module.
- **Scalar inputs, asset outputs.** A workflow takes scalars (a build, sample IDs) and looks up its assets, so the MCP server and a test can run it by name. One `Type.find(**filters)` per input: the newest stored asset of that type matching every filter, raising when there's none (`required=False` returns `None`, for an optional input). `find_all()` returns every match; `assemble()` is for queries across types.
- **Composition.** `await` dependent steps in order; `asyncio.gather()` independent ones, never dependent ones. Bound the fan-out with an `asyncio.Semaphore` when the gathered tasks call tasks themselves: waiting parents hold the run's action slots. Break a long pipeline into sub-workflows.
- **Testing:** say which tier can run it end to end (a GATK workflow needs the devbox).

```python
# src/stargazer/workflows/{pipeline_name}.py
"""
### {Pipeline name}.

This workflow chains together:
1. {Step 1 description}
2. {Step 2 description}

spec: [docs/architecture/workflows.md](../architecture/workflows.md)
"""

import asyncio

from stargazer.assets import {InputType}, {OutputType}
from stargazer.tasks.gatk.env import gatk_env  # or stargazer.tasks.scrna.env's scrna_env
from stargazer.tasks import {task1}, {task2}


@gatk_env.task(cache="disable")
async def {pipeline_name}(build: str, sample_ids: list[str]) -> list[{OutputType}]:
    """
    {What the pipeline does}.

    Args:
        build: Reference genome build to look up the inputs for
        sample_ids: Samples to run, in parallel

    Returns:
        {Description of workflow outputs}
    """
    prepared = await {task1}(await {InputType}.find(build=build))
    return list(
        await asyncio.gather(*[{task2}(prepared, sample_id=s) for s in sample_ids])
    )
```

Run one from a script or a notebook: `flyte.with_runcontext(mode="local").run({pipeline_name}, build=..., sample_ids=[...])` in-process, or `flyte.run(...)` against the cluster `init_flyte()` (`stargazer.config`) points at. `.outputs()[0]` is the result.

## Report

Name the assets created or changed, any resource or image change, the parallelism, and decisions that need review.
