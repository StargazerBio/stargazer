"""Tests for `notebook_image_base`, the image a notebook's `main_env` builds on."""

from stargazer.notebooks import notebook_image_base


def test_notebook_base_takes_layers_without_a_clone_step():
    """Layers stack on the deployed notebook image."""
    img = notebook_image_base("registry.example/union/stargazerbio:notebook-app-abc123")

    extended = img.with_apt_packages("bcftools")

    assert [
        p for layer in extended._layers for p in getattr(layer, "packages", ())
    ] == ["bcftools"]
