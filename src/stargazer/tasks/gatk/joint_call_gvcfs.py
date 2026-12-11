"""
### joint_call_gvcfs task for Stargazer.

Consolidates per-sample GVCFs into a GenomicsDB datastore and performs joint
genotyping in a single task, avoiding the need to persist the GenomicsDB
workspace between tasks.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import tempfile
from pathlib import Path

from stargazer.assets import Reference, Variants, VariantsIndex
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def joint_call_gvcfs(
    gvcfs: list[Variants],
    ref: Reference,
    intervals: list[str] | None = None,
    cohort_id: str = "cohort",
) -> Variants:
    """
    Consolidate GVCFs into GenomicsDB and joint-genotype in a single task.

    Runs GenomicsDBImport followed immediately by GenotypeGVCFs within the same
    execution context, so the workspace never needs to leave the pod.

    Args:
        gvcfs: Per-sample GVCF Variants assets from HaplotypeCaller
        ref: Reference FASTA asset
        intervals: Genomic intervals to process (GenomicsDBImport needs at
            least one); defaults to every contig in the reference
        cohort_id: Sample ID label for the output VCF (default: "cohort")

    Returns:
        Joint-genotyped Variants asset (VCF), linked to the input GVCFs

    Reference:
        https://gatk.broadinstitute.org/hc/en-us/articles/360035535932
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

    ref_path = await ref.fetch()
    if intervals is None:
        intervals = await ref.contigs()
    gvcf_paths = [await gvcf.fetch() for gvcf in gvcfs]

    output_dir = temp_dir()

    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / f"{cohort_id}_genomicsdb"

        sample_map = Path(tmpdir) / "sample_map.txt"
        with open(sample_map, "w") as f:
            f.writelines(
                f"{gvcf.sample_id}\t{gvcf_path}\n"
                for gvcf, gvcf_path in zip(gvcfs, gvcf_paths, strict=True)
            )

        import_cmd = [
            "gatk",
            "GenomicsDBImport",
            "--genomicsdb-workspace-path",
            workspace,
            "--sample-name-map",
            sample_map,
        ]
        for interval in intervals:
            import_cmd.extend(["-L", interval])

        await run(import_cmd, cwd=tmpdir)

        output_vcf = output_dir / f"{cohort_id}_genotyped.vcf"
        genotype_cmd = [
            "gatk",
            "GenotypeGVCFs",
            "-R",
            ref_path,
            "-V",
            f"gendb://{workspace}",
            "-O",
            output_vcf,
        ]

        await run(genotype_cmd, cwd=tmpdir)

    source_samples = [g.sample_id for g in gvcfs]
    return await Variants.store(
        output_vcf,
        sample_id=cohort_id,
        caller="joint_call_gvcfs",
        variant_type="vcf",
        build=ref.build,
        source_samples=source_samples,
        source_cids=[g.cid for g in gvcfs],
        companions={VariantsIndex: output_vcf.with_name(f"{output_vcf.name}.idx")},
    )
