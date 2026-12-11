---
title: region-subset
status: done
priority: normal
created: 2026-12-09
pr: 222
---

Bounded germline runs need the inputs cut down to a chromosome or interval: the reference, its known-sites VCF and the reads. crop-gmm's notebook does all three by hand (`subset_reference_to_contig` with awk and bcftools, `subset_reads_to_contig` with bwa, awk and a read-name set), about 120 lines that any variant-calling workflow wanting a test-sized run would repeat. These become generic SDK tasks on `gatk_env`, using the tools its image already has (samtools, gatk), so the image needs no new package.

## Plan

- [x] `extract_contigs(ref, contigs, build) -> Reference`: `samtools faidx` the named whole contigs into a new FASTA stored under the new build (whole contigs only, so names stay valid downstream). Indexing stays the existing tasks' job.
- [x] `subset_variants(vcf: Variants, regions) -> Variants` and `subset_known_sites(known_sites: KnownSites, regions) -> KnownSites` (a `KnownSites | Variants` union failed Flyte's type engine on the tenant, run un4n6rsrrr662jvl722h, so it's two tasks over one helper): `gatk SelectVariants -L` per region, for known sites or any VCF, indexed output as the existing VCF tasks store it.
- [x] `subset_reads(alignment, regions, min_mapq=20) -> (R1, R2)`: from a coordinate-sorted, indexed alignment, `samtools view -q` the regions, collate, `samtools fastq` to paired R1/R2 with `mate_cid` wired, singletons dropped. Pairs with one mate in the region and one outside are dropped too; document it.
- [x] Tasks-tier tests in `gatk_env`'s image with small generated fixtures, literal expected contigs/record counts.
- [x] Docs: tasks catalog and the relevant architecture doc.

## Outcome

Merged as #222: `extract_contigs`, `subset_reads`, `subset_variants` and `subset_known_sites` on `gatk_env`. Verified in the tasks tier and on the Union tenant (all but `subset_variants`, which only the tasks tier ran). Left: no notebook uses them yet; tepary aligns to the whole reference, so its mapped fraction needs every read.

Related: [[board]], [[remote-fetch]]
