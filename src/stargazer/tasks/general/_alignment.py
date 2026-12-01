"""
### Shared BWA alignment execution.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from pathlib import Path

from stargazer.assets import R1, R2, Alignment, Reference
from stargazer.utils.storage import temp_dir
from stargazer.utils.subprocess import run_pipeline


async def align_reads(
    tool: str, ref: Reference, r1: R1, r2: R2 | None, read_group: dict[str, str] | None
) -> Alignment:
    """Align reads and convert SAM to BAM, requiring both tools to succeed."""
    ref_path = await ref.fetch()
    r1_path = await r1.fetch()
    r2_path = await r2.fetch() if r2 else None
    group = {"ID": r1.sample_id, "SM": r1.sample_id}
    group.update(read_group or {"LB": "lib", "PL": "ILLUMINA"})
    rg = r"@RG\t" + r"\t".join(f"{k}:{v}" for k, v in group.items())
    output_dir = temp_dir()
    # Metadata labels are not filesystem paths.
    output_bam = output_dir / f"{Path(r1.sample_id).name}_aligned.bam"
    command = [tool, "mem", "-R", rg, "-t", "4", ref_path, r1_path]
    if r2_path:
        command.append(r2_path)
    await run_pipeline(
        command, ["samtools", "view", "-bS", "-"], output_bam, cwd=output_dir
    )
    return await Alignment.store(
        output_bam,
        sample_id=r1.sample_id,
        duplicates_marked=False,
        bqsr_applied=False,
        reference_cid=ref.cid,
        source_cid=r1.cid,
    )
