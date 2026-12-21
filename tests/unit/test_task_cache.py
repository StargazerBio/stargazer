"""Tests for task caching, through real local-mode Flyte runs of tiny tasks.

A cache hit shows only as a body that didn't run, so each task in
`cache_probe` appends to `RUNS` when it does. Local mode keeps its cache in
the isolated per-test database (`isolated_flyte_cache`).
"""

import importlib.util
import shutil
from pathlib import Path
from types import SimpleNamespace

import flyte
import pytest
from conftest import FakePublicTier
from flyte._cache.cache import VersionParameters
from flyte.io import File

from stargazer.assets import R1, Asset
from stargazer.caching import cache_enabled, fresh_run, task_cache
from stargazer.execution import collect_outputs
from stargazer.registry import TaskRegistry
from unit import cache_probe as probe


@pytest.fixture(autouse=True)
def fresh_probe(tmp_path):
    """Empty the run log and point the probe's files at a per-test folder."""
    probe.RUNS.clear()
    probe.OUT_DIR[:] = [tmp_path / "out"]
    probe.OUT_DIR[0].mkdir()


async def run(flow, **inputs):
    """Run `flow` in local mode and return its one output."""
    started = await flyte.with_runcontext(mode="local").run.aio(flow, **inputs)
    return next(iter((await collect_outputs(started, flow, local=True)).values()))


def read(**fields) -> R1:
    """A stored read, by default `s1` with CID `cid-s1`."""
    fields = {"cid": "cid-s1", "sample_id": "s1", **fields}
    return R1(path=File(path="/stores/a/s1.fastq"), **fields)


async def test_same_asset_hits():
    """The control: the same inputs twice run the body once."""
    assert await run(probe.echo_flow, read=read()) == "s1/"
    assert await run(probe.echo_flow, read=read()) == "s1/"
    assert probe.RUNS == ["s1"]


async def test_edited_extra_keyvalue_still_hits():
    """A note added to a stored file doesn't change what its bytes are."""
    await run(probe.echo_flow, read=read())
    await run(probe.echo_flow, read=read(keyvalues={"note": "lane 3"}))
    await run(probe.echo_flow, read=read(keyvalues={"note": "lane 4", "_owner": "x"}))
    assert probe.RUNS == ["s1"]


async def test_different_path_for_same_cid_still_hits():
    """The user's own copy of a public file is the same bytes at another path."""
    await run(probe.echo_flow, read=read())
    moved = R1(
        cid="cid-s1",
        sample_id="s1",
        path=File(path="s3://store/users/me/assets/cid-s1/s1.fastq"),
    )
    await run(probe.echo_flow, read=moved)
    assert probe.RUNS == ["s1"]


async def test_changed_sample_id_misses():
    """A task copies `sample_id` onto its output, so a corrected one runs again."""
    await run(probe.echo_flow, read=read())
    assert await run(probe.echo_flow, read=read(sample_id="s2")) == "s2/"
    assert probe.RUNS == ["s1", "s2"]


async def test_changed_cid_misses():
    """Other bytes run again."""
    await run(probe.echo_flow, read=read())
    await run(probe.echo_flow, read=read(cid="cid-other"))
    assert probe.RUNS == ["s1", "s1"]


async def test_other_plain_input_misses():
    """Inputs that aren't assets still key the cache."""
    await run(probe.echo_flow, read=read(), label="a")
    await run(probe.echo_flow, read=read(), label="b")
    assert probe.RUNS == ["s1", "s1"]


async def test_list_of_assets_keys_on_each_content():
    """A list hits when every asset is the same content, and misses when one changes."""
    reads = [read(), read(cid="cid-s2", sample_id="s2")]
    await run(probe.echo_all_flow, reads=reads)
    edited = [read(keyvalues={"note": "x"}), read(cid="cid-s2", sample_id="s2")]
    await run(probe.echo_all_flow, reads=edited)
    assert probe.RUNS == ["all"]
    await run(probe.echo_all_flow, reads=[reads[0], read(cid="cid-s3", sample_id="s2")])
    assert probe.RUNS == ["all", "all"]


