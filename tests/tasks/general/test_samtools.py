"""
Tests for samtools tasks.
"""

import gzip
import shutil
from pathlib import Path

import pytest
from conftest import GENERAL_FIXTURES_DIR

from stargazer.assets import (
    R1,
    R2,
    Alignment,
    Reference,
    ReferenceIndex,
    assemble,
)
from stargazer.tasks.general.samtools import (
    extract_contigs,
    samtools_faidx,
    subset_reads,
)

REGION_REF = GENERAL_FIXTURES_DIR / "region_ref.fa"
REGION_BAM = GENERAL_FIXTURES_DIR / "region_reads.bam"
COMPLEMENT = str.maketrans("ACGT", "TGCA")


def read_fasta(path: Path) -> dict[str, str]:
    """Contig name -> sequence, in file order."""
    contigs: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]
            contigs[name] = ""
        else:
            contigs[name] += line
    return contigs


def read_fastq(path: Path) -> dict[str, str]:
    """Read name -> sequence, sorted by name (collate's order isn't stable)."""
    with gzip.open(path, "rt") as f:
        lines = f.read().splitlines()
    reads = {lines[i][1:]: lines[i + 1] for i in range(0, len(lines), 4)}
    return dict(sorted(reads.items()))


@pytest.mark.asyncio
async def test_samtools_faidx():
    """Test samtools faidx creates .fai index file."""
    ref = Reference(path=GENERAL_FIXTURES_DIR / "GRCh38_TP53.fa", build="GRCh38")

    result = await samtools_faidx(ref)

    assert isinstance(result, ReferenceIndex)
    assert result.tool == "samtools_faidx"
    assert result.build == "GRCh38"
    assert result.path is not None
    assert (await result.fetch()).exists()
    assert result.path.name.endswith(".fai")


@pytest.mark.asyncio
async def test_samtools_faidx_missing_file():
    """Test that samtools_faidx raises error when reference file is missing."""
    ref = Reference(path=Path("/nonexistent/path/ref.fasta"), build="GRCh38")

    with pytest.raises((FileNotFoundError, RuntimeError)):
        await samtools_faidx(ref)


@pytest.mark.asyncio
async def test_extract_contigs_keeps_only_the_named_contig():
    """extract_contigs writes one whole contig, unchanged, under the new build."""
    ref = Reference(path=REGION_REF, build="toy")

    result = await extract_contigs(ref, ["ctgB"], "toy_ctgB")

    assert isinstance(result, Reference)
    assert result.build == "toy_ctgB"
    extracted = read_fasta(await result.fetch())
    assert list(extracted) == ["ctgB"]
    assert len(extracted["ctgB"]) == 800
    assert extracted["ctgB"] == read_fasta(REGION_REF)["ctgB"]


@pytest.mark.asyncio
async def test_extract_contigs_follows_the_requested_order():
    """Contigs come out in the order asked for, not the reference's."""
    ref = Reference(path=REGION_REF, build="toy")

    result = await extract_contigs(ref, ["ctgB", "ctgA"], "toy_swapped")

    assert list(read_fasta(await result.fetch())) == ["ctgB", "ctgA"]


@pytest.mark.asyncio
async def test_extract_contigs_names_the_missing_contigs():
    """A contig the reference lacks fails, naming every one that is missing."""
    ref = Reference(path=REGION_REF, build="toy")

    with pytest.raises(ValueError, match="ctgY.*ctgZ"):
        await extract_contigs(ref, ["ctgA", "ctgY", "ctgZ"], "toy_bad")


@pytest.mark.asyncio
async def test_extract_contigs_without_an_index_names_samtools_faidx(tmp_path):
    """A reference with no .fai fails, naming the task that makes it."""
    fasta = tmp_path / "region_ref.fa"
    shutil.copy(REGION_REF, fasta)

    with pytest.raises(FileNotFoundError, match="samtools_faidx"):
        await extract_contigs(Reference(path=fasta, build="toy"), ["ctgA"], "toy_a")


