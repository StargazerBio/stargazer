"""Tests for the run-location control and `dispatch`."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import flyte
import flyte._initialize as flyte_init
import marimo as mo
import pytest
from flyte._initialize import get_init_config, init_config_context
from flyte._internal.resolvers.default import DefaultTaskResolver

import stargazer.tasks.general.samtools as samtools_tasks
from stargazer import config, images
from stargazer.assets import Reference
from stargazer.notebooks.ui import dispatch, run_location
from stargazer.tasks.general.samtools import samtools_faidx

env = flyte.TaskEnvironment(name="ui_test")


@env.task
async def add_one(x: int) -> int:
    """Return `x + 1`."""
    return x + 1


def _remote_run(stored, waited=None):
    """A remote run handle whose one output is stored as the text `stored`.

    Like a real one, it decodes outputs only into the types the caller asks for
    (`typed_outputs`); its schema-guessed `outputs()` are look-alikes without the
    real class's methods. Outputs are refused until `waited` is non-empty.
    """
    waited = [True] if waited is None else waited

    async def wait():
        """Mark the run finished."""
        waited.append(True)

    async def typed_outputs(types):
        """Decode each stored output into the type asked for it."""
        if not waited:
            raise RuntimeError("Action is not in a terminal state")
        return {name: kind(stored) for name, kind in types.items()}

    return SimpleNamespace(
        url="https://console/runs/test",
        wait=SimpleNamespace(aio=wait),
        typed_outputs=SimpleNamespace(aio=typed_outputs),
    )


@pytest.fixture(autouse=True)
def durable_store(monkeypatch, tmp_path):
    """Keep execution journals isolated and default remote lookup to absent."""
    from connectrpc.code import Code
    from connectrpc.errors import ConnectError
    from flyte.remote import Run

    async def missing(name):
        """Only a missing remote execution permits a new submission."""
        raise ConnectError(Code.NOT_FOUND, "missing")

    monkeypatch.setenv("STARGAZER_STORE_ROOT", str(tmp_path / "store"))
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=missing))


def _record_modes(monkeypatch, runner_for):
    """Patch `flyte.with_runcontext` to log each mode, then defer to `runner_for`."""
    modes = []

    def with_runcontext(mode=None, **kwargs):
        """Log the mode asked for."""
        modes.append(mode)
        return runner_for(mode, **kwargs)

    monkeypatch.setattr(flyte, "with_runcontext", with_runcontext)
    return modes


async def test_dispatch_runs_on_this_machine_by_default(monkeypatch):
    """The control starts on this machine, and the task runs in-process."""
    modes = _record_modes(monkeypatch, flyte.with_runcontext)

    assert await dispatch(run_location(), add_one, x=1) == 2
    assert modes == ["local"]


async def test_an_sdk_task_on_this_machine_runs_in_the_kernel(monkeypatch, tmp_path):
    """On this machine an SDK task's body runs in this process, the notebook's own
    environment, so the `samtools` it calls is this process's."""
    commands = []

    async def samtools(cmd, **kwargs):
        """Stand in for the kernel's samtools: write the index it would."""
        commands.append(cmd[:2])
        Path(cmd[-1]).write_text("chrT\t20\t6\t10\t11\n")

    monkeypatch.setattr(samtools_tasks, "run", samtools)
    fasta = tmp_path / "tiny.fa"
    fasta.write_text(">chrT\nACGTACGTAC\nGTACGTACGT\n")
    ref = await Reference.store(fasta, build="tiny")

    index = await dispatch(run_location(), samtools_faidx, ref=ref)

    assert commands == [["samtools", "faidx"]]
    assert Path(await index.fetch()).read_text() == "chrT\t20\t6\t10\t11\n"


async def test_dispatch_runs_on_the_cluster_when_picked(monkeypatch):
    """Picking the cluster submits a remote run and returns its output once done,
    as the type the task declares."""
    submitted = []
    run = _remote_run("7", waited=[])

    async def submit(task, **inputs):
        """Record what was submitted and hand back the run."""
        submitted.append((task, inputs))
        return run

    modes = _record_modes(
        monkeypatch, lambda mode, **_: SimpleNamespace(run=SimpleNamespace(aio=submit))
    )
    where = mo.ui.radio(options=run_location().options, value="On the cluster")

    assert await dispatch(where, add_one, x=1) == 7
    assert modes == ["remote"]
    assert submitted == [(add_one, {"x": 1})]


