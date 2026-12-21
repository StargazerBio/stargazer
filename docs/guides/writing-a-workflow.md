# Writing a Workflow

This guide walks through composing tasks into an end-to-end workflow.

## 1. Create the Workflow Module

Add a file in `src/stargazer/workflows/` named after the analysis type:

```python
"""
### My pipeline: align one sample and call its variants.

spec: [docs/architecture/workflows.md](../architecture/workflows.md)
"""

from stargazer.assets import R1, R2, Reference, Variants
from stargazer.tasks.gatk.env import gatk_env
from stargazer.tasks import bwa_mem2_mem, haplotype_caller, mark_duplicates, sort_sam


@gatk_env.task(cache="disable")
async def my_pipeline(build: str, sample_id: str) -> Variants:
    """One-line description of the pipeline."""
    ref = await Reference.find(build=build)
    r1 = await R1.find(sample_id=sample_id)
    r2 = await R2.find(sample_id=sample_id, required=False)

    alignment = await bwa_mem2_mem(ref=ref, r1=r1, r2=r2)
    alignment = await sort_sam(alignment=alignment)
    alignment = await mark_duplicates(alignment=alignment)
    return await haplotype_caller(alignment=alignment, ref=ref)
```

The reference needs its indexes before it can be aligned against; `prepare_reference` in `gatk_data_preprocessing.py` builds them, and `germline_short_variant_discovery` shows the whole pipeline with a per-sample fan-out.

## 2. Key Rules

- **Accept scalar parameters only** — workflows look up their own inputs, this keeps the workflow interface flexible for the MCP server while allowing you to create a strong contract with respect to the types *between* tasks
- **One `find()` per input** — `Reference.find(build=...)` returns the newest stored `Reference` matching every filter and raises when there's none; `required=False` returns `None` instead, for an optional input like `R2`. `find_all()` returns every match, newest first, and `assemble()` queries across types
- **Use `asyncio.gather`** for independent tasks that can run in parallel, such as one branch per sample
- **Bound a fan-out of tasks that call tasks** — a run has a limited number of actions going at once (10 on Stargazer's hosted workspaces), and a task keeps its place while it waits for the tasks it called. Start too many at once and they take every place, so none of their own tasks can start and the run never finishes. Hold an `asyncio.Semaphore` around each call, as `germline_short_variant_discovery` does with 4 samples at a time. A fan-out of tasks that call no others needs no bound: the extra ones queue
- **Workflows are tasks** — in Flyte v2, there's no separate decorator; decorate with the environment whose image runs the workflow body
- **Say `cache="disable"`** — a workflow queries the asset graph, so a stored result could be stale; the tasks it calls are cached and run again only where their inputs changed

## 3. Register in the MCP Server

The MCP registry and the [Catalog](../reference/catalog.md#workflows) list the workflows `stargazer.workflows` exports. Import yours in `src/stargazer/workflows/__init__.py` and add it to `__all__`.

## 4. Test

Test a workflow end to end where its tasks run. A GATK workflow needs a cluster, so it's tested on the devbox: `tests/devbox/test_germline.py` seeds a reference and a sample's reads from a pod, runs `germline_short_variant_discovery` the way SDK code submits it, and checks the cohort's VCF from another pod (`pixi run pytest -m devbox`).

## 5. When a Step Runs Again

A task's result is reused when its inputs are the same content, so running a workflow again after a sample is added runs only that sample's tasks and the steps that gather across samples. A step runs again when an input's file or its declared fields (`sample_id`, `duplicates_marked`) change, when the task's own body or its environment's tools change, when the SDK's cache version is bumped, or when the store or owner changes. A note added to a stored file's metadata doesn't, and neither does where its bytes are kept.

To run every step again, ask for it when you start the run:

```python
flyte.with_runcontext(mode="remote", overwrite_cache=True).run(
    my_pipeline, build="GRCh38", sample_ids=["s1"]
)
```

On this machine, `flyte.with_runcontext(mode="local", disable_run_cache=True)` runs every step too. A single task started from a notebook (`dispatch`) or through the MCP server's `run_task` runs rather than reuse a stored result. Running the same notebook cell again attaches to its earlier run on the cluster instead of starting another.

### Deleted results

Deleting a step's result doesn't run the step again. If the file was published, the public copy is fetched. If it wasn't, the step that needs it fails with an error naming the file. On the cluster, run the step that made it on its own, from a notebook (`dispatch`) or with `run_task`, to restore it. A deleted index, such as a BAM's `.bai`, is restored the same way, but the error comes from the tool that looked for it.

On this machine a run on its own doesn't replace the stored result, so it restores the file only if the step writes the same bytes each time. If the error persists, clear the stored results with `flyte delete local-cache` and run the workflow again, which runs every step.
