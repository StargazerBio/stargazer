"""Tests for `runtime/notebook_header.py`: `pin_python` and `use_image_sdk`, which fix up a notebook's header
for pixi's sandbox before the launch script starts marimo.

A header without a Python pin gets conda-forge's newest in pixi's sandbox,
which marimo's own packages may not be built for, and the kernel never starts.
A header that sources `stargazer-bio` only in `[tool.uv.sources]` gets the SDK
from PyPI there, since pixi doesn't read that table.
"""

import importlib.util
import re
import sys
import tomllib
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "sg_notebook_header",
    Path(__file__).resolve().parents[2] / "runtime" / "notebook_header.py",
)
notebook_header = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notebook_header)

HEADER = re.compile(r"(?m)^# /// script$\s(?P<content>(^#(| .*)$\s)+)^# ///$")

PIN = f"{sys.version_info.major}.{sys.version_info.minor}.*"
BODY = "import marimo\n\napp = marimo.App()\n"


def header(text: str) -> dict:
    """The notebook's PEP 723 header, parsed."""
    content = HEADER.search(text).group("content")
    return tomllib.loads(
        "".join(
            line[2:] if line.startswith("# ") else line[1:]
            for line in content.splitlines(keepends=True)
        )
    )


OLD_HEADER = (
    "# /// script\n"
    '# requires-python = ">=3.14"\n'
    "# dependencies = [\n"
    '#   "stargazer-bio",\n'
    "# ]\n"
    "#\n"
    "# [tool.uv.sources]\n"
    '# stargazer-bio = { path = "/stargazer", editable = true }\n'
    "# ///\n"
)


def test_an_old_uv_header_gains_a_python_pin_and_keeps_the_rest(tmp_path):
    """A header with no pixi table gets one before its close, other keys intact."""
    original = (
        "# /// script\n"
        '# requires-python = ">=3.14"\n'
        "# dependencies = [\n"
        '#   "stargazer-bio",\n'
        "# ]\n"
        "#\n"
        "# [tool.uv.sources]\n"
        '# stargazer-bio = { path = "/stargazer", editable = true }\n'
        "# ///\n" + BODY
    )
    path = tmp_path / "notebook.py"
    path.write_text(original)

    notebook_header.pin_python(path)

    text = path.read_text()
    parsed = header(text)
    assert parsed["tool"]["pixi"]["dependencies"] == {"python": PIN}
    assert parsed["dependencies"] == ["stargazer-bio"]
    assert parsed["tool"]["uv"]["sources"]["stargazer-bio"]["path"] == "/stargazer"
    assert text.endswith("# ///\n" + BODY)
    inserted = f'#\n# [tool.pixi.dependencies]\n# python = "{PIN}"\n# ///'
    assert text.replace(inserted, "# ///", 1) == original


def test_a_pixi_table_without_python_gets_the_pin_after_it(tmp_path):
    """The pin goes directly after the table header, beside what it already lists."""
    original = (
        '# /// script\n# [tool.pixi.dependencies]\n# samtools = "*"\n# ///\n' + BODY
    )
    path = tmp_path / "notebook.py"
    path.write_text(original)

    notebook_header.pin_python(path)

    text = path.read_text()
    assert header(text)["tool"]["pixi"]["dependencies"] == {
        "python": PIN,
        "samtools": "*",
    }
    assert len(text.splitlines()) == len(original.splitlines()) + 1


def test_a_header_that_already_pins_python_is_left_alone(tmp_path):
    """A pinned header is not rewritten, byte for byte."""
    original = (
        '# /// script\n# [tool.pixi.dependencies]\n# python = "3.13.*"\n# ///\n' + BODY
    )
    path = tmp_path / "notebook.py"
    path.write_bytes(original.encode())

    notebook_header.pin_python(path)

    assert path.read_bytes() == original.encode()


def test_a_notebook_without_a_header_gets_one_prepended(tmp_path):
    """A headerless notebook keeps its text after a whole new header."""
    path = tmp_path / "notebook.py"
    path.write_text(BODY)

    notebook_header.pin_python(path)

    text = path.read_text()
    assert header(text)["tool"]["pixi"]["dependencies"] == {"python": PIN}
    assert text.endswith(BODY)


def test_a_missing_file_stays_missing(tmp_path):
    """Nothing is created for a notebook that isn't there."""
    path = tmp_path / "gone.py"

    notebook_header.pin_python(path)

    assert not path.exists()