async def test_cluster_run_bundles_from_where_the_task_was_imported(
    monkeypatch, tmp_path
):
    """A task from a top-level module outside the package, as a workspace notebook's
    are, goes to the cluster with its own directory as the code bundle's root."""
    (tmp_path / "my_notebook.py").write_text(
        "import flyte\n"
        "env = flyte.TaskEnvironment(name='ui_test_workspace')\n"
        "@env.task\n"
        "async def double(x: int) -> int:\n"
        "    return 2 * x\n"
    )
    spec = importlib.util.spec_from_file_location(
        "my_notebook", tmp_path / "my_notebook.py"
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "my_notebook", module)
    spec.loader.exec_module(module)
    submitted = []

    async def submit(task, **inputs):
        """Record the bundle root and the loader args a submission would record."""
        root = get_init_config().root_dir
        submitted.append((root, DefaultTaskResolver().loader_args(task, root)))
        return _remote_run("4")

    _record_modes(
        monkeypatch, lambda mode, **_: SimpleNamespace(run=SimpleNamespace(aio=submit))
    )
    where = mo.ui.radio(options=run_location().options, value="On the cluster")

    assert await dispatch(where, module.double, x=2) == 4
    assert submitted == [(tmp_path, ["mod", "my_notebook", "instance", "double"])]


async def _bundle_root_of(monkeypatch, task, root):
    """The code bundle's root a cluster dispatch of `task` submits with, given
    `root` as the one `init_flyte()` set."""
    roots = []

    async def submit(task, **inputs):
        """Record the bundle root the submission sees."""
        roots.append(get_init_config().root_dir)
        return _remote_run("chrT")

    _record_modes(
        monkeypatch, lambda mode, **_: SimpleNamespace(run=SimpleNamespace(aio=submit))
    )
    where = mo.ui.radio(options=run_location().options, value="On the cluster")
    with init_config_context(get_init_config().replace(root_dir=root)):
        await dispatch(
            where, task, ref=Reference(path="s3://bucket/tiny.fa", build="tiny")
        )
    return roots


async def test_an_installed_sdk_task_bundles_from_init_flytes_root(
    monkeypatch, tmp_path
):
    """With the SDK installed, a task imported from it keeps the root `init_flyte()`
    set, the running notebook's folder: its module is in site-packages, which Flyte
    never bundles, and in the task's image already."""
    monkeypatch.setattr(images, "PROJECT_ROOT", tmp_path)
    workspace = tmp_path / "workspace"

    assert await _bundle_root_of(monkeypatch, samtools_faidx, workspace) == [workspace]


async def test_a_checkout_sdk_task_bundles_from_the_checkouts_source(
    monkeypatch, tmp_path
):
    """From a checkout, a task imported from the SDK carries the checkout's source."""
    source = Path(config.__file__).resolve().parents[1]

    assert await _bundle_root_of(monkeypatch, samtools_faidx, tmp_path) == [source]


async def test_dispatch_initializes_flyte_when_nothing_has(monkeypatch):
    """A notebook that never called `init_flyte()` dispatches all the same:
    the first dispatch initializes Flyte, the way `init_flyte()` does."""
    monkeypatch.setattr(flyte_init, "_init_config", None)

    assert await dispatch(run_location(), add_one, x=1) == 2
    assert flyte_init.is_initialized()


async def test_dispatch_keeps_an_initialization_already_made(monkeypatch):
    """A notebook that initialized Flyte itself keeps its own configuration."""
    own = get_init_config().replace(project="my-own-project")
    monkeypatch.setattr(flyte_init, "_init_config", own)

    await dispatch(run_location(), add_one, x=1)

    assert get_init_config().project == "my-own-project"


