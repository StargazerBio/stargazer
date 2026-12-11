"""
### BWA-MEM2 tasks for reference genome indexing and alignment.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import R1, R2, AlignerIndex, Alignment, Reference
from stargazer.tasks.gatk.env import gatk_env
from stargazer.tasks.general.aligner import (
    BWA_MEM2_INDEX_EXTENSIONS,
    align_reads,
    index_reference,
)


@gatk_env.task
async def bwa_mem2_index(ref: Reference) -> list[AlignerIndex]:
    """
    Create BWA-MEM2 index files for a reference genome using bwa-mem2 index.

    Creates the following index files:
    - .0123, .amb, .ann, .bwt.2bit.64, .pac

    Args:
        ref: Reference FASTA asset

    Returns:
        List of AlignerIndex assets, one per index file

    Reference:
        https://github.com/bwa-mem2/bwa-mem2
    """
    return await index_reference("bwa-mem2", BWA_MEM2_INDEX_EXTENSIONS, ref)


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
