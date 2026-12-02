"""
### BWA tasks for reference genome indexing and alignment.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import shlex
from pathlib import Path

from stargazer.assets import R1, R2, AlignerIndex, Alignment, Reference
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir


@gatk_env.task
async def bwa_index(ref: Reference) -> list[AlignerIndex]:
    """
    Create BWA index files for a reference genome using bwa index.

    Creates the following index files:
    - .amb, .ann, .bwt, .pac, .sa

    Args:
        ref: Reference FASTA asset

    Returns:
        List of AlignerIndex assets, one per index file

    Reference:
        https://bio-bwa.sourceforge.net/bwa.shtml
    """
    ref_path = await ref.fetch()

    index_extensions = [".amb", ".ann", ".bwt", ".pac", ".sa"]
    output_dir = temp_dir()
    base_name = ref_path.name

    prefix = output_dir / base_name
    cmd = ["bwa", "index", "-p", str(prefix), str(ref_path)]
    await run(cmd, cwd=str(output_dir))

    indices = []
    for ext in index_extensions:
        index_path = output_dir / f"{base_name}{ext}"
        indices.append(
            await AlignerIndex.store(
                index_path,
                aligner="bwa",
                build=ref.build,
                companion_of=ref.cid,
            )
        )

    return indices


@gatk_env.task
async def bwa_mem(
    ref: Reference,
    r1: R1,
    r2: R2 | None = None,
    read_group: dict[str, str] | None = None,
) -> Alignment:
    """
    Align FASTQ reads to reference genome using BWA-MEM.

    Produces an unsorted BAM file that typically needs to be sorted
    before downstream processing (e.g., with sort_sam).

    Args:
        ref: Reference FASTA asset
        r1: R1 FASTQ read asset
        r2: R2 FASTQ read asset (None for single-end)
        read_group: Optional read group override (ID, SM, LB, PL, PU)

    Returns:
        Alignment asset containing the unsorted BAM file

    Reference:
        https://bio-bwa.sourceforge.net/bwa.shtml
    """
    ref_path = await ref.fetch()
    r1_path = await r1.fetch()
    r2_path = await r2.fetch() if r2 else None
    group = {"ID": r1.sample_id, "SM": r1.sample_id}
    group.update(read_group or {"LB": "lib", "PL": "ILLUMINA"})
    rg = r"@RG\t" + r"\t".join(f"{k}:{v}" for k, v in group.items())
    output_dir = temp_dir()
    # Metadata labels are not filesystem paths.
    output_bam = output_dir / f"{Path(r1.sample_id).name}_aligned.bam"
    command = ["bwa", "mem", "-R", rg, "-t", "4", ref_path, r1_path]
    if r2_path:
        command.append(r2_path)
    await run(
        [
            "bash",
            "-o",
            "pipefail",
            "-c",
            f"{shlex.join(str(arg) for arg in command)} | "
            f"samtools view -bS - > {shlex.quote(str(output_bam))}",
        ],
        cwd=output_dir,
    )
    return await Alignment.store(
        output_bam,
        sample_id=r1.sample_id,
        duplicates_marked=False,
        bqsr_applied=False,
        reference_cid=ref.cid,
        source_cid=r1.cid,
    )