def region_alignment() -> Alignment:
    """The fixture BAM (coordinate-sorted, indexed) as an Alignment of sample S1."""
    return Alignment(path=REGION_BAM, sample_id="S1", sorted="coordinate")


@pytest.mark.asyncio
async def test_subset_reads_keeps_pairs_that_map_in_the_region():
    """Only pairs with both mates passing MAPQ in the contig come out, paired by name."""
    r1, r2 = await subset_reads(region_alignment(), ["ctgA"])

    assert isinstance(r1, R1) and isinstance(r2, R2)
    reads_1, reads_2 = read_fastq(await r1.fetch()), read_fastq(await r2.fetch())
    # Alow has both mates below MAPQ 20, Amix one, X1's mate 2 is on ctgB.
    assert list(reads_1) == ["A1", "A2", "A3", "A4"]
    assert list(reads_2) == ["A1", "A2", "A3", "A4"]
    ref = read_fasta(REGION_REF)["ctgA"]
    assert reads_1["A1"] == ref[99:149]
    # Mate 2 aligned to the reverse strand: FASTQ holds the original read.
    assert reads_2["A1"] == ref[249:299].translate(COMPLEMENT)[::-1]


@pytest.mark.asyncio
async def test_subset_reads_wires_mates_and_sample():
    """R1 and R2 point at each other, both in the store, under the alignment's sample."""
    r1, r2 = await subset_reads(region_alignment(), ["ctgB"])

    assert (r1.sample_id, r2.sample_id) == ("S1", "S1")
    assert (r1.mate_cid, r2.mate_cid) == (r2.cid, r1.cid)
    stored_r1 = await assemble(asset="r1", sample_id="S1")
    stored_r2 = await assemble(asset="r2", sample_id="S1")
    assert [(a.cid, a.mate_cid) for a in stored_r1] == [(r1.cid, r2.cid)]
    assert [(a.cid, a.mate_cid) for a in stored_r2] == [(r2.cid, r1.cid)]
    assert list(read_fastq(await r1.fetch())) == ["B1", "B2", "B3"]


@pytest.mark.asyncio
async def test_subset_reads_over_several_regions_keeps_cross_contig_pairs():
    """A pair split across two contigs is kept once both contigs are asked for."""
    r1, r2 = await subset_reads(region_alignment(), ["ctgA", "ctgB"])

    expected = ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "X1"]
    assert sorted(read_fastq(await r1.fetch())) == expected
    assert sorted(read_fastq(await r2.fetch())) == expected


@pytest.mark.asyncio
async def test_subset_reads_min_mapq_zero_keeps_low_quality_pairs():
    """Lowering min_mapq lets the pairs the default drops through."""
    r1, _ = await subset_reads(region_alignment(), ["ctgA"], min_mapq=0)

    assert sorted(read_fastq(await r1.fetch())) == [
        "A1",
        "A2",
        "A3",
        "A4",
        "Alow",
        "Amix",
    ]


@pytest.mark.asyncio
async def test_subset_reads_drops_pairs_with_a_mate_outside_the_region():
    """A1's mates sit at 100 and 250, A2's at 200 and 350, A3's at 300 and 450."""
    r1, _ = await subset_reads(region_alignment(), ["ctgA:90-420"])

    assert list(read_fastq(await r1.fetch())) == ["A1", "A2"]
    r1, _ = await subset_reads(region_alignment(), ["ctgA:90-300"])
    assert list(read_fastq(await r1.fetch())) == ["A1"]


@pytest.mark.asyncio
async def test_subset_reads_without_an_index_names_sort_sam(tmp_path):
    """An alignment with no index fails, naming the task that makes one."""
    bam = tmp_path / "region_reads.bam"
    shutil.copy(REGION_BAM, bam)

    with pytest.raises(FileNotFoundError, match="sort_sam"):
        await subset_reads(Alignment(path=bam, sample_id="S1"), ["ctgA"])


@pytest.mark.asyncio
async def test_subset_reads_with_no_pairs_fails():
    """A region holding no pairs fails rather than storing empty FASTQs."""
    with pytest.raises(RuntimeError, match="No read pairs"):
        await subset_reads(region_alignment(), ["ctgA:1-50"])
