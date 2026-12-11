"""
### subset_variants and subset_known_sites tasks for Stargazer.

Cut a VCF, or a known-sites resource, down to regions using GATK
SelectVariants.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import KnownSites, KnownSitesIndex, Variants, VariantsIndex
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir


async def _select_variants(
    vcf: KnownSites | Variants, regions: list[str]
) -> KnownSites | Variants:
    """Run SelectVariants over `regions` and store the result as `vcf`'s own type.

    A Flyte task input can't be a union of two asset types, so each type has
    its own task over this.
    """
    if not regions:
        raise ValueError("A region subset needs at least one region")
    vcf_path = await vcf.fetch()
    index_suffix = ".tbi" if vcf_path.suffix == ".gz" else ".idx"
    if not vcf_path.with_name(vcf_path.name + index_suffix).exists():
        raise FileNotFoundError(
            f"VCF index not found beside {vcf_path}. Run index_feature_file first."
        )

    output_dir = temp_dir()
    output_vcf = output_dir / vcf_path.name
    cmd = ["gatk", "SelectVariants", "-V", vcf_path, "-O", output_vcf]
    for region in regions:
        cmd.extend(["-L", region])
    await run(cmd, cwd=str(output_dir))

    fields = {name: getattr(vcf, name) for name in vcf.declared_fields()}
    if isinstance(vcf, Variants):
        fields.update(caller="select_variants", source_cids=[vcf.cid])
        index_type = VariantsIndex
        index_fields = {"sample_id": vcf.sample_id}
    else:
        index_type = KnownSitesIndex
        index_fields = {}

    subset = await type(vcf).store(output_vcf, **fields)
    await index_type.store(
        output_dir / (output_vcf.name + index_suffix),
        companion_of=subset.cid,
        **index_fields,
    )

    return subset


@gatk_env.task
async def subset_variants(vcf: Variants, regions: list[str]) -> Variants:
    """
    Keep the records of a VCF that fall in regions using GATK SelectVariants.

    So a run cut to a contig can call against, or filter with, a VCF cut to
    it. The output keeps the input's fields, names the input in source_cids
    and `select_variants` as its caller, and its index is stored as a
    VariantsIndex. SelectVariants takes its contig lengths from the VCF's
    header, so the header needs `##contig` lines.

    Args:
        vcf: Variants asset, indexed
        regions: Regions to keep, as GATK writes intervals (`chr20`,
            `chr20:1000-2000`)

    Returns:
        Variants asset cut to the regions

    Raises:
        FileNotFoundError: when the VCF has no index

    Reference:
        https://gatk.broadinstitute.org/hc/en-us/articles/360037055952-SelectVariants
    """
    return await _select_variants(vcf, regions)


@gatk_env.task
async def subset_known_sites(known_sites: KnownSites, regions: list[str]) -> KnownSites:
    """
    Keep the records of a known-sites VCF that fall in regions.

    The known-sites counterpart of subset_variants: the output keeps the
    resource's build and VQSR fields, and its index is stored as a
    KnownSitesIndex, so BaseRecalibrator and VariantRecalibrator use it as
    they do the original.

    Args:
        known_sites: KnownSites asset, indexed (index_feature_file)
        regions: Regions to keep, as GATK writes intervals (`chr20`,
            `chr20:1000-2000`)

    Returns:
        KnownSites asset cut to the regions

    Raises:
        FileNotFoundError: when the VCF has no index

    Reference:
        https://gatk.broadinstitute.org/hc/en-us/articles/360037055952-SelectVariants
    """
    return await _select_variants(known_sites, regions)
