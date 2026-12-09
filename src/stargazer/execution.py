"""
### Await Flyte runs and restore their declared output types.

spec: [docs/architecture/mcp-server.md](../architecture/mcp-server.md)
"""

from typing import Any

import flyte


async def collect_outputs(
    run, task: flyte.TaskTemplate, *, local: bool = False
) -> dict[str, Any]:
    """Wait without blocking the event loop and return outputs by name.

    Local runs already hold native objects. Remote outputs need the task's
    declared types to retain asset methods and metadata serialization. A
    remote run that didn't succeed raises its own failure, since waiting on it
    returns normally and it has no outputs to read.
    """
    await run.wait.aio()
    if local:
        return (await run.outputs.aio()).named_outputs
    await run.raise_for_status.aio()
    return await run.typed_outputs.aio(task.native_interface.outputs)
