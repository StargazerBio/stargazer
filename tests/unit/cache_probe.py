"""Tiny tasks on an environment cached the way Stargazer's are, for the cache tests.

Each task body appends to `RUNS`, so a test sees a cache hit as a run that
didn't happen. Not a test module: `test_task_cache.py` drives these through
real local-mode Flyte runs.
"""

from pathlib import Path

import flyte
from flyte.io import File

from stargazer.assets import R1
from stargazer.caching import VerifyOutputs, task_cache
from stargazer.tasks.gatk import env as gatk_env_module

RUNS: list[str] = []
OUT_DIR: list[Path] = []

probe_env = flyte.TaskEnvironment(
    name="cache_probe",
    cache=task_cache(gatk_env_module.__file__),
    plugin_config=VerifyOutputs(),
)
uncached_env = flyte.TaskEnvironment(
    name="cache_probe_off", cache="disable", plugin_config=VerifyOutputs()
)
flow_env = flyte.TaskEnvironment(
    name="cache_probe_flow", cache="disable", depends_on=[probe_env, uncached_env]
)


@probe_env.task
async def echo(read: R1, label: str = "") -> str:
    """Return the sample, noting that the body ran."""
    RUNS.append(read.sample_id)
    return f"{read.sample_id}/{label}"


@probe_env.task
async def echo_all(reads: list[R1]) -> str:
    """Return the samples joined, noting that the body ran."""
    RUNS.append("all")
    return ",".join(r.sample_id for r in reads)


@probe_env.task
async def make_file(name: str) -> R1:
    """Write a new file for every run and return it as a stored read."""
    path = OUT_DIR[0] / f"{name}-{len(RUNS)}.txt"
    path.write_text(name)
    RUNS.append(name)
    return R1(cid=f"cid-{name}", path=File(path=str(path)), sample_id=name)


@probe_env.task
async def make_same_file(name: str) -> R1:
    """Write the same file on every run, as a tool with stable output does."""
    path = OUT_DIR[0] / f"{name}.txt"
    path.write_text(name)
    RUNS.append(name)
    return R1(cid=f"cid-{name}", path=File(path=str(path)), sample_id=name)


@probe_env.task
async def make_lost_file(name: str) -> R1:
    """Return a read whose file was never written."""
    RUNS.append(name)
    return R1(cid=f"cid-{name}", path=File(path=str(OUT_DIR[0] / "never.txt")))


@uncached_env.task
async def make_lost_file_uncached(name: str) -> R1:
    """Return a read whose file was never written, from an uncached environment."""
    RUNS.append(name)
    return R1(cid=f"cid-{name}", path=File(path=str(OUT_DIR[0] / "never.txt")))


@flow_env.task
async def echo_flow(read: R1, label: str = "") -> str:
    """Call `echo` from a parent that isn't cached."""
    return await echo(read, label)


@flow_env.task
async def echo_all_flow(reads: list[R1]) -> str:
    """Call `echo_all` from a parent that isn't cached."""
    return await echo_all(reads)


@flow_env.task
async def make_file_flow(name: str) -> str:
    """Call `make_file` and return where its file is."""
    return (await make_file(name)).path.path


@flow_env.task
async def make_same_file_flow(name: str) -> str:
    """Call `make_same_file` and return where its file is."""
    return (await make_same_file(name)).path.path


@flow_env.task
async def make_lost_file_flow(name: str) -> str:
    """Call `make_lost_file` and return where its file is."""
    return (await make_lost_file(name)).path.path


@flow_env.task
async def make_lost_file_uncached_flow(name: str) -> str:
    """Call the uncached `make_lost_file_uncached`."""
    return (await make_lost_file_uncached(name)).path.path


@probe_env.task
async def echo_optional(read: R1 | None = None) -> str:
    """Return the sample of an optional read, noting that the body ran."""
    RUNS.append("optional")
    return read.sample_id if read else "none"


@flow_env.task
async def echo_optional_flow(read: R1 | None = None) -> str:
    """Call `echo_optional` from a parent that isn't cached."""
    return await echo_optional(read)