async def test_unstored_local_file_keys_on_its_content(tmp_path):
    """With no CID, the same path with other bytes runs again; the same bytes don't."""
    fastq = tmp_path / "s1.fastq"
    fastq.write_text("ACGT")
    local = R1(path=fastq, sample_id="s1")
    await run(probe.echo_flow, read=local)
    await run(probe.echo_flow, read=local)
    assert probe.RUNS == ["s1"]
    fastq.write_text("TTTT")
    await run(probe.echo_flow, read=local)
    assert probe.RUNS == ["s1", "s1"]
    assert local.path.hash is None


async def test_bare_asset_keys_on_its_keyvalues_but_not_system_ones():
    """A bare asset's metadata is all in `keyvalues`, bar the underscore-prefixed."""

    @probe.probe_env.task
    async def bare(item: Asset) -> str:
        """Note that the body ran."""
        probe.RUNS.append(item.keyvalues["kind"])
        return item.cid

    def item(**kv) -> Asset:
        return Asset(cid="cid-b", keyvalues={"kind": "k", **kv})

    @probe.flow_env.task
    async def bare_flow(item: Asset) -> str:
        """Call `bare`."""
        return await bare(item)

    await run(bare_flow, item=item())
    await run(bare_flow, item=item(_owner="someone"))
    assert probe.RUNS == ["k"]
    await run(bare_flow, item=item(kind2="other"))
    assert probe.RUNS == ["k", "k"]


# --- the version ---------------------------------------------------------


@pytest.fixture
def domain(tmp_path, monkeypatch):
    """A domain folder, `stargazer/tasks/d/`, with an env.py and its lock."""
    monkeypatch.setenv("STARGAZER_STORE_ROOT", "/store/a")
    monkeypatch.setenv("STARGAZER_OWNER", "alice")
    folder = tmp_path / "checkout" / "stargazer" / "tasks" / "d"
    folder.mkdir(parents=True)
    (folder / "env.py").write_text("env = 1\n")
    (folder / "env.py.pixi.lock").write_text("lock 1\n")
    return folder


def test_salt_is_stable_and_leaves_env_py_out(domain):
    """The same lock and storage give the same salt; a resource change in env.py too."""
    before = task_cache(domain / "env.py").salt
    (domain / "env.py").write_text("env = 2\n")
    assert task_cache(domain / "env.py").salt == before
    assert len(before) == 64


@pytest.mark.parametrize("changed", ["lock", "store", "owner", "version"])
def test_salt_follows(domain, monkeypatch, changed):
    """A tool upgrade, another store or owner, and a bumped version start afresh."""
    before = task_cache(domain / "env.py").salt
    if changed == "lock":
        (domain / "env.py.pixi.lock").write_text("lock 2\n")
    elif changed == "store":
        monkeypatch.setenv("STARGAZER_STORE_ROOT", "/store/b")
    elif changed == "owner":
        monkeypatch.setenv("STARGAZER_OWNER", "bob")
    else:
        monkeypatch.setattr("stargazer.caching.CACHE_VERSION", "other")
    assert task_cache(domain / "env.py").salt != before


def test_a_pod_without_the_lock_beside_env_py_takes_the_installed_one(
    domain, tmp_path, monkeypatch
):
    """Flyte ships a checkout's loaded modules alone; the image holds the lock."""
    submitted = task_cache(domain / "env.py").salt
    site = tmp_path / "site-packages"
    shutil.copytree(domain.parents[1], site / "stargazer")
    (domain / "env.py.pixi.lock").unlink()
    monkeypatch.setattr(
        "stargazer.caching.distribution",
        lambda name: SimpleNamespace(locate_file=lambda path: site / path),
    )
    assert task_cache(domain / "env.py").salt == submitted


