"""
### Samtools tasks for reference indexing and for cutting a run down to regions.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import gzip

from stargazer.assets import R1, R2, Alignment, Reference, ReferenceIndex
from stargazer.tasks.gatk.env import gatk_env
from stargazer.utils import run, temp_dir
from stargazer.utils.cid import compute_cid


@gatk_env.task
async def samtools_faidx(ref: Reference) -> ReferenceIndex:
    """
    Create a FASTA index (.fai file) using samtools faidx.

    Args:
        ref: Reference FASTA asset

    Returns:
        ReferenceIndex asset containing the .fai file
    """
    ref_path = await ref.fetch()

    output_dir = temp_dir()
    fai_path = output_dir / f"{ref_path.name}.fai"
    cmd = ["samtools", "faidx", str(ref_path), "--fai-idx", str(fai_path)]
    await run(cmd, cwd=str(output_dir))

    faidx = await ReferenceIndex.store(
        fai_path,
        build=ref.build,
        tool="samtools_faidx",
        companion_of=ref.cid,
    )

    return faidx


@gatk_env.task
async def extract_contigs(ref: Reference, contigs: list[str], build: str) -> Reference:
    """
    Cut a reference down to whole contigs using samtools faidx.

    Whole contigs only, so every contig name and coordinate stays valid for
    the known sites and reads cut to the same contigs. The new reference has
    no indexes: index it with samtools_faidx, create_sequence_dictionary and
    an aligner's index task.

    Args:
        ref: Reference FASTA asset, indexed (samtools_faidx)
        contigs: Names of the contigs to keep, written in this order
        build: Build name for the new reference

    Returns:
        Reference asset containing the named contigs

    Raises:
        FileNotFoundError: when the reference has no .fai (run samtools_faidx)
        ValueError: when no contig is named, or any is not in the reference

    Reference:
        https://www.htslib.org/doc/samtools-faidx.html
    """
    if not contigs:
        raise ValueError("extract_contigs needs at least one contig")
    wanted = list(dict.fromkeys(contigs))
    available = await ref.contigs()
    missing = [c for c in wanted if c not in available]
    if missing:
        raise ValueError(f"Contigs not in the reference: {', '.join(missing)}")

    ref_path = await ref.fetch()
    output_dir = temp_dir()
    output_fasta = output_dir / f"{build}.fa"
    await run(
        ["samtools", "faidx", ref_path, *wanted, "-o", output_fasta],
        cwd=str(output_dir),
    )

    return await Reference.store(output_fasta, build=build)


@gatk_env.task
async def subset_reads(
    alignment: Alignment,
    regions: list[str],
    min_mapq: int = 20,
) -> tuple[R1, R2]:
    """
    Extract the read pairs that map to regions as paired FASTQs.

    Runs samtools view over the regions with a MAPQ floor, collates the
    reads by name and writes them with samtools fastq. A pair is kept only
    when both mates pass: a mate that is below `min_mapq`, or that maps
    outside the regions, drops its pair. Reads with no mate are dropped too.

    Args:
        alignment: Coordinate-sorted BAM asset, indexed (sort_sam)
        regions: Regions to keep, as samtools writes them (`chr20`,
            `chr20:1000-2000`)
        min_mapq: Lowest mapping quality a mate may have

    Returns:
        R1 and R2 FASTQ assets under the alignment's sample_id, pointing at
        each other through mate_cid, with the regions as an extra keyvalue

    Raises:
        FileNotFoundError: when the alignment has no index (run sort_sam)
        RuntimeError: when no pair is left

    Reference:
        https://www.htslib.org/doc/samtools-fastq.html
    """
    if not regions:
        raise ValueError("subset_reads needs at least one region")
    bam_path = await alignment.fetch()
    index_names = [f"{bam_path.name}.bai", f"{bam_path.stem}.bai"]
    if not any(bam_path.with_name(name).exists() for name in index_names):
        raise FileNotFoundError(
            f"Alignment index not found beside {bam_path}. Run sort_sam first."
        )

    output_dir = temp_dir()
    region_bam = output_dir / "region.bam"
    collated_bam = output_dir / "collated.bam"
    sample_id = alignment.sample_id
    r1_path = output_dir / f"{sample_id}_R1.fastq.gz"
    r2_path = output_dir / f"{sample_id}_R2.fastq.gz"

    # -M reads each base once, so overlapping regions don't repeat a read.
    await run(
        ["samtools", "view", "-b", "-M", "-q", min_mapq, "-o", region_bam]
        + [bam_path, *regions],
        cwd=str(output_dir),
    )
    await run(
        ["samtools", "collate", "-u", "-o", collated_bam, region_bam, "collate_tmp"],
        cwd=str(output_dir),
    )
    await run(
        ["samtools", "fastq", "-n", "-1", r1_path, "-2", r2_path]
        + ["-0", "/dev/null", "-s", "/dev/null", collated_bam],
        cwd=str(output_dir),
    )

    with gzip.open(r1_path, "rb") as f:
        if not f.read(1):
            raise RuntimeError(
                f"No read pairs with both mates in {', '.join(regions)} at "
                f"MAPQ >= {min_mapq}"
            )

    extras = {"regions": " ".join(regions)}
    # R1 names R2 and R2 names R1, and a CID is a function of the bytes alone,
    # so R2's is worked out before either is stored.
    r2_cid = compute_cid(r2_path)
    r1 = await R1.store(r1_path, sample_id=sample_id, mate_cid=r2_cid, keyvalues=extras)
    r2 = await R2.store(r2_path, sample_id=sample_id, mate_cid=r1.cid, keyvalues=extras)
    if r2.cid != r2_cid:
        raise RuntimeError(f"R2 stored as {r2.cid}, not the {r2_cid} R1 points at")

    return r1, r2
