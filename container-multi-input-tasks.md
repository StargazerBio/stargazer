---
title: container-multi-input-tasks
status: later
priority: normal
created: 2026-12-12
blocked_by:
  - container-tool-runner
---

The GATK tasks that take a list of assets or run more than one step, moved to `run_tool`. Flyte can't put a list into a container task's command, but `run_tool` builds the command per call, so a repeated flag stays a Python loop.

## Plan

- [ ] `base_recalibrator`: `--known-sites` per site, each site's index staged as its companion
- [ ] `combine_gvcfs`: `-V` per GVCF
- [ ] `variant_recalibrator`: `--resource:<name>,known=…` then the asset, per resource. Outputs: the recal file, its `.idx` and the tranches
- [ ] `apply_vqsr`: the tranches file is the model's companion, so it's staged already. The task still looks it up, to name it in the command and to refuse a model without one
- [ ] `subset_variants`, `subset_known_sites`: `-L` per region. The index check asks `files()` rather than the disk. The output has its input's name, in the other directory
- [ ] `joint_call_gvcfs`: both GATK steps in one container, since the GenomicsDB workspace has to stay on one disk. A short script takes the paths as arguments:

```python
script = (
    'set -e; ref=$1; out=$2; shift 2; db=$(mktemp -d)/db; '
    'gatk GenomicsDBImport --genomicsdb-workspace-path "$db" "$@"; '
    'gatk GenotypeGVCFs -R "$ref" -V "gendb://$db" -O "$out"'
)
cmd = ["bash", "-c", script, "joint_call", ref, Output(vcf),
       *flags("-V", gvcfs), *flags("-L", intervals)]
```

  `-V` per GVCF replaces the sample map, which would be a file to write first. It takes sample names from the GVCFs' headers, not from `sample_id`, so check that the two agree. Measured 2026-12-12 with the biocontainer under docker: the three TP53 GVCFs give a VCF with all three samples, and its index
- [ ] Two GVCFs with one filename (the same sample called twice) are refused by name. `joint_call_gvcfs` can't use such a pair anyway
- [ ] A cohort of 100 samples is 200 staged files. Check that the command and the pod spec stay within their limits

## Verification

- The tasks tier for `tests/tasks/gatk`, unchanged and passing.
- On the tenant: the three TP53 GVCFs through `joint_call_gvcfs`, and the VQSR pair, with records matching `main`'s.
- `joint_call_gvcfs` on 100 GVCFs made from the fixtures under distinct sample names.

Related: [[board]], [[container-tasks]], [[container-tool-runner]], [[vqsr-tranches-companion]], [[gatk]]
