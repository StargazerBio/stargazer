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

Re-running a cell that dispatches to the cluster recovers its run instead of
starting over: it attaches to the run its task and inputs already started, and
recovers one that failed, reusing the actions that succeeded.

`dispatch()` initializes Flyte the first time it runs, if nothing has.

A notebook run with `--run-name <run>` (`marimo export html <nb> -- --run-name
<run>`, or `marimo run`) is attached to that run with no code of its own:
`run_location()` is fixed to "On the cluster" and `dispatch()` attaches by that
name (ignoring the inputs it is given, and refusing a run of another task), so
a finished run renders headless without submitting anything.

A module of its own rather than part of the package `__init__`, because it
imports marimo and the dashboard imports `stargazer.notebooks` without it.

spec: [docs/architecture/notebook.md](../architecture/notebook.md)
"""

import hashlib
import inspect
import os
from pathlib import Path

import flyte
import marimo as mo
from flyte._initialize import get_init_config, init_config_context, is_initialized
from flyte.models import ActionPhase
from flyte.remote import Run
from marimo._runtime.context.types import ContextNotInitializedError

from stargazer.caching import fresh_run
from stargazer.config import init_flyte
from stargazer.execution import collect_outputs
from stargazer.images import _checkout


def _cli_run_name() -> str | None:
    """The `--run-name` the notebook was started with, or None.

    None too outside a marimo kernel, where there are no CLI args to read.
    """
    try:
        return mo.cli_args().get("run-name") or None
    except ContextNotInitializedError:
        return None


def run_location() -> mo.ui.radio:
    """The control for where a notebook's runs go, starting on this machine.

    Its value is the Flyte run mode the choice stands for, which is what
    `dispatch` passes on. A notebook started with `--run-name` has only "On the
    cluster", since attaching to a run is remote only.
    """
    if _cli_run_name():
        return mo.ui.radio(
            options={"On the cluster": "remote"},
            value="On the cluster",
            inline=True,
            label="Run",
        )
    return mo.ui.radio(
        options={"On this machine": "local", "On the cluster": "remote"},
        value="On this machine",
        inline=True,
        label="Run",
    )


async def dispatch(
    location: mo.ui.radio,
    task: flyte.TaskTemplate,
    /,
    *,
    run_name: str | None = None,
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

    A cluster run is labeled with a key of the task, its module's code and its
    inputs, so re-running the cell recovers it: the newest run under the key is
    attached to while it runs or once it has succeeded, and a failed, aborted or
    timed-out one is recovered with `flyte.rerun(..., recover=True)`, reusing
    its succeeded actions. With no run under the key, the cell submits a new one.

    A single cached task runs again and refreshes its stored result, so the
    output never names a file that was since deleted; a workflow's steps stay
    cached.

    Set run_name to attach to a remote execution started elsewhere using
    Run.get; omit task inputs when attaching, since the execution keeps its
    original inputs. When it isn't passed, the notebook's `--run-name` CLI arg
    stands in for it: the task inputs the notebook passes are then ignored, and
    the run has to be one of `task`, since a notebook may dispatch several tasks
    and only one of them ran there.

    The first dispatch in a process that hasn't initialized Flyte calls
    `init_flyte()`, so a notebook needn't; one that has keeps its own.
    """
    if not is_initialized():
        init_flyte()
    from_cli = run_name is None and _cli_run_name() is not None
    if from_cli:
        run_name = _cli_run_name()
    if run_name is not None:
        if location.value != "remote" or (inputs and not from_cli):
            raise ValueError("To attach, choose On the cluster and omit task inputs.")
        run = await Run.get.aio(run_name)
        if from_cli and run.action.task_name != task.name:
            raise ValueError(
                f"Run {run_name} is a run of {run.action.task_name}, not {task.name}."
            )
        mo.output.append(mo.md(f"[View workflow run]({run.url})"))
        return next(iter((await collect_outputs(run, task)).values()))
    if location.value == "local":
        runner = flyte.with_runcontext(mode="local", **fresh_run(task, "local"))
        run = await runner.run.aio(task, **inputs)
        return next(iter((await collect_outputs(run, task, local=True)).values()))
    # A context-scoped override, so samples dispatched together with
    # `asyncio.gather` each keep their own.
    root = _bundle_root(task)
    config = (
        get_init_config() if root is None else get_init_config().replace(root_dir=root)
    )
    with init_config_context(config):
        key = _run_key(task, inputs)
        labels = {"stargazer-run": key}
        notebook = os.environ.get("SG_NOTEBOOK_PATH")
        if notebook:
            labels["stargazer-notebook"] = Path(notebook).stem[:63]
        prior = await _newest_run(key)
        if prior is None:
            runner = flyte.with_runcontext(
                mode="remote", labels=labels, **fresh_run(task, "remote")
            )
            run = await runner.run.aio(task, **inputs)
        elif prior.phase in _FAILED:
            runner = flyte.with_runcontext(mode="remote", labels=labels)
            run = await runner.rerun.aio(prior.name, recover=True)
        else:
            run = prior
    mo.output.append(mo.md(f"[View workflow run]({run.url})"))
    outputs = await collect_outputs(run, task)
    return next(iter(outputs.values()))


_FAILED = (ActionPhase.FAILED, ActionPhase.ABORTED, ActionPhase.TIMED_OUT)


def _run_key(task: flyte.TaskTemplate, inputs: dict) -> str:
    """The label that ties runs to what they ran: the task, its module's code and its inputs.

    Editing the module or changing an input gives a new key, so a re-run cell
    recovers only a run of the same work.
    """
    code = Path(inspect.getmodule(task.func).__file__).read_bytes()
    digest = hashlib.sha256()
    for part in (task.name.encode(), code, repr(sorted(inputs.items())).encode()):
        digest.update(part)
    return digest.hexdigest()[:32]


async def _newest_run(key: str) -> Run | None:
    """The most recent run labeled with `key`, or None."""
    async for run in Run.listall.aio(
        with_labels={"stargazer-run": key}, sort_by=("created_at", "desc"), limit=1
    ):
        return run
    return None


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
