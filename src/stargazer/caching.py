"""
### Task caching: the version a cached result is keyed on, and running without it.

Flyte keys a task's result on its inputs, its name and a version.
`task_cache()` is the version a domain's environment sets (`cache=`): it hashes
what a result depends on beyond the inputs, so a change to any of it runs the
task again. Inputs are keyed on content by `stargazer.assets.transformer`.

`cache_enabled()` and `fresh_run()` serve the surfaces that run a single task
for a user: such a run doesn't reuse a stored result.

This module sits at the package root, beside `config` and `images`, which
tasks already import; it imports nothing else of the package, so
environments (`tasks/<domain>/env.py`) and the surfaces (the notebooks'
`dispatch`, the MCP server) can all use it.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import hashlib
import inspect
import os
from dataclasses import dataclass
from importlib.metadata import distribution
from pathlib import Path
from typing import Literal

import flyte

# Flyte exports neither the policy's parameters nor `cache_from_request`, so a
# release within the pinned range could move them.
from flyte._cache.cache import Cache, VersionParameters, cache_from_request

# The package folders every task's behavior depends on: what an asset is and
# the helpers that store, find and read it.
_HELPER_FOLDERS = ("assets", "utils")


def _installed_package() -> Path | None:
    """The `stargazer` package in site-packages, None in an editable checkout."""
    package = Path(distribution("stargazer-bio").locate_file("stargazer"))
    return package if package.is_dir() else None


@dataclass
class SourceVersion:
    """A cache policy: the version of everything a task's result depends on besides its inputs.

    It hashes every module in the folder the task is in (tasks share bodies
    there), every module under the package's `assets/` and `utils/`, the
    domain's `env.py` and its lock (the tools and libraries the task runs on),
    the store root and owner in effect when the version is computed, and the
    cache's salt. It isn't Flyte's image: a pod names its image by release and
    a checkout by its source, so those would never agree.

    The submitter and the pods have to compute the same version. A checkout's
    run ships only the modules the submitter had loaded, without the lock,
    and a pod imports that partial copy. So files are read from the package
    installed in the pod's image, which is built from the same source, and
    are named relative to the package. A submitter in a checkout has no
    installed copy and reads its own.
    """

    env_file: Path

    def get_version(self, salt: str, params: VersionParameters) -> str:
        """The hex digest for a task of `params.func` under `salt`."""
        digest = hashlib.sha256()

        def add(label: str, data: bytes) -> None:
            """Fold a labeled, length-framed piece into the hash."""
            digest.update(f"{label}:{len(data)}:".encode())
            digest.update(data)

        # `<package>/tasks/<domain>/env.py`
        loaded = self.env_file.parents[2]
        package = _installed_package() or loaded
        folders = list(_HELPER_FOLDERS)
        module = Path(inspect.getsourcefile(params.func))
        if module.is_relative_to(loaded):
            folders.append(module.parent.relative_to(loaded).as_posix())
        else:
            add("module", module.read_bytes())
        for folder in folders:
            for source in sorted((package / folder).rglob("*.py")):
                add(source.relative_to(package).as_posix(), source.read_bytes())
        env = package / self.env_file.relative_to(loaded)
        add("env", env.read_bytes())
        add("lock", env.with_name(f"{env.name}.pixi.lock").read_bytes())
        add("store", os.environ.get("STARGAZER_STORE_ROOT", "").encode())
        add("owner", os.environ.get("STARGAZER_OWNER", "").encode())
        add("salt", salt.encode())
        return digest.hexdigest()


def task_cache(env_file: str | Path) -> Cache:
    """The cache for a domain's tasks, from its `env.py` (its `__file__`).

    Results are reused while the inputs and the `SourceVersion` are unchanged.
    """
    return Cache(behavior="auto", policies=[SourceVersion(Path(env_file))])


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