def test_an_old_uv_source_is_copied_where_pixi_reads_it(tmp_path):
    """The uv source's path lands in pixi's PyPI table; the uv table stays."""
    path = tmp_path / "notebook.py"
    path.write_text(OLD_HEADER + BODY)

    notebook_header.use_image_sdk(path)

    text = path.read_text()
    parsed = header(text)
    assert parsed["tool"]["pixi"]["pypi-dependencies"] == {
        "stargazer-bio": {"path": "/stargazer"}
    }
    assert parsed["tool"]["uv"]["sources"]["stargazer-bio"] == {
        "path": "/stargazer",
        "editable": True,
    }
    assert text.endswith("# ///\n" + BODY)


def test_the_launch_steps_together_fix_an_old_header(tmp_path):
    """Pinning Python then copying the source leaves both in pixi's tables."""
    path = tmp_path / "notebook.py"
    path.write_text(OLD_HEADER + BODY)

    notebook_header.pin_python(path)
    notebook_header.use_image_sdk(path)

    pixi = header(path.read_text())["tool"]["pixi"]
    assert pixi["dependencies"] == {"python": PIN}
    assert pixi["pypi-dependencies"] == {"stargazer-bio": {"path": "/stargazer"}}


def test_a_header_pixi_already_sources_is_left_alone(tmp_path):
    """A header with the SDK in pixi's PyPI table is not rewritten."""
    original = (
        "# /// script\n"
        "# [tool.uv.sources]\n"
        '# stargazer-bio = { path = "/elsewhere" }\n'
        "#\n"
        "# [tool.pixi.pypi-dependencies]\n"
        '# stargazer-bio = { path = "/stargazer" }\n'
        "# ///\n" + BODY
    )
    path = tmp_path / "notebook.py"
    path.write_bytes(original.encode())

    notebook_header.use_image_sdk(path)

    assert path.read_bytes() == original.encode()


def test_a_header_without_a_uv_source_is_left_alone(tmp_path):
    """Nothing to copy, nothing written."""
    original = '# /// script\n# dependencies = ["stargazer-bio"]\n# ///\n' + BODY
    path = tmp_path / "notebook.py"
    path.write_bytes(original.encode())

    notebook_header.use_image_sdk(path)

    assert path.read_bytes() == original.encode()


def test_a_uv_source_without_a_path_is_left_alone(tmp_path):
    """Only a path source names the image's SDK; a git source isn't copied."""
    original = (
        "# /// script\n"
        "# [tool.uv.sources]\n"
        '# stargazer-bio = { git = "https://example.com/x.git" }\n'
        "# ///\n" + BODY
    )
    path = tmp_path / "notebook.py"
    path.write_bytes(original.encode())

    notebook_header.use_image_sdk(path)

    assert path.read_bytes() == original.encode()


def test_use_image_sdk_creates_no_missing_file(tmp_path):
    """Nothing is created for a notebook that isn't there."""
    path = tmp_path / "gone.py"

    notebook_header.use_image_sdk(path)

    assert not path.exists()


def test_agent_context_is_inside_the_resolved_notebook_volume(tmp_path):
    """Agents must find instructions even when the broker mount escapes /workspace."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    source = workspace / "AGENTS.md"
    source.write_text("Notebook instructions: use Stargazer tasks.\n")
    volume = tmp_path / "broker" / "channel"
    volume.mkdir(parents=True)
    notebook = workspace / "crop-gmm"
    notebook.symlink_to(volume, target_is_directory=True)

    notebook_header.seed_agent_context(notebook, source=source)

    assert workspace not in notebook.resolve().parents
    assert (volume / "AGENTS.md").read_text() == (
        "Notebook instructions: use Stargazer tasks.\n"
    )
    assert (volume / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    notebook_header.seed_agent_context(notebook, source=source)
    assert (volume / "CLAUDE.md").read_text() == "@AGENTS.md\n"


@pytest.mark.parametrize("name", ["AGENTS.md", "CLAUDE.md"])
def test_agent_context_preserves_existing_notebook_instructions(tmp_path, name):
    """Seeding defaults must not replace a user's instructions or follow their links."""
    source = tmp_path / "default.md"
    source.write_text("Default instructions\n")
    notebook = tmp_path / "notebook"
    notebook.mkdir()
    instructions = notebook / name
    instructions.write_text("My custom instructions\n")

    notebook_header.seed_agent_context(notebook, source=source)
    assert instructions.read_text() == "My custom instructions\n"

    instructions.unlink()
    linked = tmp_path / "user-instructions.md"
    linked.write_text("My linked instructions\n")
    instructions.symlink_to(linked)
    notebook_header.seed_agent_context(notebook, source=source)
    assert instructions.is_symlink()
    assert linked.read_text() == "My linked instructions\n"
