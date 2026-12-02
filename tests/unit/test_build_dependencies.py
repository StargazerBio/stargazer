"""Dependency build inputs change with dependencies, not release/source edits."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _prepare(root, output):
    spec = importlib.util.spec_from_file_location(
        "build_dependencies", ROOT / "runtime/build_dependencies.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.prepare(root, output)
    return {
        str(path.relative_to(output)): path.read_text()
        for path in output.rglob("*")
        if path.is_file()
    }


def test_dependency_inputs_ignore_release_version_and_notebook_body(tmp_path):
    root = tmp_path / "source"
    notebook = root / "src/stargazer/notebooks/tutorials/example.py"
    notebook.parent.mkdir(parents=True)
    manifest = root / "pyproject.toml"
    manifest.write_text(
        '[project]\nversion = "1"\n[dependency-groups]\nruntime = ["httpx"]\n'
    )
    (root / "pixi.lock").write_text("locked packages\n")
    notebook.write_text(
        '# /// script\n# dependencies = ["numpy"]\n# ///\nprint("old")\n'
    )
    first = _prepare(root, tmp_path / "first")
    manifest.write_text(manifest.read_text().replace('"1"', '"2"'))
    notebook.write_text(notebook.read_text().replace('"old"', '"new"'))
    assert _prepare(root, tmp_path / "second") == first
    assert first["runtime.txt"] == "httpx\n"
    assert first["src/stargazer/notebooks/tutorials/example.py"] == (
        '# /// script\n# dependencies = ["numpy"]\n# ///\n'
    )


def test_dependency_and_lock_changes_invalidate_build_inputs(tmp_path):
    root = tmp_path / "source"
    domain = root / "src/stargazer/tasks/example/env.py"
    domain.parent.mkdir(parents=True)
    manifest = root / "pyproject.toml"
    manifest.write_text(
        '[project]\nversion = "1"\n[dependency-groups]\nruntime = ["httpx"]\n'
    )
    lock = domain.with_suffix(".py.pixi.lock")
    lock.write_text("locked domain\n")
    (root / "pixi.lock").write_text("locked project\n")
    domain.write_text('# /// script\n# dependencies = ["numpy"]\n# ///\n')
    first = _prepare(root, tmp_path / "first")
    domain.write_text(domain.read_text().replace("numpy", "pandas"))
    lock.write_text("updated domain\n")
    manifest.write_text(manifest.read_text().replace("httpx", "fastapi"))
    second = _prepare(root, tmp_path / "second")
    assert second["runtime.txt"] == "fastapi\n"
    assert (
        second["src/stargazer/tasks/example/env.py"]
        != first["src/stargazer/tasks/example/env.py"]
    )
    assert second["src/stargazer/tasks/example/env.py.pixi.lock"] == "updated domain\n"