async def test_remote_dispatch_recovers_after_wait_is_interrupted(
    monkeypatch, tmp_path
):
    """A fresh caller reuses the accepted run, including its typed output."""
    import asyncio

    from connectrpc.code import Code
    from connectrpc.errors import ConnectError
    from flyte.remote import Run

    monkeypatch.setenv("STARGAZER_STORE_ROOT", str(tmp_path / "store"))
    monkeypatch.setenv("SG_NOTEBOOK_PATH", str(tmp_path / "analysis.py"))
    (tmp_path / "analysis.py").write_text("# analysis\n")
    accepted = {}
    submissions = []
    interrupted = True

    async def lookup(name):
        """The backend retains accepted runs across notebook processes."""
        if name not in accepted:
            raise ConnectError(Code.NOT_FOUND, "missing")
        return accepted[name]

    async def wait():
        """Simulate eviction while the notebook waits for a surviving run."""
        nonlocal interrupted
        if interrupted:
            interrupted = False
            raise asyncio.CancelledError

    def runner(mode=None, name=None, **kwargs):
        """Accept a named submission and return its remote handle."""

        async def submit(task, **inputs):
            submissions.append(name)
            handle = _remote_run("7")
            handle.name = name
            handle.url = "https://console/runs/" + str(name)
            handle.wait = SimpleNamespace(aio=wait)
            accepted[name] = handle
            return handle

        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    monkeypatch.setattr(flyte, "with_runcontext", runner)
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    where = mo.ui.radio(options=run_location().options, value="On the cluster")
    import pytest

    with pytest.raises(asyncio.CancelledError):
        await dispatch(where, add_one, x=1)
    assert await dispatch(where, add_one, x=1) == 7
    assert len(submissions) == 1
    records = list((tmp_path / "store").glob("users/local/notebook-runs/nb-*.json"))
    assert len(records) == 1
    import json

    assert json.loads(records[0].read_text())["run_name"] == submissions[0]
    assert await dispatch(where, add_one, execution_key="repeat", x=1) == 7
    assert len(set(submissions)) == 2


async def test_resume_uses_journal_when_widgets_restore_defaults(monkeypatch):
    """An accepted run is recovered even when the reopened widget has another value."""
    from connectrpc.code import Code
    from connectrpc.errors import ConnectError
    from flyte.remote import Run

    accepted = {}
    submitted = []

    async def lookup(name):
        if name not in accepted:
            raise ConnectError(Code.NOT_FOUND, "missing")
        return accepted[name]

    def runner(mode=None, name=None, **kwargs):
        async def submit(task, **inputs):
            submitted.append(inputs)
            accepted[name] = _remote_run(str(inputs["x"] + 1))
            return accepted[name]

        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    monkeypatch.setattr(flyte, "with_runcontext", runner)
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    remote = mo.ui.radio(options=run_location().options, value="On the cluster")
    resume = mo.ui.radio(options=run_location().options, value="Resume latest workflow")
    assert await dispatch(remote, add_one, x=6) == 7
    assert await dispatch(resume, add_one, x=0) == 7
    assert submitted == [{"x": 6}]


async def test_lost_submission_response_recovers_without_another_launch(monkeypatch):
    """Backend acceptance is authoritative when its response never reaches the notebook."""
    from connectrpc.code import Code
    from connectrpc.errors import ConnectError
    from flyte.remote import Run

    accepted = {}
    submissions = []

    async def lookup(name):
        if name not in accepted:
            raise ConnectError(Code.NOT_FOUND, "missing")
        return accepted[name]

    def runner(mode=None, name=None, **kwargs):
        async def submit(task, **inputs):
            submissions.append(name)
            accepted[name] = _remote_run("7")
            raise ConnectError(Code.UNAVAILABLE, "response lost")

        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    monkeypatch.setattr(flyte, "with_runcontext", runner)
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    remote = mo.ui.radio(options=run_location().options, value="On the cluster")
    with pytest.raises(ConnectError, match="response lost"):
        await dispatch(remote, add_one, x=6)
    assert await dispatch(remote, add_one, x=6) == 7
    assert len(submissions) == 1


def test_local_input_bytes_and_names_both_affect_execution_identity(tmp_path):
    """Different observable file inputs never share an execution accidentally."""
    from flyte.io import File

    from stargazer.notebooks.runs import _input_identity

    path = tmp_path / "reads.fq"
    path.write_text("AAA")
    first = _input_identity(File(path=str(path), name="sample-A"))
    assert first != _input_identity(File(path=str(path), name="sample-B"))
    before = _input_identity(path)
    path.write_text("CCC")
    assert before != _input_identity(path)
    assert first != _input_identity(File(path=str(path), name="sample-A"))


def test_hosted_notebook_defaults_to_recovery(monkeypatch):
    """Reloading a hosted notebook never silently changes a cluster run to local."""
    monkeypatch.setenv("SG_NOTEBOOK_PATH", "/workspace/analysis.py")
    assert run_location().value == "resume"
