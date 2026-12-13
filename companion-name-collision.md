---
title: companion-name-collision
status: backlog
priority: high
created: 2026-12-12
---

A companion whose bytes are already stored under another file name comes back under that first name, so the tool that needs it beside its parent can't find it.

`StorageClient.upload` reuses the stored copy of a CID and keeps its `name` (`_stored_copy`, then `_index_as`), and `Asset.fetch` places each companion under its row's name. An index holds no file name, so two VCFs that differ only in their header or sample label can have byte-identical `.tbi` files.

**Seen** on the tenant, run `u9frdtpglx84f57j8kmt` of the crop-gmm notebook: `c06-check.merged.raw.vcf.gz`'s index was fetched as `c06-pickup.merged.raw.vcf.gz.tbi`, and `gatk VariantsToTable` failed with "An index is required but was not found". Rerunning the same data under another cohort ID is enough to risk it.

There is a second half: the index holds one row per CID, so storing the same index for a second parent also moves `companion_of` off the first one (inferred from `_index_as`'s upsert, not reproduced). Naming companions after their parent on fetch would fix the name but not that; contextual records, in [[asset-record-identity]], would fix both.

Reproduce: store two parents with different names and one identical companion file each, then fetch both and list their directories.

Related: [[board]], [[asset-record-identity]], [[stale-companion-cache]]
