---
title: companion-name-collision
status: done
priority: high
created: 2026-12-12
pr: 239
---

A companion whose bytes are already stored under another file name comes back under that first name, so the tool that needs it beside its parent can't find it.

`StorageClient.upload` reuses the stored copy of a CID and keeps its `name` (`_stored_copy`, then `_index_as`), and `Asset.fetch` places each companion under its row's name. An index holds no file name, so two VCFs that differ only in their header or sample label can have byte-identical `.tbi` files.

**Seen** on the tenant, run `u9frdtpglx84f57j8kmt` of the crop-gmm notebook: `c06-check.merged.raw.vcf.gz`'s index was fetched as `c06-pickup.merged.raw.vcf.gz.tbi`, and `gatk VariantsToTable` failed with "An index is required but was not found". Rerunning the same data under another cohort ID is enough to risk it.

The row's keyvalues come from the latest registration of the bytes, but its name from the first. The fix takes both from the latest.

There is a second half, which this ticket leaves to [[asset-record-identity]]: the index holds one row per CID, so storing the same index for a second parent moves `companion_of` off the first one, which is then fetched with no index.

## Verification recipe

`pixi run pytest tests/utils/test_storage.py -k another_name`

## Outcome

Shipped in PR #239: storing bytes already in the store gives the record the new file's name as well as its keyvalues, so a companion is fetched under the name its parent expects. The bytes aren't transferred again.

Verified with a unit test that fails on the old `main` and passes now (unit tier 393 passed), the gatk and general tasks tier (37 passed), and a throwaway check in the gatk image where `gatk VariantsToTable` read the second of two VCFs sharing an index. Not rerun on the tenant, whose pods install the released SDK, so it reaches them with the next release.

Left: two parents still can't share one companion record, since the second store moves its `companion_of`. That is [[asset-record-identity]].

Related: [[board]], [[asset-record-identity]], [[stale-companion-cache]]
