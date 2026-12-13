"""Tests for the run-location control and `dispatch`."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import flyte
import flyte._initialize as flyte_init
import marimo as mo
import pytest
from conftest import fake_run
from flyte._initialize import get_init_config, init_config_context
from flyte._internal.resolvers.default import DefaultTaskResolver
from flyte.models import ActionPhase
from flyte.remote import Run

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


def _remote_run(stored, task_name="ui_test.add_one"):
    """A remote run handle whose one output is stored as the text `stored`.

    Outputs decode only into the types the caller asks for, as a real run's do.
    """
    run = fake_run(lambda types: {name: kind(stored) for name, kind in types.items()})
    run.action = SimpleNamespace(task_name=task_name)
    run.url = "https://console/runs/existing"
    return run


@pytest.fixture
def cluster():
    """The run-location control, set to the cluster."""
    return mo.ui.radio(options=run_location().options, value="On the cluster")


def _submits(monkeypatch, submit):
    """Patch `flyte.with_runcontext` so a run's `run.aio` is `submit`."""
    return _record_modes(
        monkeypatch, lambda mode, **_: SimpleNamespace(run=SimpleNamespace(aio=submit))
    )


def _prior_runs(monkeypatch, *runs):
    """Make `Run.listall` yield `runs`, and log the filters it was asked with."""
    asked = []

    async def listall(**kwargs):
        """Yield the runs a label lookup finds."""
        asked.append(kwargs)
        for run in runs:
            yield run

    monkeypatch.setattr(Run, "listall", SimpleNamespace(aio=listall))
    return asked


@pytest.fixture(autouse=True)
def no_prior_runs(monkeypatch):
    """Cluster dispatches find no run to recover unless a test says otherwise."""
    _prior_runs(monkeypatch)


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


async def test_dispatch_runs_on_the_cluster_when_picked(monkeypatch, cluster):
    """Picking the cluster submits a remote run and returns its output once done,
    as the type the task declares."""
    submitted = []
    run = _remote_run("7")

    async def submit(task, **inputs):
        """Record what was submitted and hand back the run."""
        submitted.append((task, inputs))
        return run

    modes = _submits(monkeypatch, submit)

    assert await dispatch(cluster, add_one, x=1) == 7
    assert modes == ["remote"]
    assert submitted == [(add_one, {"x": 1})]


async def test_cluster_run_bundles_from_where_the_task_was_imported(
    monkeypatch, tmp_path, cluster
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

    _submits(monkeypatch, submit)

    assert await dispatch(cluster, module.double, x=2) == 4
    assert submitted == [(tmp_path, ["mod", "my_notebook", "instance", "double"])]


async def _bundle_root_of(monkeypatch, cluster, task, root):
    """The code bundle's root a cluster dispatch of `task` submits with, given
    `root` as the one `init_flyte()` set."""
    roots = []

    async def submit(task, **inputs):
        """Record the bundle root the submission sees."""
        roots.append(get_init_config().root_dir)
        return _remote_run("chrT")

    _submits(monkeypatch, submit)
    with init_config_context(get_init_config().replace(root_dir=root)):
        await dispatch(cluster, task, ref=None)
    return roots


async def test_an_installed_sdk_task_bundles_from_init_flytes_root(
    monkeypatch, tmp_path, cluster
):
    """With the SDK installed, a task imported from it keeps the root `init_flyte()`
    set, the running notebook's folder: its module is in site-packages, which Flyte
    never bundles, and in the task's image already."""
    monkeypatch.setattr(images, "PROJECT_ROOT", tmp_path)
    workspace = tmp_path / "workspace"

    assert await _bundle_root_of(monkeypatch, cluster, samtools_faidx, workspace) == [
        workspace
    ]


async def test_a_checkout_sdk_task_bundles_from_the_checkouts_source(
    monkeypatch, tmp_path, cluster
):
    """From a checkout, a task imported from the SDK carries the checkout's source."""
    source = Path(config.__file__).resolve().parents[1]

    assert await _bundle_root_of(monkeypatch, cluster, samtools_faidx, tmp_path) == [
        source
    ]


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


async def test_attach_uses_native_run_lookup_without_submission(monkeypatch, cluster):
    """A restarted notebook retrieves a selected run and its declared output type."""
    looked_up = []

    async def lookup(name):
        """Return the execution that already exists on the backend."""
        looked_up.append(name)
        return _remote_run("7")

    def unexpected_submission(*args, **kwargs):
        """Attachment must not start another execution."""
        raise AssertionError("Attaching submitted another run")

    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    monkeypatch.setattr(flyte, "with_runcontext", unexpected_submission)
    assert await dispatch(cluster, add_one, run_name="existing-run") == 7
    assert looked_up == ["existing-run"]


def test_run_location_is_fixed_to_the_cluster_when_a_run_name_is_given(monkeypatch):
    """Attaching is remote only, so `--run-name` leaves no other choice."""
    monkeypatch.setattr(mo, "cli_args", lambda: {"run-name": "existing-run"})

    where = run_location()

    assert where.value == "remote"
    assert list(where.options) == ["On the cluster"]


def test_run_location_starts_on_this_machine_without_a_run_name(monkeypatch):
    """Other CLI args leave the control as it is."""
    monkeypatch.setattr(mo, "cli_args", lambda: {"run": True})

    where = run_location()

    assert where.value == "local"
    assert list(where.options) == ["On this machine", "On the cluster"]


async def test_dispatch_attaches_to_the_run_name_from_the_cli_args(monkeypatch):
    """With `--run-name`, dispatch attaches by that name and submits nothing."""
    looked_up = []

    async def lookup(name):
        """Return the execution that already exists on the backend."""
        looked_up.append(name)
        return _remote_run("7")

    def unexpected_submission(*args, **kwargs):
        """Attachment must not start another execution."""
        raise AssertionError("Attaching submitted another run")

    monkeypatch.setattr(mo, "cli_args", lambda: {"run-name": "cli-run"})
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    monkeypatch.setattr(flyte, "with_runcontext", unexpected_submission)

    assert await dispatch(run_location(), add_one) == 7
    assert looked_up == ["cli-run"]


async def test_cli_run_name_ignores_the_notebooks_task_inputs(monkeypatch):
    """A notebook passes its inputs on every dispatch; the attached run keeps its own."""

    async def lookup(name):
        """Return the execution that already exists on the backend."""
        return _remote_run("7")

    monkeypatch.setattr(mo, "cli_args", lambda: {"run-name": "cli-run"})
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))

    assert await dispatch(run_location(), add_one, x=99) == 7


