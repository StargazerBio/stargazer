"""MCP execution must await Flyte and decode the declared output types."""

from types import SimpleNamespace

import pytest
from flyte.types import TypeEngine

from stargazer import server
from stargazer.assets import Reference
from stargazer.registry import TaskInfo


async def test_mcp_execution_awaits_and_restores_typed_outputs(monkeypatch):
    expected_type = TypeEngine.to_literal_type(Reference)
    literal = await TypeEngine.to_literal(
        Reference(cid="cid", build="T"), Reference, expected_type
    )
    waited = []

    async def wait():
        waited.append(True)

    async def typed_outputs(types):
        assert waited == [True]
        return {"o0": await TypeEngine.to_python_value(literal, types["o0"])}

    def synchronous(*args, **kwargs):
        raise AssertionError("Synchronous Flyte calls block the MCP event loop")

    async def raise_for_status():
        assert waited == [True]

    async def submit(task, **inputs):
        return SimpleNamespace(
            wait=SimpleNamespace(aio=wait),
            raise_for_status=SimpleNamespace(aio=raise_for_status),
            typed_outputs=SimpleNamespace(aio=typed_outputs),
        )

    synchronous.aio = submit
    monkeypatch.setattr(server.flyte, "run", synchronous)
    monkeypatch.setattr(
        server, "get_init_config", lambda: SimpleNamespace(client=object())
    )
    task = SimpleNamespace(native_interface=SimpleNamespace(outputs={"o0": Reference}))
    info = TaskInfo("test", "task", "test", [], [], task)
    assert await server._execute(info, {}) == {
        "cid": "cid",
        "uri": None,
        "name": None,
        "keyvalues": {"asset": "reference", "build": "T"},
    }


async def test_mcp_execution_also_returns_native_local_outputs():
    import flyte
    from flyte._initialize import get_init_config, init_config_context

    env = flyte.TaskEnvironment(name="execution_test")

    @env.task
    async def reference() -> Reference:
        """Return metadata without any external services."""
        return Reference(cid="local", build="T")

    info = TaskInfo("reference", "task", "test", [], [], reference)
    with init_config_context(get_init_config().replace(client=None)):
        assert await server._execute(info, {}) == {
            "cid": "local",
            "uri": None,
            "name": None,
            "keyvalues": {"asset": "reference", "build": "T"},
        }


async def test_a_failed_remote_run_raises_its_own_error():
    """A failed run's outputs don't exist, so its failure is what the caller sees."""
    from stargazer.execution import collect_outputs

    async def wait():
        """A failed run reaches a terminal phase like any other."""

    async def raise_for_status():
        raise RuntimeError("before deadline")

    async def typed_outputs(types):
        raise AssertionError("a failed run has no outputs to read")

    run = SimpleNamespace(
        wait=SimpleNamespace(aio=wait),
        raise_for_status=SimpleNamespace(aio=raise_for_status),
        typed_outputs=SimpleNamespace(aio=typed_outputs),
    )
    task = SimpleNamespace(native_interface=SimpleNamespace(outputs={"o0": Reference}))
    with pytest.raises(RuntimeError, match="^before deadline$"):
        await collect_outputs(run, task)
