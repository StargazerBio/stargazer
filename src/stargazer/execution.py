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
    declared types to retain asset methods and metadata serialization.
    """
    await run.wait.aio()
    if local:
        return (await run.outputs.aio()).named_outputs
    return await run.typed_outputs.aio(task.native_interface.outputs)
