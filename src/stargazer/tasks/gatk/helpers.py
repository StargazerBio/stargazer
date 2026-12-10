"""
### Helpers shared by the GATK tasks.

Storing a task's index as a companion of its output, and validating GVCF
inputs, so each is written once.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from pathlib import Path

from stargazer.assets import AlignmentIndex, Variants, VariantsIndex


async def store_bam_index(
    bam_path: Path, sample_id: str, companion_of: str
) -> AlignmentIndex:
    """
    Store the index GATK wrote beside a BAM as a companion of its asset.

    Args:
        bam_path: The BAM the tool wrote, with its index beside it
        sample_id: Sample the index belongs to
        companion_of: CID of the stored Alignment

    Returns:
        The stored AlignmentIndex; a missing index fails here, in the task
        that should have made it
    """
    # Picard names the index <name>.bai, not <name>.bam.bai.
    return await AlignmentIndex.store(
        bam_path.with_suffix(".bai"),
        sample_id=sample_id,
        companion_of=companion_of,
    )


async def store_vcf_index(
    vcf_path: Path, sample_id: str, companion_of: str
) -> VariantsIndex:
    """
    Store the index GATK wrote beside a VCF as a companion of its asset.

    Args:
        vcf_path: The VCF the tool wrote, with its index beside it
        sample_id: Sample or cohort the index belongs to
        companion_of: CID of the stored Variants

    Returns:
        The stored VariantsIndex; a missing index fails here, in the task
        that should have made it
    """
    # GATK writes <name>.idx beside an uncompressed VCF without being asked.
    return await VariantsIndex.store(
        vcf_path.with_name(f"{vcf_path.name}.idx"),
        sample_id=sample_id,
        companion_of=companion_of,
    )


def require_gvcfs(gvcfs: list[Variants]) -> None:
    """
    Raise unless gvcfs is a non-empty list of GVCFs.

    Args:
        gvcfs: The per-sample GVCF assets a combining task was given

    Raises:
        ValueError: If the list is empty or any entry is not a GVCF; GVCFs
            come from haplotype_caller
    """
    if not gvcfs:
        raise ValueError(
            "gvcfs cannot be empty: pass the GVCFs haplotype_caller produced"
        )
    for gvcf in gvcfs:
        if gvcf.variant_type != "gvcf":
            raise ValueError(
                f"Inputs must be GVCFs from haplotype_caller, got "
                f"variant_type={gvcf.variant_type!r} for sample_id={gvcf.sample_id}"
            )
