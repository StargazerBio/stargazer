"""Generate the region-subset fixtures in gatk_env's image (samtools and gatk on PATH).

    docker run --rm --platform linux/amd64 -v "$PWD/tests/fixtures/general:/data" \
        <gatk image> python /data/generate_region_fixtures.py /data

Writes a two-contig reference (`region_ref.fa` + `.fai`), a known-sites VCF
(`region_known.vcf` + `.idx`) and a coordinate-sorted, indexed BAM
(`region_reads.bam` + `.bai`) whose read pairs are:

    ctgA: A1-A4 (both mates MAPQ 60), Alow (both MAPQ 5), Amix (MAPQ 60 and 5)
    ctgB: B1-B3 (both mates MAPQ 60)
    X1:   mate 1 on ctgA, mate 2 on ctgB (both MAPQ 60)
"""

import random
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1])
READ_LEN = 50
COMP = str.maketrans("ACGT", "TGCA")

rng = random.Random(7)
contigs = {
    name: "".join(rng.choices("ACGT", k=n))
    for name, n in (("ctgA", 1200), ("ctgB", 800))
}

with open(out / "region_ref.fa", "w") as fa:
    for name, seq in contigs.items():
        fa.write(f">{name}\n")
        fa.writelines(seq[i : i + 60] + "\n" for i in range(0, len(seq), 60))
subprocess.run(["samtools", "faidx", str(out / "region_ref.fa")], check=True)


def pair(name, c1, p1, q1, c2, p2, q2):
    """SAM lines for a proper pair: mate 1 forward at (c1, p1), mate 2 reverse at (c2, p2)."""
    s1 = contigs[c1][p1 - 1 : p1 - 1 + READ_LEN]
    s2 = contigs[c2][p2 - 1 : p2 - 1 + READ_LEN]
    qual = "I" * READ_LEN
    same = c1 == c2
    rn2 = "=" if same else c2
    rn1 = "=" if same else c1
    tlen = p2 + READ_LEN - p1 if same else 0
    return [
        f"{name}\t{99 if same else 97}\t{c1}\t{p1}\t{q1}\t{READ_LEN}M\t{rn2}\t{p2}\t{tlen}\t{s1}\t{qual}",
        f"{name}\t{147 if same else 145}\t{c2}\t{p2}\t{q2}\t{READ_LEN}M\t{rn1}\t{p1}\t{-tlen}\t{s2}\t{qual}",
    ]


pairs = []
for i in range(1, 5):
    pairs.append(pair(f"A{i}", "ctgA", 100 * i, 60, "ctgA", 100 * i + 150, 60))
pairs.append(pair("Alow", "ctgA", 700, 5, "ctgA", 850, 5))
pairs.append(pair("Amix", "ctgA", 750, 60, "ctgA", 900, 5))
for i in range(1, 4):
    pairs.append(pair(f"B{i}", "ctgB", 100 * i, 60, "ctgB", 100 * i + 150, 60))
pairs.append(pair("X1", "ctgA", 1000, 60, "ctgB", 600, 60))

with open(out / "region_reads.sam", "w") as sam:
    sam.write("@HD\tVN:1.6\tSO:unsorted\n")
    for name, seq in contigs.items():
        sam.write(f"@SQ\tSN:{name}\tLN:{len(seq)}\n")
    sam.write("@RG\tID:S1\tSM:S1\tPL:ILLUMINA\n")
    for lines in pairs:
        sam.writelines(line + "\tRG:Z:S1\n" for line in lines)
subprocess.run(
    [
        "samtools",
        "sort",
        "-o",
        str(out / "region_reads.bam"),
        str(out / "region_reads.sam"),
    ],
    check=True,
)
subprocess.run(
    ["samtools", "index", str(out / "region_reads.bam"), str(out / "region_reads.bai")],
    check=True,
)
(out / "region_reads.sam").unlink()

with open(out / "region_known.vcf", "w") as vcf:
    vcf.write("##fileformat=VCFv4.2\n")
    for name, seq in contigs.items():
        vcf.write(f"##contig=<ID={name},length={len(seq)}>\n")
    vcf.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
    for name, positions in (
        ("ctgA", (50, 300, 600, 900, 1100)),
        ("ctgB", (80, 400, 700)),
    ):
        for pos in positions:
            ref = contigs[name][pos - 1]
            alt = "ACGT"[("ACGT".index(ref) + 1) % 4]
            vcf.write(f"{name}\t{pos}\t.\t{ref}\t{alt}\t.\t.\t.\n")
subprocess.run(
    ["gatk", "IndexFeatureFile", "-I", str(out / "region_known.vcf")], check=True
)
