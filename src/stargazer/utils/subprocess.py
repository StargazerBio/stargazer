"""
### Subprocess utilities for running external commands.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import asyncio
import os
import shlex
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from stargazer.config import logger


async def run(
    cmd: Sequence[Any],
    cwd: Path | str | None = None,
) -> tuple[str, str]:
    """
    Run a command as a subprocess and capture output.

    Args:
        cmd: Command and arguments. Non-string types (Path, int, etc.) will be
             converted to strings automatically.
        cwd: Working directory for the command (optional)

    Returns:
        Tuple of (stdout, stderr) as strings

    Raises:
        RuntimeError: If the command exits with a non-zero return code
    """
    str_cmd = [str(arg) for arg in cmd]

    logger.info(f"Running: {shlex.join(str_cmd)}")

    process = await asyncio.create_subprocess_exec(
        *str_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(cwd) if cwd else None,
    )

    stdout, stderr = await process.communicate()

    if process.returncode != 0:
        stdout_str = stdout.decode("utf-8").strip()
        stderr_str = stderr.decode("utf-8").strip()

        error_parts = [f"Command {str_cmd[0]} failed with code {process.returncode}:"]
        if stderr_str:
            error_parts.append(f"stderr:\n{stderr_str}")
        if stdout_str:
            error_parts.append(f"stdout:\n{stdout_str}")

        raise RuntimeError("\n".join(error_parts))

    return stdout.decode("utf-8"), stderr.decode("utf-8")


async def run_pipeline(
    producer: Sequence[Any],
    consumer: Sequence[Any],
    output: Path,
    cwd: Path | str | None = None,
) -> None:
    """Pipe two commands to a file, checking both exit statuses."""
    commands = [[str(arg) for arg in cmd] for cmd in (producer, consumer)]
    logger.info(f"Running: {shlex.join(commands[0])} | {shlex.join(commands[1])}")
    processes = []
    try:
        with Path(output).open("wb") as destination:  # noqa: ASYNC230 — children need an OS file descriptor
            read_fd, write_fd = os.pipe()
            try:
                processes.append(
                    await asyncio.create_subprocess_exec(
                        *commands[0],
                        stdout=write_fd,
                        stderr=asyncio.subprocess.PIPE,
                        cwd=cwd,
                    )
                )
                processes.append(
                    await asyncio.create_subprocess_exec(
                        *commands[1],
                        stdin=read_fd,
                        stdout=destination,
                        stderr=asyncio.subprocess.PIPE,
                        cwd=cwd,
                    )
                )
            finally:
                os.close(read_fd)
                os.close(write_fd)
            results = await asyncio.gather(*(p.communicate() for p in processes))
        for command, process, (_, stderr) in zip(
            commands, processes, results, strict=True
        ):
            if process.returncode:
                raise RuntimeError(
                    f"Command {command[0]} failed with code {process.returncode}:\n"
                    f"{stderr.decode(errors='replace').strip()}"
                )
    finally:
        unfinished = [p for p in processes if p.returncode is None]
        for process in unfinished:
            process.kill()
        await asyncio.gather(*(p.communicate() for p in unfinished))
