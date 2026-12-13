---
title: Separate blob identity from contextual asset records
status: later
priority: high
created: 2026-12-01
---

The index deliberately has one mutable metadata row per CID. Registering identical bytes for a second sample replaces the first sample association and can replace provenance. Decide whether contextual records or metadata revisions should have an identity separate from the CID used to deduplicate bytes. Preserve direct CID downloads and define how queries, companions and metadata edits select a contextual record. This is a schema and product-contract change, separate from the audit's corrective fixes.

Measured case (2026-12-12): two VCFs stored with byte-identical `.tbi` files. Storing the second moves the shared row's `companion_of` to it, and a fetch of the first then brings no index (`c1 ['c1.vcf.gz']`, `c2 ['c2.vcf.gz', 'c2.vcf.gz.tbi']`). Rerunning a cohort under another ID can do this, since a `.tbi` doesn't hold the cohort's name. The file name half of that collision is [[companion-name-collision]].

Related: [[board]], [[audit-findings]], [[companion-name-collision]]
