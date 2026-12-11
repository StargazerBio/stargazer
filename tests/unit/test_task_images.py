"""Tests for how the task images are built: from a header, then the SDK on top.

A checkout puts its source on top. An installed package has no
`pyproject.toml` beside its source, so it puts its own release on top, from
PyPI.
"""

import re
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest

from stargazer import config, images

GATK_ENV = Path(images.__file__).parent / "tasks" / "gatk" / "env.py"
VERSION = version("stargazer-bio")


@pytest.fixture
def installed(monkeypatch, tmp_path):
    """`stargazer.images` as it sits in site-packages: no checkout around it."""
    monkeypatch.setattr(images, "PROJECT_ROOT", tmp_path)


TEMPLATE = Path(images.__file__).parent / "notebooks" / "templates" / "basic.py"


def _pixi_manifest(image) -> str:
    """The pixi manifest `image`'s header layer installs."""
    return next(
        layer.render_manifest() for layer in image._layers if hasattr(layer, "script")
    )


def _header_pins(path: Path) -> list[str]:
    """The pixi dependency lines `path`'s PEP 723 header asks its image to install."""
    block = re.search(
        r"^# /// script\n(.*?)^# ///$", path.read_text(), re.MULTILINE | re.DOTALL
    )
    header = tomllib.loads(re.sub(r"^# ?", "", block.group(1), flags=re.MULTILINE))
    conda = header["tool"]["pixi"]["dependencies"]
    pypi = [d for d in header["dependencies"] if d == "stargazer-bio"]
    return [f'{n} = "{v}"' for n, v in conda.items()] + [f'{n} = "*"' for n in pypi]


def _above_header(image) -> list:
    """`image`'s layers after its header's, the ones its base doesn't bring."""
    layers = list(image._layers)
    return layers[[hasattr(layer, "script") for layer in layers].index(True) + 1 :]


def test_an_installed_package_builds_its_task_image_from_the_header(installed):
    """Installed, the domain's header builds, and the installed version goes on top."""
    image = images.task_image(GATK_ENV)

    packages = [
        p for layer in _above_header(image) for p in getattr(layer, "packages", ())
    ]
    manifest = _pixi_manifest(image)
    pins = _header_pins(GATK_ENV)
    assert pins
    assert all(pin in manifest for pin in pins)
    assert packages == [f"stargazer-bio=={VERSION}"]


def test_a_checkout_builds_its_task_image_with_its_source_on_top():
    """From a checkout, the source goes on top of the header's released SDK."""
    image = images.task_image(GATK_ENV)

    commands = [
        c for layer in _above_header(image) for c in getattr(layer, "commands", ())
    ]
    assert commands == ["uv pip install --no-cache /opt/stargazer"]


def test_a_notebook_image_builds_from_its_header_without_the_pods_sdk_path():
    """The header's packages install, its SDK from PyPI; the pod-only path is gone."""
    manifest = _pixi_manifest(images.notebook_image(TEMPLATE, "stargazer-template"))

    pins = _header_pins(TEMPLATE)
    assert pins
    assert all(pin in manifest for pin in pins)
    assert "/stargazer" not in manifest


def test_a_checkout_notebook_image_installs_the_checkout_on_top():
    """From a checkout, the source goes on top of the header's released SDK."""
    image = images.notebook_image(TEMPLATE, "stargazer-template")

    commands = [
        c for layer in _above_header(image) for c in getattr(layer, "commands", ())
    ]
    assert commands == ["uv pip install --no-cache /opt/stargazer"]


def test_an_installed_notebook_image_installs_the_kernels_version(installed):
    """Installed, the release of the kernel's version goes on top instead."""
    image = images.notebook_image(TEMPLATE, "stargazer-template")

    packages = [
        p for layer in _above_header(image) for p in getattr(layer, "packages", ())
    ]
    assert packages == [f"stargazer-bio=={VERSION}"]


def test_a_notebook_image_is_the_same_wherever_its_header_is_copied(
    monkeypatch, tmp_path
):
    """The kernel and a cluster pod each copy the header, and name the same image."""
    monkeypatch.setenv("STARGAZER_LOCAL", str(tmp_path / "kernel"))
    kernel = images.notebook_image(TEMPLATE, "stargazer-template").uri
    monkeypatch.setenv("STARGAZER_LOCAL", str(tmp_path / "pod"))

    assert images.notebook_image(TEMPLATE, "stargazer-template").uri == kernel


def test_a_checkout_bundles_hosted_runs_from_its_source():
    """A checkout's runs carry the source tree that holds the `stargazer` package."""
    assert config._bundle_root() == Path(config.__file__).resolve().parents[1]


def test_an_installed_package_bundles_hosted_runs_from_the_notebook(
    installed, monkeypatch, tmp_path
):
    """With the SDK in its image, a run carries only the running notebook's folder."""
    notebook = tmp_path / "workspace" / "analysis.py"
    monkeypatch.setattr(sys.modules["__main__"], "__file__", str(notebook))

    assert config._bundle_root() == tmp_path / "workspace"
