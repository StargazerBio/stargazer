"""
### Task caching: the version a cached result is keyed on, and a check on what it returns.

Flyte keys a task's result on its inputs, its name and a version.
`task_cache()` is the version a domain's environment sets (`cache=`): it hashes
what a result depends on beyond the inputs, so a change to any of it runs the
task again. Inputs are keyed on content by `stargazer.assets.transformer`.

A cached result names stored assets, and an asset can be deleted after the run
that made it. A task of an environment with `plugin_config=VerifyOutputs()`
checks that each asset its result names is still stored, and when one is gone,
runs again rather than hand the caller something it can't find or open.

`cache_enabled()` and `fresh_run()` serve the surfaces that run a single task
for a user: such a run starts from the task itself and doesn't go through the
check, so it asks Flyte for a run that doesn't reuse a stored result.

This module sits at the package root, beside `config` and `images`, which
tasks already import; it imports the storage layer and nothing above it, so
environments (`tasks/<domain>/env.py`) and the surfaces (the notebooks'
`dispatch`, the MCP server) can all use it.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import asyncio
import dataclasses
import hashlib
import inspect
import os
from collections.abc import Iterator
from dataclasses import dataclass
from importlib.metadata import distribution
from pathlib import Path
from typing import Any, Literal

import flyte

# Flyte exports neither the policy's parameters nor the base task class, so a
# release within the pinned range could move them.
from flyte._cache.cache import Cache, VersionParameters, cache_from_request
from flyte._context import internal_ctx
from flyte._task import AsyncFunctionTaskTemplate
from flyte.extend import TaskPluginRegistry

import stargazer.utils.storage as _storage
from stargazer.assets.asset import Asset

# The package folders every task's behavior depends on: what an asset is and
# the helpers that store, find and read it.
_HELPER_FOLDERS = ("assets", "utils")

# How many stored results may turn out to name gone files before a call stops
# looking for another one and runs the task.
MAX_STALE_RESULTS = 5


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

    A cached task runs and refreshes the stored result on a cluster
    (`overwrite_cache`). Flyte's local mode reads no such option; its
    `disable_run_cache` runs the task and leaves the stored result alone, which
    never returns a deleted file either. A workflow (nothing to refresh) keeps
    the run as it is, its steps cached.
    """
    if not cache_enabled(task):
        return {}
    return (
        {"overwrite_cache": True} if mode == "remote" else {"disable_run_cache": True}
    )


def _assets(value: Any) -> Iterator[Asset]:
    """The assets in a task result: one, or those in a list or tuple."""
    if isinstance(value, Asset):
        yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _assets(item)


async def _missing(result: Any) -> list[Asset]:
    """The assets in `result` that are no longer stored: no file, or no index row.

    An asset with no CID was never stored, and a gateway URL isn't ours to
    check.
    """
    client = _storage.get_client()

    async def stored(asset: Asset) -> bool:
        """Whether the index still has the asset and its file is there."""
        return await client.index.get(
            asset.cid
        ) is not None and await flyte.storage.exists(asset.path.path)

    assets = [
        a
        for a in _assets(result)
        if a.cid and a.path and not a.path.path.startswith(("http://", "https://"))
    ]
    found = await asyncio.gather(*(stored(a) for a in assets))
    return [a for a, here in zip(assets, found) if not here]


@dataclass
class VerifyOutputs:
    """Environment config (`plugin_config=`): its tasks check that what their results name is still stored."""


class VerifiedOutputsTask(AsyncFunctionTaskTemplate):
    """A task that doesn't return a stored asset that is gone.

    After a call with the cache on, it checks every asset in the result (one,
    a list or a tuple) that has a CID and a path that isn't a gateway URL. When
    any of them is gone it calls again with their CIDs in the cache's salt, which
    makes a new key, so the task runs and the result is cached under it; the
    next call's cached result is found gone, the salted one is stored, and it's
    returned. When the salted result names the same gone files, the task makes
    the same bytes every time, so it runs with the cache off, which puts the
    file back where the stored results name it. A run with the cache off that
    still returns a missing file raises. With the environment's cache off, or
    outside a run, it is the base class.

    A run whose first step is this task (`flyte.run(task)`) doesn't call
    through here; the surfaces that do that use `fresh_run()`.
    """

    def _verifies(self) -> bool:
        """Whether this call is a cached task call in a run."""
        ctx = internal_ctx()
        return cache_enabled(self) and ctx.is_task_context() and not ctx.is_in_trace()

    async def _verified(self, call, args: tuple, kwargs: dict) -> Any:
        """`call` the task until every asset its result names is stored."""
        base = cache_from_request(self.cache)
        task: AsyncFunctionTaskTemplate = self
        gone: list[str] = []
        while True:
            result = await call(task, *args, **kwargs)
            missing = await _missing(result)
            if not missing:
                return result
            if not cache_enabled(task):
                raise RuntimeError(
                    f"{self.short_name} ran and returned files that aren't stored: "
                    f"{sorted(a.path.path for a in missing)}"
                )
            cids = ",".join(sorted(a.cid for a in missing))
            if cids in gone or len(gone) == MAX_STALE_RESULTS:
                task = self.override(cache="disable")
                continue
            gone.append(cids)
            salted = dataclasses.replace(base, salt="|".join([base.salt, *gone]))
            task = self.override(cache=salted)

    def __call__(self, *args, **kwargs):
        """Call the task, checking its result's files when its cache is on."""
        if not self._verifies():
            return super().__call__(*args, **kwargs)
        return self._verified(AsyncFunctionTaskTemplate.__call__, args, kwargs)

    async def aio(self, *args, **kwargs):
        """`__call__`, awaited."""
        if not self._verifies():
            return await super().aio(*args, **kwargs)
        return await self._verified(AsyncFunctionTaskTemplate.aio, args, kwargs)


TaskPluginRegistry.register(VerifyOutputs, VerifiedOutputsTask)
