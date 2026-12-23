"""
### Task caching: the version a cached result is keyed on.

Flyte keys a task's result on its inputs, its name, its interface and a
version. `task_cache()` is what a domain's environment sets (`cache=`): Flyte's
`auto`, whose version hashes the task function's own body, under a salt of what
else changes a result or who may share it. Inputs are keyed on content by
`stargazer.assets.transformer`.

This module sits at the package root, beside `config` and `images`, which
tasks already import; it imports nothing else of the package, so
environments (`tasks/<domain>/env.py`) can use it.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import hashlib
import json
import os
from importlib.metadata import distribution
from pathlib import Path

import flyte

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
