"""Tests for the subset_variants and subset_known_sites tasks."""

import shutil
from pathlib import Path

import pytest
from conftest import GENERAL_FIXTURES_DIR

from stargazer.assets import (
    KnownSites,
    KnownSitesIndex,
    Variants,
    VariantsIndex,
    assemble,
)
from stargazer.tasks.gatk.select_variants import subset_known_sites, subset_variants

REGION_VCF = GENERAL_FIXTURES_DIR / "region_known.vcf"


def records(path: Path) -> list[tuple[str, str]]:
    """(contig, position) of every record in a VCF."""
    rows = [
        line.split("\t")[:2]
        for line in path.read_text().splitlines()
        if not line.startswith("#")
    ]
    return [(contig, pos) for contig, pos in rows]


def known_sites() -> KnownSites:
    """The fixture VCF (indexed beside it) as a known-sites resource."""
    return KnownSites(
        path=REGION_VCF,
        build="toy",
        resource_name="mills",
        known="true",
        training="true",
        truth="true",
        prior="12",
    )


@pytest.mark.asyncio
async def test_subset_known_sites_keeps_records_in_the_contig():
    """A contig as region keeps its records, the asset's type and identifying fields."""
    result = await subset_known_sites(known_sites(), ["ctgB"])

    assert isinstance(result, KnownSites)
    assert (result.build, result.resource_name, result.known, result.prior) == (
        "toy",
        "mills",
        "true",
        "12",
    )
    assert records(await result.fetch()) == [
        ("ctgB", "80"),
        ("ctgB", "400"),
        ("ctgB", "700"),
    ]


@pytest.mark.asyncio
async def test_subset_known_sites_stores_the_index_as_a_companion():
    """The output's index is stored as a KnownSitesIndex, so fetch brings it along."""
    result = await subset_known_sites(known_sites(), ["ctgB"])

    indexes = await assemble(asset="known_sites_index", companion_of=result.cid)
    assert len(indexes) == 1 and isinstance(indexes[0], KnownSitesIndex)
    fetched = await result.fetch()
    assert fetched.with_name(fetched.name + ".idx").exists()


@pytest.mark.asyncio
async def test_subset_variants_takes_intervals_across_contigs():
    """Several regions, with coordinates, give the union of their records."""
    vcf = Variants(
        path=REGION_VCF,
        sample_id="S1",
        build="toy",
        variant_type="vcf",
        caller="joint_call_gvcfs",
        source_samples=["S1"],
    )

    result = await subset_variants(vcf, ["ctgA:1-350", "ctgB:1-100"])

    assert isinstance(result, Variants)
    assert (result.sample_id, result.build, result.variant_type) == ("S1", "toy", "vcf")
    assert result.source_samples == ["S1"]
    assert records(await result.fetch()) == [
        ("ctgA", "50"),
        ("ctgA", "300"),
        ("ctgB", "80"),
    ]
    indexes = await assemble(asset="variants_index", companion_of=result.cid)
    assert len(indexes) == 1 and isinstance(indexes[0], VariantsIndex)


@pytest.mark.asyncio
async def test_subset_known_sites_without_an_index_names_index_feature_file(tmp_path):
    """A VCF with no index fails, naming the task that makes one."""
    vcf = tmp_path / "region_known.vcf"
    shutil.copy(REGION_VCF, vcf)

    with pytest.raises(FileNotFoundError, match="index_feature_file"):
        await subset_known_sites(KnownSites(path=vcf, build="toy"), ["ctgA"])
