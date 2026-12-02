"""Check wheel or installed Python sources against the release's source tree."""

import argparse
import importlib.util
from pathlib import Path
from zipfile import ZipFile


def check(source: Path, wheel: Path | None = None) -> None:
    """Reject missing, extra or changed Python files; smoke-test an installed SDK."""
    expected = {
        str(path.relative_to(source / "src")): path.read_bytes()
        for path in (source / "src/stargazer").rglob("*.py")
    }
    if wheel:
        with ZipFile(wheel) as archive:
            actual = {
                name: archive.read(name)
                for name in archive.namelist()
                if name.startswith("stargazer/") and name.endswith(".py")
            }
    else:
        package = Path(importlib.util.find_spec("stargazer").origin).parent
        assert package.resolve() != (source / "src/stargazer").resolve(), (
            "Expected a non-editable install, found the source tree"
        )
        actual = {
            str(path.relative_to(package.parent)): path.read_bytes()
            for path in package.rglob("*.py")
        }
    differences = sorted(
        name
        for name in expected.keys() | actual.keys()
        if expected.get(name) != actual.get(name)
    )
    assert not differences, f"Python source mismatches: {differences}"
    print(f"All {len(expected)} Python files match source", flush=True)
    if wheel is None:
        import stargazer.tasks
        from stargazer.tasks.scrna.env import scrna_env

        assert stargazer.tasks is not None and scrna_env is not None
        print("Installed stargazer.tasks and scrna_env imports passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("wheel", type=Path, nargs="?")
    args = parser.parse_args()
    check(args.source, args.wheel)
