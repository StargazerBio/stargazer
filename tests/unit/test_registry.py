"""Tests for the task registry."""

import importlib
import pkgutil
import types

import flyte

import stargazer.tasks
import stargazer.workflows
from stargazer.assets import R1, Alignment
from stargazer.registry import TaskRegistry


def _defined_task_names(package: types.ModuleType) -> set[str]:
    """Short names of the tasks defined in every module under `package`.

    A task a module only imports is left to the module that defines it.
    """
    names = set()
    for info in pkgutil.walk_packages(package.__path__, f"{package.__name__}."):
        module = importlib.import_module(info.name)
        names |= {
            obj.short_name
            for obj in vars(module).values()
            if hasattr(obj, "func") and obj.func.__module__ == info.name
        }
    return names


def test_discovery_finds_every_defined_task():
    """Every task defined under stargazer.tasks is registered, so none goes unexported."""
    reg = TaskRegistry()
    task_names = {t.name for t in reg.list_tasks(category="task")}

    defined = _defined_task_names(stargazer.tasks)
    assert {"bwa_mem", "qc_filter"} <= defined
    assert defined == task_names


def test_discovery_finds_every_defined_workflow():
    """Every workflow defined under stargazer.workflows is registered, so none goes unexported."""
    reg = TaskRegistry()
    wf_names = {t.name for t in reg.list_tasks(category="workflow")}

    defined = _defined_task_names(stargazer.workflows)
    assert {"prepare_reference", "scrna_clustering_pipeline"} <= defined
    assert defined == wf_names


def test_to_catalog_structure():
    """to_catalog describes a task's params (type, required) and outputs."""
    env = flyte.TaskEnvironment(name="catalog_test")

    @env.task
    async def align(r1: R1, read_group: dict[str, str] | None = None) -> Alignment:
        """Align one read file."""
        raise NotImplementedError

    reg = TaskRegistry()
    reg._tasks = {}
    reg._register("align", align, category="task")
    [entry] = reg.to_catalog()

    assert (entry["name"], entry["category"]) == ("align", "task")
    assert entry["description"] == "Align one read file."
    assert [(p["name"], p["required"]) for p in entry["params"]] == [
        ("r1", True),
        ("read_group", False),
    ]
    assert "R1" in entry["params"][0]["type"]
    assert entry["params"][1]["type"] == "dict[str, str] | NoneType"
    assert [o["name"] for o in entry["outputs"]] == ["o0"]
    assert "Alignment" in entry["outputs"][0]["type"]
