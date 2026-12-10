---
title: region-subset
status: doing
priority: normal
created: 2026-12-09
pr: 222
---

Bounded germline runs need the inputs cut down to a chromosome or interval: the reference, its known-sites VCF and the reads. crop-gmm's notebook does all three by hand (`subset_reference_to_contig` with awk and bcftools, `subset_reads_to_contig` with bwa, awk and a read-name set), about 120 lines that any variant-calling workflow wanting a test-sized run would repeat. These become generic SDK tasks on `gatk_env`, using the tools its image already has (samtools, gatk), so the image needs no new package.

## Plan

- [ ] `extract_contigs(ref, contigs, build) -> Reference`: `samtools faidx` the named whole contigs into a new FASTA stored under the new build (whole contigs only, so names stay valid downstream). Indexing stays the existing tasks' job.
- [ ] `subset_variants(vcf, regions) -> <same asset type>`: `gatk SelectVariants -L` per region, for known sites or any VCF, indexed output as the existing VCF tasks store it.
- [ ] `subset_reads(alignment, regions, min_mapq=20) -> (R1, R2)`: from a coordinate-sorted, indexed alignment, `samtools view -q` the regions, collate, `samtools fastq` to paired R1/R2 with `mate_cid` wired, singletons dropped. Pairs with one mate in the region and one outside are dropped too; document it.
- [ ] Tasks-tier tests in `gatk_env`'s image with small generated fixtures, literal expected contigs/record counts.
- [ ] Docs: tasks catalog and the relevant architecture doc.

Related: [[board]], [[remote-fetch]]
