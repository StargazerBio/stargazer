"""Tests for task caching, through real local-mode Flyte runs of tiny tasks.

A cache hit shows only as a body that didn't run, so each task in
`cache_probe` appends to `RUNS` when it does. Local mode keeps its cache in
the isolated per-test database (`isolated_flyte_cache`).
"""

import dataclasses
import shutil
from pathlib import Path

import flyte
import pytest
from flyte._cache.cache import VersionParameters
from flyte.io import File

import stargazer
import stargazer.utils.storage as _storage
from stargazer.assets import R1, Asset
from stargazer.caching import (
    VerifiedOutputsTask,
    cache_enabled,
    fresh_run,
    task_cache,
)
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
def tree(tmp_path):
    """A copy of the package's assets/, utils/ and a domain's env.py and lock.

    `version(salt)` is what the cache policy returns for a task whose module is
    `module.py` beside them.
    """
    package = tmp_path / "tree" / "stargazer"
    for folder in ("assets", "utils"):
        shutil.copytree(
            Path(stargazer.__file__).parent / folder,
            package / folder,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    domain = package / "tasks" / "d"
    domain.mkdir(parents=True)
    env = domain / "env.py"
    env.write_text("env = 1\n")
    (domain / "env.py.pixi.lock").write_text("lock 1\n")
    module = domain / "module.py"
    module.write_text("def task(): ...\n")
    (domain / "shared.py").write_text("flags = 1\n")

    def version(salt: str = "") -> str:
        import importlib.util

        spec = importlib.util.spec_from_file_location("module", module)
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        cache = dataclasses.replace(task_cache(env), salt=salt)
        return cache.get_version(VersionParameters(func=loaded.task))

    version.package = package
    version.domain = domain
    return version


def test_version_is_stable(tree):
    """The same sources give the same version, and a salt gives another."""
    assert tree() == tree()
    assert tree("gone-cid") != tree()


def test_version_follows_the_lock(tree):
    """A new lock is a tool upgrade."""
    before = tree()
    (tree.domain / "env.py.pixi.lock").write_text("lock 2\n")
    assert tree() != before


def test_version_follows_a_helper(tree):
    """A change to a module under utils/ or assets/ changes what tasks do."""
    before = tree()
    helper = tree.package / "utils" / "cid.py"
    helper.write_text(helper.read_text() + "\n# changed\n")
    changed_utils = tree()
    assert changed_utils != before
    asset = tree.package / "assets" / "asset.py"
    asset.write_text(asset.read_text() + "\n# changed\n")
    assert tree() != changed_utils


def test_version_follows_the_task_module_and_env(tree):
    """The task's own file and the domain's env.py are in the version."""
    before = tree()
    (tree.domain / "module.py").write_text("def task(): return 1\n")
    after_module = tree()
    assert after_module != before
    (tree.domain / "env.py").write_text("env = 2\n")
    assert tree() != after_module


def test_version_follows_a_module_beside_the_task(tree):
    """A body two tasks share, in a module of its own, is their code too."""
    before = tree()
    (tree.domain / "shared.py").write_text("flags = 2\n")
    assert tree() != before


def test_a_pods_partial_bundle_gives_the_submitters_version(
    tree, tmp_path, monkeypatch
):
    """Flyte ships a checkout's loaded modules alone; the image holds the package."""
    submitted = tree()
    installed = tmp_path / "site-packages" / "stargazer"
    shutil.copytree(tree.package, installed)
    (tree.domain / "env.py.pixi.lock").unlink()
    (tree.domain / "shared.py").unlink()
    (tree.package / "utils" / "pinata.py").unlink()
    monkeypatch.setattr("stargazer.caching._installed_package", lambda: installed)
    assert tree() == submitted


def test_version_ignores_where_the_tree_is(tree, tmp_path):
    """A checkout and an installed package at other paths agree."""
    moved = tmp_path / "elsewhere"
    shutil.copytree(tree.package.parent, moved)
    other = moved / "stargazer"
    import importlib.util

    module = other / "tasks" / "d" / "module.py"
    spec = importlib.util.spec_from_file_location("module", module)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    cache = task_cache(other / "tasks" / "d" / "env.py")
    assert cache.get_version(VersionParameters(func=loaded.task)) == tree()


def test_version_follows_owner_store_and_salt(tree, monkeypatch):
    """Results are per store and per owner, and a salt starts a new set."""
    monkeypatch.setenv("STARGAZER_STORE_ROOT", "/store/a")
    monkeypatch.setenv("STARGAZER_OWNER", "alice")
    base = tree()
    monkeypatch.setenv("STARGAZER_OWNER", "bob")
    other_owner = tree()
    monkeypatch.setenv("STARGAZER_OWNER", "alice")
    monkeypatch.setenv("STARGAZER_STORE_ROOT", "/store/b")
    other_store = tree()
    assert len({base, other_owner, other_store}) == 3


# --- a hit whose file is gone ------------------------------------------


async def test_hit_whose_file_was_deleted_runs_again_and_is_then_cached():
    """A result that points at a deleted file runs again; the rerun is what hits next."""
    first = await run(probe.make_file_flow, name="a")
    assert Path(first).read_text() == "a 1"
    Path(first).unlink()

    second = await run(probe.make_file_flow, name="a")
    assert second != first
    assert Path(second).read_text() == "a 2"
    assert probe.RUNS == ["a", "a"]

    third = await run(probe.make_file_flow, name="a")
    assert third == second
    assert probe.RUNS == ["a", "a"]


async def test_deleted_again_after_the_rerun_runs_again():
    """Deleting the rerun's file as well still ends in a file that exists."""
    first = await run(probe.make_file_flow, name="a")
    Path(first).unlink()
    second = await run(probe.make_file_flow, name="a")
    Path(second).unlink()
    third = await run(probe.make_file_flow, name="a")
    assert Path(third).read_text() == "a 3"
    assert probe.RUNS == ["a", "a", "a"]


async def test_a_file_that_is_the_same_bytes_each_time_can_be_deleted_any_number_of_times():
    """Each deletion costs one run, however many came before it."""
    for _ in range(8):
        path = Path(await run(probe.make_same_file_flow, name="s"))
        assert path.read_text() == "s"
        path.unlink()
    assert probe.RUNS == ["s"] * 8


async def test_fresh_run_returning_a_missing_file_raises():
    """A task that returns a file that isn't there fails instead of looping."""
    with pytest.raises(Exception, match="never.txt"):
        await run(probe.make_lost_file_flow, name="x")
    assert probe.RUNS == ["x"] * 3


async def test_hit_whose_index_row_is_gone_runs_again():
    """A result still in the store but not in the index can't be found, so it's made again."""
    path = await run(probe.make_same_file_flow, name="s")
    client = _storage.get_client()
    [row] = await client.query({"sample_id": "s"})
    await client.index.delete(row["cid"])
    assert Path(path).exists()

    assert await run(probe.make_same_file_flow, name="s") == path
    assert [r["cid"] for r in await client.query({"sample_id": "s"})] == [row["cid"]]
    assert probe.RUNS == ["s", "s"]


async def test_uncached_task_returns_what_it_returns():
    """With the cache off the task is called once, whatever it returns."""
    result = await run(probe.make_lost_file_uncached_flow, name="x")
    assert result.endswith("never.txt")
    assert probe.RUNS == ["x"]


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


async def test_override_keeps_the_check():
    """A task with a changed setting is still the same kind of task, and still runs."""
    resized = probe.echo.override(short_name="renamed")
    assert isinstance(resized, VerifiedOutputsTask)
    assert await resized.forward(read=read()) == "s1/"


async def test_optional_asset_input_is_cached_whole():
    """An optional asset (a union) is keyed on all of it, so an unchanged one hits, and
    an absent one is a call of its own."""
    assert await run(probe.echo_optional_flow, read=read()) == "s1"
    assert await run(probe.echo_optional_flow, read=read()) == "s1"
    assert await run(probe.echo_optional_flow) == "none"
    assert await run(probe.echo_optional_flow) == "none"
    assert probe.RUNS == ["optional", "optional"]
