"""
### Stargazer tasks for bioinformatics workflows.

spec: [docs/architecture/tasks.md](../architecture/tasks.md)
"""

from stargazer.tasks.gatk.apply_bqsr import apply_bqsr
from stargazer.tasks.gatk.apply_vqsr import apply_vqsr
from stargazer.tasks.gatk.base_recalibrator import base_recalibrator
from stargazer.tasks.gatk.combine_gvcfs import combine_gvcfs
from stargazer.tasks.gatk.create_sequence_dictionary import create_sequence_dictionary
from stargazer.tasks.gatk.haplotype_caller import haplotype_caller
from stargazer.tasks.gatk.index_feature_file import index_feature_file
from stargazer.tasks.gatk.joint_call_gvcfs import joint_call_gvcfs
from stargazer.tasks.gatk.mark_duplicates import mark_duplicates
from stargazer.tasks.gatk.merge_bam_alignment import merge_bam_alignment
from stargazer.tasks.gatk.select_variants import subset_known_sites, subset_variants
from stargazer.tasks.gatk.sort_sam import sort_sam
from stargazer.tasks.gatk.variant_recalibrator import variant_recalibrator
from stargazer.tasks.general.bwa import bwa_index, bwa_mem
from stargazer.tasks.general.bwa_mem2 import bwa_mem2_index, bwa_mem2_mem
from stargazer.tasks.general.samtools import (
    extract_contigs,
    samtools_faidx,
    subset_reads,
)
from stargazer.tasks.scrna.cluster import cluster
from stargazer.tasks.scrna.find_markers import find_markers
from stargazer.tasks.scrna.normalize import normalize
from stargazer.tasks.scrna.qc_filter import qc_filter
from stargazer.tasks.scrna.reduce_dimensions import reduce_dimensions
from stargazer.tasks.scrna.select_features import select_features

__all__ = [
    "apply_bqsr",
    "apply_vqsr",
    "base_recalibrator",
    "bwa_index",
    "bwa_mem",
    "bwa_mem2_index",
    "bwa_mem2_mem",
    "cluster",
    "combine_gvcfs",
    "create_sequence_dictionary",
    "extract_contigs",
    "find_markers",
    "haplotype_caller",
    "index_feature_file",
    "joint_call_gvcfs",
    "mark_duplicates",
    "merge_bam_alignment",
    "normalize",
    "qc_filter",
    "reduce_dimensions",
    "samtools_faidx",
    "select_features",
    "sort_sam",
    "subset_known_sites",
    "subset_reads",
    "subset_variants",
    "variant_recalibrator",
]
