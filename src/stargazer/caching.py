"""
### Task caching: the version a cached result is keyed on, and running without it.

Flyte keys a task's result on its inputs, its name, its interface and a
version. `task_cache()` is what a domain's environment sets (`cache=`): Flyte's
`auto`, whose version hashes the task function's own body, under a salt of what
else changes a result or who may share it. Inputs are keyed on content by
`stargazer.assets.transformer`.

`cache_enabled()` and `fresh_run()` serve the surfaces that run a single task
for a user: such a run doesn't reuse a stored result.

This module sits at the package root, beside `config` and `images`, which
tasks already import; it imports nothing else of the package, so
environments (`tasks/<domain>/env.py`) and the surfaces (the notebooks'
`dispatch`, the MCP server) can all use it.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import hashlib
import json
import os
from importlib.metadata import distribution
from pathlib import Path
from typing import Literal

import flyte

# Flyte exports no `cache_from_request`, so a release within the pinned range
# could move it.
from flyte._cache.cache import cache_from_request

# Bump when a change to code a task calls (`assets/`, `utils/`, a shared
# helper) alters results: Flyte sees only the task function's own body.
CACHE_VERSION = "1"


def task_cache(env_file: str | Path) -> flyte.Cache:
    """The cache for a domain's tasks, from its `env.py` (its `__file__`).

    The salt is `CACHE_VERSION`, the environment's lock (the tools), and the
    store and owner: assets are keyed without their path or owner, so these
    keep one user's results from another's.
    """
    env = Path(env_file)
    lock = env.with_name(f"{env.name}.pixi.lock")
    if not lock.exists():
        # A checkout's run ships only the modules it loaded, so take the lock
        # from the package in the pod's image. `env` is `tasks/<domain>/env.py`.
        package = distribution("stargazer-bio").locate_file("stargazer")
        lock = Path(package) / lock.relative_to(env.parents[2])
    salt = [
        CACHE_VERSION,
        lock.read_text(),
        os.environ["STARGAZER_STORE_ROOT"],
        os.environ.get("STARGAZER_OWNER", ""),
    ]
    return flyte.Cache(
        behavior="auto", salt=hashlib.sha256(json.dumps(salt).encode()).hexdigest()
    )


def cache_enabled(task: flyte.TaskTemplate) -> bool:
    """Whether `task` reuses stored results; a workflow, which queries, doesn't."""
    return cache_from_request(task.cache).is_enabled()


def fresh_run(
    task: flyte.TaskTemplate, mode: Literal["local", "remote"]
) -> dict[str, bool]:
    """The `flyte.with_runcontext()` options for running `task` on its own and not reusing a result.

    A cached task always runs: on a cluster it refreshes the stored result
    (`overwrite_cache`), which is how a user restores a deleted output. Flyte's
    local mode reads no such option; its `disable_run_cache` runs the task and
    neither reads nor writes the stored result. A workflow (nothing to refresh)
    keeps the run as it is, its steps cached.
    """
    if not cache_enabled(task):
        return {}
    return (
        {"overwrite_cache": True} if mode == "remote" else {"disable_run_cache": True}
    )
