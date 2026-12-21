# Writing a Task

Adding a bioinformatics task to the SDK, from its output type to its test.

## 1. Define the Asset Type (if needed)

If your task produces a new kind of output, add an asset subclass to the matching module in `src/stargazer/assets/`:

```python
from dataclasses import dataclass
from typing import ClassVar

from stargazer.assets.asset import Asset


@dataclass
class MyOutput(Asset):
    """What the file is, in one line."""

    _asset_key: ClassVar[str] = "my_output"
    sample_id: str = ""
    alignment_cid: str = ""
```

The `_asset_key` must be unique, and every field needs a default: the base class's fields have them, and older records may lack a newer field. The class registers itself via `__init_subclass__` when its module is imported, so import it in `src/stargazer/assets/__init__.py` and add it to `__all__`, then do the same in the package root, `src/stargazer/__init__.py`, where notebooks import it from. A `<asset_key>_cid` field such as `alignment_cid` records which asset this one came from, and `assemble(alignment_cid=...)` finds it. If instead a tool needs this file beside its parent, as an index sits beside its BAM, give it a `companion_of: str = ""` field and set it to the parent's CID: fetching the parent then brings this file along.

## 2. Create the Task Module

Add a file to the domain subdirectory of `src/stargazer/tasks/` (`gatk/`, `general/`, `scrna/`), named after the tool (e.g., `my_tool.py`):

```python
"""
### my_tool task for Stargazer.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import asyncio

from stargazer.assets import Alignment, MyOutput, Reference
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def my_tool(ref: Reference, alignment: Alignment) -> MyOutput:
    """One-line description of what this task does."""
    ref_path, bam_path = await asyncio.gather(ref.fetch(), alignment.fetch())

    output_dir = temp_dir()
    output_path = output_dir / f"{alignment.sample_id}_my_tool.txt"
    await run(["my_tool", "-R", ref_path, "-I", bam_path, "-O", output_path])

    return await MyOutput.store(
        output_path, sample_id=alignment.sample_id, alignment_cid=alignment.cid
    )
```

An extra key the asset type doesn't declare, such as a `lane`, goes in `keyvalues`; `assemble(lane="3")` then finds the output:

```python
    return await MyOutput.store(
        output_path,
        sample_id=alignment.sample_id,
        keyvalues={"lane": "3"},
    )
```

## 3. Key Rules

- **One task, one operation** — don't combine multiple tool calls unless there's a good reason, e.g. piping between tools where the intermediate would have little long-term value for re-analysis
- **Always `fetch()` inputs** — it returns the local path, with companions (indexes, dictionaries) in the same directory
- **Always `store()` outputs** to store them and record their metadata. A key the asset type doesn't declare goes in `keyvalues={...}`, since an undeclared keyword raises. The storage client (`get_client()`) is a last resort for what `store`, `fetch` and `assemble` can't do
- **Use `asyncio.gather`** to fetch multiple inputs in parallel
- **Write outputs under `temp_dir()`** — a fresh directory per call, so two tasks never write the same file
- **Pick the environment whose image carries the tool** — `gatk_env` in `src/stargazer/tasks/gatk/env.py` or `scrna_env` in `src/stargazer/tasks/scrna/env.py`, where resources are set too. A new tool goes in that file's header, then `pixi run python cli/lock_envs.py` relocks it (see [Configuration → Container Images](../architecture/configuration.md#container-images))
- **Import a domain's packages inside the task body** — `import scanpy as sc` in the function, not at the top of the file, so importing the task needs only the core
- **Return stored assets** — the environment caches each task, keyed on its inputs' content and its own body. If you change a helper it calls in a way that alters results, bump `CACHE_VERSION` in `src/stargazer/caching.py`. How to run a step again is in [Writing a Workflow](writing-a-workflow.md#5-when-a-step-runs-again)
- **Use `pathlib.Path`** for all filesystem operations; `run` converts its arguments to `str` for the subprocess

## 4. Register in the MCP Server

The MCP registry and the [Catalog](../reference/catalog.md) list the tasks `stargazer.tasks` exports. Import your task in `src/stargazer/tasks/__init__.py` and add it to `__all__`.

## 5. Test

Write its tests in `tests/tasks/<domain>/` and run them in the task's own image, where the tool is installed:

```bash
pixi run python cli/docker_task_tests.py tests/tasks/gatk/test_my_tool.py
```

Build inputs from the fixture files; each test runs against its own empty store, so the task's outputs land there. Assert on the output's fields and file, not just its type. The patterns are in [the `write-tests` skill](https://github.com/StargazerBio/stargazer/blob/main/.claude/skills/write-tests/SKILL.md).