async def test_cli_run_name_refuses_a_run_of_another_task(monkeypatch):
    """A notebook dispatching several tasks can't get one run's outputs for another."""

    async def lookup(name):
        """Return a run of a different task."""
        return _remote_run("7", task_name="ui_test.other_task")

    monkeypatch.setattr(mo, "cli_args", lambda: {"run-name": "cli-run"})
    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))

    with pytest.raises(ValueError) as error:
        await dispatch(run_location(), add_one)
    assert str(error.value) == (
        "Run cli-run is a run of ui_test.other_task, not ui_test.add_one."
    )


async def test_attach_does_not_turn_a_lookup_failure_into_a_new_run(
    monkeypatch, cluster
):
    """A missing/inaccessible selected execution is an error, not a new analysis."""

    async def lookup(name):
        """The selected run cannot be retrieved."""
        raise RuntimeError("Run is inaccessible")

    def unexpected_submission(*args, **kwargs):
        """Attachment has no fallback launch."""
        raise AssertionError("Lookup failure started a run")

    monkeypatch.setattr(Run, "get", SimpleNamespace(aio=lookup))
    monkeypatch.setattr(flyte, "with_runcontext", unexpected_submission)
    with pytest.raises(RuntimeError, match="Run is inaccessible"):
        await dispatch(cluster, add_one, run_name="existing-run")


async def test_attach_rejects_new_inputs_instead_of_silently_ignoring_them(cluster):
    """Existing runs use their recorded inputs; changing parameters is a new run."""
    with pytest.raises(ValueError, match="omit task inputs"):
        await dispatch(cluster, add_one, run_name="existing-run", x=99)


async def test_hosted_submission_is_labeled_and_linked_before_wait(
    monkeypatch, cluster
):
    """The backend can find this notebook's runs even if its waiting process is lost."""
    monkeypatch.setenv("SG_NOTEBOOK_PATH", "/workspace/analysis/analysis.py")
    submitted = []
    displayed = []
    run = _remote_run("7")
    finish = run.wait.aio

    async def wait():
        """The run link must already be rendered while the workflow is running."""
        assert len(displayed) == 1
        await finish()

    async def submit(task, **inputs):
        """Hand back the ordinary Flyte run handle."""
        return run

    def runner(**kwargs):
        """Capture native launch settings, including the notebook label."""
        submitted.append(kwargs)
        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    run.wait = SimpleNamespace(aio=wait)
    monkeypatch.setattr(flyte, "with_runcontext", runner)
    monkeypatch.setattr(mo.output, "append", displayed.append)
    assert await dispatch(cluster, add_one, x=6) == 7
    assert len(submitted) == 1
    assert submitted[0]["mode"] == "remote"
    assert submitted[0]["labels"].pop("stargazer-run")
    assert submitted[0]["labels"] == {"stargazer-notebook": "analysis"}


def _labels_of_submission(monkeypatch):
    """Patch `flyte.with_runcontext` to log the labels each submission carries."""
    labels = []

    async def submit(task, **inputs):
        """Hand back a finished run."""
        return _remote_run("7")

    def runner(**kwargs):
        """Log the labels."""
        labels.append(kwargs["labels"])
        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    monkeypatch.setattr(flyte, "with_runcontext", runner)
    return labels


