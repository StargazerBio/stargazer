---
title: explorer-sdk-entries
status: doing
priority: low
created: 2026-10-27
---

The dashboard's asset explorer lists the built-in notebooks under its
Stargazer source (ticket [[unified-asset-explorer]]). The SDK's tasks and
workflows could be Stargazer entries too, from the registry the MCP server
lists them with, each detail card showing its signature. Left out of the
explorer until someone wants them.

## Implementation

Infra branch `feat/explorer-sdk-entries`.

- [ ] List installed SDK tasks and workflows from `TaskRegistry` under Stargazer, with content-derived catalog IDs and task/workflow type chips.
- [ ] Show the description and Python signature in a read-only detail card in both explorer views. SDK entries have no file download or notebook actions.
- [ ] Update the explorer contract and verify routes, filters and detail cards.

## Verification recipe

1. Open the dashboard with Stargazer enabled. Tutorials, tasks and workflows appear together; task/workflow chips narrow the listing.
2. Search `apply_vqsr`, select it in List and Graph, and check its typed inputs, optional `None` default and return type. No Download, Edit metadata or launch controls appear.
3. Select `germline_short_variant_discovery`; its signature includes `sample_ids: list[str]` and `cohort_id: str = 'cohort'` and returns `Variants`.
4. Select the Tasks tutorial: its notebook launch, workspace copy and download actions still appear. Switching off Stargazer removes SDK entries.
5. Exercise the same listing and filtering on the devbox and the test account's tenant dashboard. Stop test apps and check live runs.

Related: [[board]].