def test_an_edited_task_body_is_another_version(domain):
    """Flyte's own policy keys on the function, under the salt."""
    module = domain / "module.py"

    def version(body: str) -> str:
        module.write_text(f"def task():\n    return {body}\n")
        spec = importlib.util.spec_from_file_location("module", module)
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        cache = task_cache(domain / "env.py")
        return cache.get_version(VersionParameters(func=loaded.task))

    assert version("1") == version("1")
    assert version("1") != version("22")


# --- a hit whose file is gone ------------------------------------------


async def test_a_hit_whose_published_file_was_deleted_is_fetched_without_running_again(
    isolated_storage, tmp_path
):
    """The cached result still names the file, and fetching it finds the public copy."""
    assert await run(probe.read_made_file_flow, name="a") == "a 1"
    public = FakePublicTier(tmp_path / "gateway")
    public.add("a.txt", b"a 1", asset="r1", sample_id="a")
    isolated_storage.gateway = str(public.gateway)
    [row] = await isolated_storage.query({"sample_id": "a"})
    await isolated_storage.delete(Asset(cid=row["cid"]))
    shutil.rmtree(isolated_storage.local_dir / row["cid"])

    assert await run(probe.read_made_file_flow, name="a") == "a 1"
    assert probe.RUNS == ["a"]


# --- what is cached ------------------------------------------------------


def test_every_workflow_is_uncached_and_every_task_cached():
    """A cached workflow would hand back old query results; an uncached task re-runs for nothing."""
    registry = TaskRegistry()
    workflows = registry.list_tasks(category="workflow")
    tasks = registry.list_tasks(category="task")
    assert workflows and tasks
    assert [w.name for w in workflows if cache_enabled(w.task_obj)] == []
    assert [t.name for t in tasks if not cache_enabled(t.task_obj)] == []


# --- running one task on its own ---------------------------------------


async def run_alone(task, options=None, **inputs):
    """Run `task` itself (not a parent's call to it) in local mode and return its output."""
    runner = flyte.with_runcontext(mode="local", **(options or {}))
    started = await runner.run.aio(task, **inputs)
    return next(iter((await collect_outputs(started, task, local=True)).values()))


async def test_a_task_run_on_its_own_hits_and_local_mode_ignores_overwrite_cache():
    """The control for `fresh_run`: Flyte's local mode reuses a result for a task run
    on its own, and `overwrite_cache` doesn't change that there."""
    await run_alone(probe.echo, read=read())
    await run_alone(probe.echo, {"overwrite_cache": True}, read=read())
    assert probe.RUNS == ["s1"]


async def test_fresh_run_runs_a_task_on_its_own_again_locally():
    """Run on its own with `fresh_run`'s options, a cached task's body runs every time."""
    options = fresh_run(probe.echo, "local")
    await run_alone(probe.echo, options, read=read())
    await run_alone(probe.echo, options, read=read())
    assert probe.RUNS == ["s1", "s1"]


def test_fresh_run_options_by_where_a_task_runs():
    """A cluster refreshes the cached result; a workflow keeps the run as it is."""
    assert fresh_run(probe.echo, "remote") == {"overwrite_cache": True}
    assert fresh_run(probe.echo_flow, "remote") == {}
    assert fresh_run(probe.echo_flow, "local") == {}


async def test_a_task_called_outside_a_run_just_runs():
    """Called directly, as the tasks tier and notebooks do, a cached task runs its body."""
    made = await probe.make_file("direct")
    assert made.cid.startswith("bafkrei")
    assert Path(made.path.path).read_text() == "direct 1"
    assert await probe.echo(read=read(), label="x") == "s1/x"
    assert probe.RUNS == ["direct", "s1"]


async def test_optional_asset_input_is_cached_whole():
    """An optional asset (a union) is keyed on all of it, so an unchanged one hits, and
    an absent one is a call of its own."""
    assert await run(probe.echo_optional_flow, read=read()) == "s1"
    assert await run(probe.echo_optional_flow, read=read()) == "s1"
    assert await run(probe.echo_optional_flow) == "none"
    assert await run(probe.echo_optional_flow) == "none"
    assert probe.RUNS == ["optional", "optional"]
