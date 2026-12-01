---
title: Separate blob identity from contextual asset records
status: later
priority: high
created: 2026-12-01
---

The index deliberately has one mutable metadata row per CID. Registering identical bytes for a second sample replaces the first sample association and can replace provenance. Decide whether contextual records or metadata revisions should have an identity separate from the CID used to deduplicate bytes. Preserve direct CID downloads and define how queries, companions and metadata edits select a contextual record. This is a schema and product-contract change, separate from the audit's corrective fixes.

Related: [[board]], [[audit-findings]]