@pytest.mark.parametrize(
    "phase", [ActionPhase.RUNNING, ActionPhase.QUEUED, ActionPhase.SUCCEEDED]
)
async def test_redispatch_attaches_to_the_run_under_its_key(
    monkeypatch, cluster, phase
):
    """Re-running a cell finds the run its inputs already started, whether it is
    still going or has finished, and returns its output without submitting."""
    labels = _labels_of_submission(monkeypatch)
    assert await dispatch(cluster, add_one, x=1) == 7
    key = labels[0]["stargazer-run"]
    labels.clear()
    prior = _remote_run("9")
    prior.phase = phase
    asked = _prior_runs(monkeypatch, prior)

    assert await dispatch(cluster, add_one, x=1) == 9
    assert labels == []
    assert asked == [
        {
            "with_labels": {"stargazer-run": key},
            "sort_by": ("created_at", "desc"),
            "limit": 1,
        }
    ]


@pytest.mark.parametrize(
    "phase", [ActionPhase.FAILED, ActionPhase.ABORTED, ActionPhase.TIMED_OUT]
)
async def test_redispatch_recovers_a_failed_run(monkeypatch, cluster, phase):
    """A run under the key that did not finish is recovered, reusing its succeeded
    actions, under the same key; nothing is submitted fresh."""
    labels = _labels_of_submission(monkeypatch)
    await dispatch(cluster, add_one, x=1)
    key = labels[0]["stargazer-run"]
    labels.clear()
    failed = _remote_run("0")
    failed.phase = phase
    failed.name = "failed-run"
    _prior_runs(monkeypatch, failed)
    recovered = []

    async def rerun(name, recover):
        """Record the recovery and hand back the new run."""
        recovered.append((name, recover))
        return _remote_run("11")

    def runner(**kwargs):
        """Log the labels the recovered run carries."""
        labels.append(kwargs["labels"])
        return SimpleNamespace(rerun=SimpleNamespace(aio=rerun))

    monkeypatch.setattr(flyte, "with_runcontext", runner)

    assert await dispatch(cluster, add_one, x=1) == 11
    assert recovered == [("failed-run", True)]
    assert labels == [{"stargazer-run": key}]


async def test_run_key_follows_the_task_and_its_inputs(monkeypatch, cluster):
    """Same inputs, same key; other inputs, another."""
    labels = _labels_of_submission(monkeypatch)
    await dispatch(cluster, add_one, x=1)
    await dispatch(cluster, add_one, x=1)
    await dispatch(cluster, add_one, x=2)
    keys = [label["stargazer-run"] for label in labels]
    assert keys[0] == keys[1]
    assert keys[0] != keys[2]
    assert len(keys[0]) == 32


def _asked_options(monkeypatch, run):
    """Patch `flyte.with_runcontext` to log the options each run is started with."""
    asked = []

    async def submit(task, **inputs):
        """Hand back `run`."""
        return run

    def with_runcontext(mode=None, **options):
        """Log the mode and options asked for."""
        asked.append((mode, options))
        return SimpleNamespace(run=SimpleNamespace(aio=submit))

    monkeypatch.setattr(flyte, "with_runcontext", with_runcontext)
    return asked


def _local_run(value):
    """A finished local run whose one output is `value`."""

    async def wait():
        """Already finished."""

    async def outputs():
        """The run's outputs, native as a local run's are."""
        return SimpleNamespace(named_outputs={"o0": value})

    return SimpleNamespace(
        wait=SimpleNamespace(aio=wait), outputs=SimpleNamespace(aio=outputs)
    )


async def test_a_cached_task_dispatched_here_runs_without_its_stored_result(
    monkeypatch,
):
    """A cached SDK task runs again on this machine instead of returning a stored result."""
    asked = _asked_options(monkeypatch, _local_run("done"))

    assert await dispatch(run_location(), samtools_faidx, ref=Reference()) == "done"
    assert asked == [("local", {"disable_run_cache": True})]


async def test_a_cached_task_dispatched_to_the_cluster_refreshes_its_stored_result(
    monkeypatch, cluster
):
    """A cached SDK task on the cluster runs again and refreshes the cache."""
    asked = _asked_options(monkeypatch, _remote_run("7"))

    await dispatch(cluster, samtools_faidx, ref=Reference())
    assert [(mode, sorted(options)) for mode, options in asked] == [
        ("remote", ["labels", "overwrite_cache"])
    ]


async def test_a_task_that_isnt_cached_is_dispatched_as_before(monkeypatch):
    """A workflow or any uncached task keeps the run as it was."""
    asked = _asked_options(monkeypatch, _local_run(2))

    assert await dispatch(run_location(), add_one, x=1) == 2
    assert asked == [("local", {})]
