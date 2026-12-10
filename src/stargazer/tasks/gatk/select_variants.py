"""
### subset_variants task for Stargazer.

Cuts a VCF down to regions using GATK SelectVariants.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import KnownSites, KnownSitesIndex, Variants, VariantsIndex
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def subset_variants(
    vcf: KnownSites | Variants, regions: list[str]
) -> KnownSites | Variants:
    """
    Keep the records of a VCF that fall in regions using GATK SelectVariants.

    For a known-sites resource or any VCF, so a run cut to a contig can use
    the resources cut to it. The output is the same asset type with the same
    fields, and its index is stored as the companion the type's other tasks
    use. SelectVariants takes its contig lengths from the VCF's header, so
    the header needs `##contig` lines.

    Args:
        vcf: KnownSites or Variants asset, indexed (index_feature_file for
            known sites)
        regions: Regions to keep, as GATK writes intervals (`chr20`,
            `chr20:1000-2000`)

    Returns:
        The VCF cut to the regions, as the type it came in. A Variants
        output names the input in source_cids and `select_variants` as its
        caller.

    Raises:
        FileNotFoundError: when the VCF has no index

    Reference:
        https://gatk.broadinstitute.org/hc/en-us/articles/360037055952-SelectVariants
    """
    if not regions:
        raise ValueError("subset_variants needs at least one region")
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
