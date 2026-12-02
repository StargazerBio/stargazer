"""Extract stable Docker inputs for dependency installation and cache warming.

spec: docs/architecture/runtime.md
"""

import re
import shutil
import sys
import tomllib
from pathlib import Path


def prepare(source: Path, output: Path) -> None:
    """Keep manifests and script headers, excluding release versions and code bodies."""
    output.mkdir(parents=True, exist_ok=True)
    manifest = (source / "pyproject.toml").read_text()
    metadata = tomllib.loads(manifest)
    (output / "runtime.txt").write_text(
        "\n".join(metadata["dependency-groups"]["runtime"]) + "\n"
    )
    # The real manifest replaces this before the final editable SDK is installed.
    (output / "pyproject.toml").write_text(
        re.sub(r'(?m)^version\s*=\s*"[^"]+"', 'version = "0"', manifest, count=1)
    )
    shutil.copyfile(source / "pixi.lock", output / "pixi.lock")
    for pattern in ("src/stargazer/notebooks/**/*.py", "src/stargazer/tasks/*/env.py"):
        for script in sorted(source.glob(pattern)):
            header = re.search(
                r"(?ms)^# /// script\n.*?^# ///[ \t]*\n", script.read_text()
            )
            if header is None:
                continue
            target = output / script.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(header.group())
            lock = script.with_suffix(".py.pixi.lock")
            if lock.exists():
                shutil.copyfile(lock, target.with_suffix(".py.pixi.lock"))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
