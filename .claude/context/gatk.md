---
sources:
  - src/stargazer/tasks/gatk/env.py
  - src/stargazer/tasks/gatk/__init__.py
---

# GATK

The Broad Institute's Genome Analysis Toolkit, which most of Stargazer's germline tasks wrap. It's installed in `gatk_env`'s image from bioconda's `gatk4`, listed in the header of `src/stargazer/tasks/gatk/env.py`.

**The help was captured from GATK 4.6.2.0**, in `gatk_env`'s image. The image installs the `gatk4` that `src/stargazer/tasks/gatk/env.py.pixi.lock` pins, so when a flag matters, check that version (or `gatk --version` in the image) against the help's `Version:` line.

| Tool | Help |
|------|------|
| AnalyzeCovariates | [[gatk-analyzecovariates]] |
| ApplyBQSR | [[gatk-applybqsr]] |
| ApplyVQSR | [[gatk-applyvqsr]] |
| BaseRecalibrator | [[gatk-baserecalibrator]] |
| CombineGVCFs | [[gatk-combinegvcfs]] |
| CreateSequenceDictionary | [[gatk-createsequencedictionary]] |
| GenomicsDBImport | [[gatk-genomicsdbimport]] |
| GenotypeGVCFs | [[gatk-genotypegvcfs]] |
| HaplotypeCaller | [[gatk-haplotypecaller]] |
| IndexFeatureFile | [[gatk-indexfeaturefile]] |
| MarkDuplicates | [[gatk-markduplicates]] |
| MergeBamAlignment | [[gatk-mergebamalignment]] |
| SortSam | [[gatk-sortsam]] |
| VariantRecalibrator | [[gatk-variantrecalibrator]] |

The tasks that wrap these tools, and the task each tool maps to, are in `docs/reference/catalog.md`; the modules are `src/stargazer/tasks/gatk/<task>.py`. `joint_call_gvcfs` needs the amd64 image (`IMAGE_PLATFORM` in `images.py` says why).

## Related

- [[tool-help]]: how the help is captured
- [[parabricks]]: the GPU equivalents of these tools
