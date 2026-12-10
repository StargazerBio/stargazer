"""Tests for the marshal module."""

from pathlib import Path

import pytest

from stargazer.assets import Reference
from stargazer.marshal import marshal_output

# ---------------------------------------------------------------------------
# Output marshaling
# ---------------------------------------------------------------------------


def test_marshal_output_reference():
    """Reference with to_dict is serialized."""
    ref = Reference(build="GRCh38")
    result = marshal_output(ref)
    assert isinstance(result, dict)
    assert result["keyvalues"]["build"] == "GRCh38"


def test_marshal_output_list():
    refs = [Reference(build="A"), Reference(build="B")]
    result = marshal_output(refs)
    assert len(result) == 2
    assert result[0]["keyvalues"]["build"] == "A"


@pytest.mark.parametrize(
    ("output", "marshalled"),
    [
        (Path("/tmp/file.txt"), "/tmp/file.txt"),
        ((Path("/a"), Path("/b")), {"o0": "/a", "o1": "/b"}),
        (None, None),
        ("hello", "hello"),
        (42, 42),
    ],
    ids=["path", "tuple", "none", "string", "int"],
)
def test_marshal_output_passes_plain_values_through(output, marshalled):
    """Paths become strings, a tuple becomes {"o0": ..., "o1": ...}, primitives
    and None are unchanged."""
    assert marshal_output(output) == marshalled
