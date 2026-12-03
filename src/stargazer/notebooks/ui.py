"""
### Notebook controls for choosing where a run goes.

`run_location()` is a control a notebook drops into a cell, set to "On this
machine" or "On the cluster", and `dispatch()` runs a task or workflow wherever
it's set. Reading a control's value in the cell that made it is an error in
marimo, so the control and the dispatch go in separate cells, and changing the
control re-runs the dispatching cell:

    where = run_location()
    where

    summaries = await dispatch(where, audit_cohorts, sheets=sheets)

A cluster run's code bundle comes from where the dispatched task's module was
imported from: the notebook's own directory when the notebook defining it is the
one running, as a workspace notebook in its pod is, or the package root for one
imported by its dotted name from a checkout. A task from an installed SDK is
already in its image, so its run carries the running notebook's folder. The
task has to be importable there, which a task defined in a regular cell isn't:
it goes in an `@app.function`.

`dispatch()` initializes Flyte the first time it runs, if nothing has.

A module of its own rather than part of the package `__init__`, because it
imports marimo and the dashboard imports `stargazer.notebooks` without it.

spec: [docs/architecture/notebook.md](../architecture/notebook.md)
"""

import inspect
import os
from pathlib import Path

import flyte
import marimo as mo
from flyte._initialize import get_init_config, init_config_context, is_initialized

from stargazer.config import init_flyte
from stargazer.execution import collect_outputs
from stargazer.images import _checkout
from stargazer.notebooks.runs import submit


def run_location() -> mo.ui.radio:
    """Choose local execution, remote submission or durable workflow recovery.

    Hosted notebooks start in recovery mode; local notebooks start locally.
    Recovery uses the original run settings instead of restored widget defaults.
    """
    return mo.ui.radio(
        options={
            "On this machine": "local",
            "On the cluster": "remote",
            "Resume latest workflow": "resume",
        },
        value="Resume latest workflow"
        if os.environ.get("SG_NOTEBOOK_PATH")
        else "On this machine",
        inline=True,
        label="Run",
    )


async def dispatch(
    location: mo.ui.radio,
    task: flyte.TaskTemplate,
    /,
    *,
    execution_key: str = "default",
    **inputs,
):
    """Run `task` with `inputs` where `location` says, and return its output.

    Waits for the run to finish either way, so the result is the value awaiting
    the task directly would give. Handles tasks with one output. "On the
    cluster" asks for a remote run outright: `flyte.run` would quietly run
    in-process when no cluster is configured. It bundles the run's code from
    `task`'s own root (`_bundle_root`), and returns the output as the type
    `task` declares. "On this machine" is Flyte's local mode: the task, and
    every task it calls, runs in this process, so the notebook's environment
    has to hold what they import and the tools they call.

    Remote executions reattach after a restart when code, inputs and execution_key
    match. Set a new execution_key to deliberately repeat an execution, including
    a failed one. The run ID is journaled before submission.

    The first dispatch in a process that hasn't initialized Flyte calls
    `init_flyte()`, so a notebook needn't; one that has keeps its own.
    """
    if not is_initialized():
        init_flyte()
    if location.value == "local":
        runner = flyte.with_runcontext(mode="local")
        run = await runner.run.aio(task, **inputs)
        return next(iter((await collect_outputs(run, task, local=True)).values()))
    # A context-scoped override, so samples dispatched together with
    # `asyncio.gather` each keep their own.
    root = _bundle_root(task)
    config = (
        get_init_config() if root is None else get_init_config().replace(root_dir=root)
    )
    with init_config_context(config):
        run = await submit(
            task, inputs, root, execution_key, resume_latest=location.value == "resume"
        )
    if location.value == "resume":
        mo.output.append(
            mo.md(
                "Resuming the latest workflow with its original settings. Choose **On the cluster** to apply the current settings."
            )
        )
    mo.output.append(mo.md(f"[View workflow run]({run.url})"))
    outputs = await collect_outputs(run, task)
    if set(outputs) != set(task.native_interface.outputs):
        raise RuntimeError(
            f"The workflow did not produce its declared outputs. See {run.url}"
        )
    return next(iter(outputs.values()))


def _bundle_root(task: flyte.TaskTemplate) -> Path | None:
    """The directory `task`'s module was imported from, or None to keep `init_flyte()`'s.

    A module named `a.b.c` sits two directories below it, and a top-level one,
    the running notebook (`__main__`) included, sits in it. A module of an
    installed SDK is None: it's in site-packages, which Flyte never bundles,
    and the task's image already has it, so the run keeps the running
    notebook's folder that `init_flyte()` set.
    """
    module = inspect.getmodule(task.func)
    if module.__name__.partition(".")[0] == "stargazer" and not _checkout():
        return None
    return Path(module.__file__).absolute().parents[module.__name__.count(".")]
