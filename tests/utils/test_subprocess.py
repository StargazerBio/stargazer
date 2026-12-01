"""Tests for subprocess utilities."""

from pathlib import Path

import pytest

from stargazer.utils.subprocess import run


async def test_args_of_any_type_are_passed_as_strings(tmp_path):
    """A Path as the command or an argument, and an int, all reach the process."""
    lines = tmp_path / "lines.txt"
    lines.write_text("line 1\nline 2\nline 3\n")
    head = Path((await run(["which", "head"]))[0].strip())

    stdout, stderr = await run([head, "-n", 2, lines])

    assert (stdout, stderr) == ("line 1\nline 2\n", "")


@pytest.mark.parametrize("as_str", [False, True], ids=["path", "str"])
async def test_cwd_sets_the_working_directory(tmp_path, as_str):
    work = tmp_path / "work"
    work.mkdir()
    (work / "testfile.txt").write_text("content\n")

    stdout, _ = await run(["ls"], cwd=str(work) if as_str else work)

    assert stdout == "testfile.txt\n"


async def test_stderr_is_returned_on_success():
    assert await run(["sh", "-c", "echo out; echo err >&2"]) == ("out\n", "err\n")


async def test_failure_raises_with_the_exit_code_and_stderr():
    with pytest.raises(RuntimeError, match=r"failed with code 3[\s\S]*boom"):
        await run(["sh", "-c", "echo boom >&2; exit 3"])


async def test_pipeline_refuses_a_failed_producer(tmp_path):
    from stargazer.utils.subprocess import run_pipeline

    with pytest.raises(RuntimeError, match="code 7"):
        await run_pipeline(
            ["sh", "-c", "printf partial; echo boom >&2; exit 7"],
            ["cat"],
            tmp_path / "out",
        )


async def test_pipeline_treats_output_names_as_literal_paths(tmp_path):
    from stargazer.utils.subprocess import run_pipeline

    output = tmp_path / "a file; echo injected"
    await run_pipeline(["printf", "original"], ["cat"], output)
    assert output.read_bytes() == b"original"


async def test_pipeline_refuses_a_failed_consumer(tmp_path):
    from stargazer.utils.subprocess import run_pipeline

    with pytest.raises(RuntimeError, match="code 5"):
        await run_pipeline(
            ["printf", "data"], ["sh", "-c", "cat >/dev/null; exit 5"], tmp_path / "out"
        )
