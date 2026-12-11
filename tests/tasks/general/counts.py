"""Read counts the alignment task tests check their output against."""

import gzip
import subprocess
from pathlib import Path


def primary_reads(bam: Path) -> int:
    """Count the BAM's records, leaving out secondary and supplementary alignments."""
    out = subprocess.run(
        ["samtools", "view", "-c", "-F", "0x900", str(bam)],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(out.stdout)


def fastq_reads(fastq: Path) -> int:
    """Count the reads in a gzipped FASTQ."""
    with gzip.open(fastq, "rt") as f:
        return sum(1 for _ in f) // 4
