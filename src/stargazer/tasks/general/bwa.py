"""
### BWA tasks for reference genome indexing and alignment.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.assets import R1, R2, AlignerIndex, Alignment, Reference
from stargazer.tasks.gatk.env import gatk_env
from stargazer.tasks.general.aligner import (
    BWA_INDEX_EXTENSIONS,
    align_reads,
    index_reference,
)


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
    return await index_reference("bwa", BWA_INDEX_EXTENSIONS, ref)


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
    return await align_reads("bwa", ref, r1, r2, read_group)
