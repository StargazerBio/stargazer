# Where Your Code Runs

1. **An environment is a header.** A domain's is the header of `tasks/<domain>/env.py`, locked beside it and built into an image the first time a run needs it. A notebook's is the header at its top, which marimo writes as you import.
2. **On this machine, everything runs in your notebook's kernel.** So your header lists what you run here: what your cells import, and the packages and tools of any SDK task you run on this machine.
3. **On the cluster, each task runs in its environment's image.** An SDK task runs in its domain's image, and your notebook's own tasks in an image built from your notebook's header.

So a header is the one place a task's packages are listed, and the image a cluster runs is built from it.

## Your notebook's header

A notebook lists what it needs in its header, the `# /// script` block at the top, and it installs when the notebook opens, hosted or locally. Python packages go in `dependencies`, each one the notebook imports, even one the SDK brings with it such as `flyte`: the editor writes an unlisted import into the header, pinned to the version installed. Command-line tools, such as samtools or GATK, come from conda: list them under `[tool.pixi.dependencies]`, with bioconda among the channels:

```python
# /// script
# requires-python = ">=3.14"
# dependencies = [
#   "marimo",
#   "stargazer-bio",
# ]
#
# [tool.pixi.workspace]
# channels = ["conda-forge", "bioconda"]
#
# [tool.pixi.dependencies]
# python = "3.14.*"
# samtools = "1.*"
#
# [tool.pixi.pypi-dependencies]
# stargazer-bio = { path = "/stargazer" }
# ///
```

Each notebook gets its own environment, so the tool is on that notebook's path. The last line installs the SDK the image carries, so the notebook runs the image's release and its tasks' images install that release; keep it, and the `python` pin.

What the header lists depends on where its tasks run. A notebook that sends the SDK's scRNA-seq tasks to the cluster and plots what comes back lists only what its cells import, here `matplotlib` beside the two above. To run those tasks on this machine too, add what they import, here `"scanpy"`, with `"igraph"` for Leiden clustering. The header of the domain's `env.py` (`src/stargazer/tasks/scrna/env.py`) is the full list. The alignment and GATK tasks call the tools `gatk4`, `samtools`, `bwa` and `bwa-mem2`.

## On this machine

The switch from `run_location()` decides where `dispatch` runs a task (the Execution tutorial walks through both). *On this machine* runs the task in your kernel, and a workflow with every task it calls. It's the place to try a step on a small input and look at the result in the next cell.

A task whose package or tool your header doesn't list fails where it reaches for it, with an error naming what's missing: `No module named 'scanpy'`, or `No such file or directory: 'samtools'`. Add it to the header, or send that run to the cluster, where the task's own image has it.

A hosted notebook works the same way: *On this machine* is its pod.

## On the cluster

Every task runs in a pod of its own, on its environment's image. An SDK task's image is built from its domain's header and lock. Your notebook's own tasks run on an image built from your notebook's header when their environment uses `notebook_image(__file__, ...)`, as the template's does:

```python
my_env = flyte.TaskEnvironment(
    name="my-tasks",
    image=notebook_image(__file__, "my-tasks"),
    resources=flyte.Resources(cpu=1, memory="512Mi"),
    secrets=STARGAZER_SECRETS,
)
```

Either way, the SDK your run was submitted with goes on top: your checkout's source, or the release you have installed.

The environment needs nothing else of Stargazer's. A hosted project gives every task pod where its store and index are and who owns its outputs. `secrets=STARGAZER_SECRETS` lets the task publish assets and start other tasks; a task that does neither can leave it off. A task that starts another task without it fails when the platform refuses the child's launch. Leaving `image=` off a task defined in a notebook fails on the cluster when the pod imports the notebook, since the default image has neither marimo nor Stargazer. On a local devbox cluster, also pass `env_vars=STARGAZER_ENV_VARS` (from `stargazer.config`): without it, a task that stores an asset stops with an error naming the two missing variables.

## At your own risk

These work, but the guarantees above don't cover them:

- **Any other image** on your notebook's own `TaskEnvironment`, such as `flyte.Image.from_debian_base(...)` with layers added, or `flyte.Image.from_base`.
- **An unlocked notebook header.** Its cluster image can resolve differently from one build to the next, so the header alone doesn't pin what a run gets.
- **An SDK task run on this machine** gets the versions your header resolved, not the ones its domain's lock pins. The cluster's run is the reproducible one.
- **A tool with no build for your machine.** Run its tasks on the cluster, or open the notebook in the Stargazer image.

## Reattach to a remote workflow

Each remote dispatch displays its run link before waiting, and labels the run with a key of the task, its module's code and its inputs. Re-running the cell, after reopening the notebook or after the connection dropped, recovers that run instead of starting over: it attaches to the run while it is going or once it has succeeded, and a failed, aborted or timed-out run is recovered as a new run that reuses the actions that succeeded. Editing the task's module or changing an input starts a new run. Hosted submissions also carry a `stargazer-notebook` label, so the notebook's runs can be found in the run list.

To attach to a run started elsewhere, choose **On the cluster** and give its run name; its original inputs apply:

```python
result = await dispatch(where, my_workflow, run_name="existing-run-name")
```

A notebook started with `--run-name` attaches this way on its own. `run_location()` then offers only **On the cluster**, and `dispatch(where, my_workflow)` attaches to that run, so a finished run renders without running anything again. The inputs the notebook passes are ignored, since the run keeps its own, and `dispatch` raises if the run is of another task than the one it was given:

```bash
marimo export html my_notebook.py -- --run-name existing-run-name
```
