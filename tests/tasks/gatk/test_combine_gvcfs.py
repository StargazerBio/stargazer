"""Tests for the combine_gvcfs task."""

import pytest
from conftest import GATK_FIXTURES_DIR, GENERAL_FIXTURES_DIR

from stargazer.assets import Reference, Variants
from stargazer.tasks.gatk.combine_gvcfs import combine_gvcfs

SAMPLE_GVCFS = {
    "NA12829": "NA12829_TP53.g.vcf",
    "NA12891": "NA12891_TP53.g.vcf",
    "NA12892": "NA12892_TP53.g.vcf",
}


def make_ref() -> Reference:
    """Build a Reference asset for the TP53 region fixture."""
    return Reference(
        path=GENERAL_FIXTURES_DIR / "GRCh38_TP53.fa",
        build="GRCh38",
    )


@pytest.mark.asyncio
async def test_combine_gvcfs_merges_samples():
    """Test that combine_gvcfs merges multiple GVCFs."""
    sample_ids = ["NA12829", "NA12891", "NA12892"]
    gvcfs = []
    for sid in sample_ids:
        asset = await Variants.store(
            GATK_FIXTURES_DIR / SAMPLE_GVCFS[sid],
            sample_id=sid,
            variant_type="gvcf",
            build="GRCh38",
        )
        gvcfs.append(asset)
    ref = make_ref()

    result = await combine_gvcfs(gvcfs=gvcfs, ref=ref, cohort_id="test_family")

    assert isinstance(result, Variants)
    assert result.sample_id == "test_family"
    assert result.variant_type == "gvcf"
    assert result.caller == "combine_gvcfs"
    assert result.source_cids == [g.cid for g in gvcfs]
    assert len(result.source_samples) == 3
    assert set(result.source_samples) == set(sample_ids)
    assert result.path is not None
    output = (await result.fetch()).read_text().splitlines()
    header = next(line for line in output if line.startswith("#CHROM"))
    assert header.split("\t")[9:] == sample_ids


@pytest.mark.asyncio
async def test_combine_gvcfs_rejects_empty_list():
    """Test that combine_gvcfs raises error for empty list."""
    with pytest.raises(ValueError, match="cannot be empty"):
        await combine_gvcfs(gvcfs=[], ref=Reference(build="test"))


@pytest.mark.asyncio
async def test_combine_gvcfs_rejects_vcf_input():
    """Test that combine_gvcfs raises error when any input is VCF (not GVCF)."""
    vcf = Variants(
        sample_id="NA12878_vcf",
        variant_type="vcf",
        caller="haplotypecaller",
    )
    with pytest.raises(ValueError, match="Inputs must be GVCFs from haplotype_caller"):
        await combine_gvcfs(
            gvcfs=[vcf],
            ref=Reference(build="test"),
        )
