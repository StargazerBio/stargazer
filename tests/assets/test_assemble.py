"""Tests for assemble() — storage query to specialized asset list."""

from stargazer.assets.asset import assemble
from stargazer.assets.reads import R1, R2
from stargazer.assets.reference import Reference, ReferenceIndex


async def test_assemble_returns_specialized_list(write):
    """assemble() returns a flat list of specialized assets."""
    await Reference.store(write("ref.fa"), build="GRCh38")
    await ReferenceIndex.store(write("ref.fa.fai"), build="GRCh38")

    assets = await assemble(build="GRCh38")

    assert len(assets) == 2
    assert len([a for a in assets if isinstance(a, Reference)]) == 1
    assert len([a for a in assets if isinstance(a, ReferenceIndex)]) == 1


async def test_assemble_list_filter_matches_any(write):
    """asset=["r1", "r2"] matches either asset type, and a repeated value doesn't
    return the same asset twice."""
    await R1.store(write("s1_R1.fq"), sample_id="S1")
    await R2.store(write("s1_R2.fq"), sample_id="S1")
    await R1.store(write("s2_R1.fq"), sample_id="S2")

    assets = await assemble(sample_id="S1", asset=["r1", "r2", "r1"])

    assert len([a for a in assets if isinstance(a, R1)]) == 1
    assert len([a for a in assets if isinstance(a, R2)]) == 1
    assert len(assets) == 2


async def test_assemble_empty_result(write):
    """assemble() with no matches returns empty list."""
    await Reference.store(write("ref.fa"), build="GRCh38")

    assert await assemble(build="nonexistent") == []


async def test_extra_keyvalue_round_trips_through_the_index(write):
    """A typed asset's extra key is stored, matched by assemble, and returned."""
    r1 = await R1.store(write("s1_R1.fastq"), sample_id="S1", keyvalues={"lane": "3"})

    [found] = await assemble(asset="r1", lane="3")

    assert type(found) is R1
    assert (found.cid, found.sample_id) == (r1.cid, "S1")
    assert found.keyvalues == {"lane": "3"}
