"""
### BWA-MEM2 tasks for reference genome indexing and alignment.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import R1, R2, AlignerIndex, Alignment, Reference
from stargazer.tasks.gatk.env import gatk_env
from stargazer.tasks.general._alignment import align_reads
from stargazer.utils import run, temp_dir

BWA_MEM2_INDEX_EXTENSIONS = (".0123", ".amb", ".ann", ".bwt.2bit.64", ".pac")


@gatk_env.task
async def bwa_mem2_index(ref: Reference) -> list[AlignerIndex]:
    """
    Create BWA-MEM2 index files for a reference genome.

    Creates the following index files:
    - .0123, .amb, .ann, .bwt.2bit.64, .pac

    Args:
        ref: Reference FASTA asset

    Returns:
        List of AlignerIndex assets, one per index file

    Reference:
        https://github.com/bwa-mem2/bwa-mem2
    """
    ref_path = await ref.fetch()

    output_dir = temp_dir()
    base_name = ref_path.name

    prefix = output_dir / base_name
    cmd = ["bwa-mem2", "index", "-p", str(prefix), str(ref_path)]
    await run(cmd, cwd=str(output_dir))

    indices = []
    for ext in BWA_MEM2_INDEX_EXTENSIONS:
        index_path = output_dir / f"{base_name}{ext}"
        indices.append(
            await AlignerIndex.store(
                index_path,
                aligner="bwa-mem2",
                build=ref.build,
                companion_of=ref.cid,
            )
        )

    return indices


@gatk_env.task
async def bwa_mem2_mem(
    ref: Reference,
    r1: R1,
    r2: R2 | None = None,
    read_group: dict[str, str] | None = None,
) -> Alignment:
    """
    Align FASTQ reads to reference genome using BWA-MEM2.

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
        https://github.com/bwa-mem2/bwa-mem2
    """
    return await align_reads("bwa-mem2", ref, r1, r2, read_group)
