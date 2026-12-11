"""
### Shared body of the BWA and BWA-MEM2 tasks.

Both aligners index a reference into companion files and align reads with the
same `<binary> mem` command line. They differ in the binary and the index
extensions, which the tasks pass in.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

import asyncio
import shlex

from stargazer.assets import R1, R2, AlignerIndex, Alignment, Reference
from stargazer.config import logger
from stargazer.utils import run, temp_dir

BWA_INDEX_EXTENSIONS = (".amb", ".ann", ".bwt", ".pac", ".sa")
BWA_MEM2_INDEX_EXTENSIONS = (".0123", ".amb", ".ann", ".bwt.2bit.64", ".pac")


async def index_reference(
    binary: str, extensions: tuple[str, ...], ref: Reference
) -> list[AlignerIndex]:
    """
    Run `<binary> index` on a reference and store each index file as a companion.

    Args:
        binary: Aligner executable (`bwa` or `bwa-mem2`), also the index's `aligner`
        extensions: Index file extensions the aligner writes
        ref: Reference FASTA asset

    Returns:
        List of AlignerIndex assets, one per extension
    """
    ref_path = await ref.fetch()

    output_dir = temp_dir()
    base_name = ref_path.name
    await run([binary, "index", "-p", output_dir / base_name, ref_path], cwd=output_dir)

    return [
        await AlignerIndex.store(
            output_dir / f"{base_name}{ext}",
            aligner=binary,
            build=ref.build,
            companion_of=ref.cid,
        )
        for ext in extensions
    ]


async def align_reads(
    binary: str,
    ref: Reference,
    r1: R1,
    r2: R2 | None = None,
    read_group: dict[str, str] | None = None,
) -> Alignment:
    """
    Run `<binary> mem` on FASTQ reads and store the result as an unsorted BAM.

    Args:
        binary: Aligner executable (`bwa` or `bwa-mem2`)
        ref: Reference FASTA asset, indexed for this aligner
        r1: R1 FASTQ read asset
        r2: R2 FASTQ read asset (None for single-end)
        read_group: Optional read group override (ID, SM, LB, PL, PU)

    Returns:
        Alignment asset containing the unsorted BAM file
    """
    ref_path = await ref.fetch()
    r1_path = await r1.fetch()
    r2_path = await r2.fetch() if r2 else None
    sample_id = r1.sample_id

    if read_group:
        rg = {"ID": sample_id, "SM": sample_id}
        rg.update(read_group)
        rg_parts = [f"{k}:{v}" for k, v in rg.items()]
        rg_string = r"@RG\t" + r"\t".join(rg_parts)
    else:
        rg_string = rf"@RG\tID:{sample_id}\tSM:{sample_id}\tLB:lib\tPL:ILLUMINA"

    output_dir = temp_dir()
    output_bam = output_dir / f"{sample_id}_aligned.bam"

    reads = [r1_path, r2_path] if r2_path else [r1_path]
    mem_cmd = [binary, "mem", "-R", rg_string, "-t", "4", ref_path, *reads]
    # Piped rather than written as a SAM first: a whole genome's uncompressed
    # SAM would fill the pod's disk. pipefail so a failing aligner isn't masked
    # by samtools' exit code.
    pipeline = (
        " ".join(shlex.quote(str(c)) for c in mem_cmd)
        + f" | samtools view -bS -o {shlex.quote(str(output_bam))} -"
    )
    logger.info(f"Running: {pipeline}")
    process = await asyncio.create_subprocess_exec(
        "bash",
        "-o",
        "pipefail",
        "-c",
        pipeline,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=str(output_dir),
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        error_parts = [f"Command {binary} failed with code {process.returncode}:"]
        if stderr_str := stderr.decode("utf-8").strip():
            error_parts.append(f"stderr:\n{stderr_str}")
        if stdout_str := stdout.decode("utf-8").strip():
            error_parts.append(f"stdout:\n{stdout_str}")
        raise RuntimeError("\n".join(error_parts))

    return await Alignment.store(
        output_bam,
        sample_id=sample_id,
        duplicates_marked=False,
        bqsr_applied=False,
        reference_cid=ref.cid,
        source_cid=r1.cid,
    )
