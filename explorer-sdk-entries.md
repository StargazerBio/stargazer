---
title: explorer-sdk-entries
status: done
pr: 73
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

- [x] List installed SDK tasks and workflows from `TaskRegistry` under Stargazer, with content-derived catalog IDs and task/workflow type chips.
- [x] Show the description and Python signature in a read-only detail card in both explorer views. SDK entries have no file download or notebook actions.
- [x] Update the explorer contract and verify routes, filters and detail cards.

## Verification recipe

1. Open the dashboard with Stargazer enabled. Tutorials, tasks and workflows appear together; task/workflow chips narrow the listing.
2. Search `apply_vqsr`, select it in List and Graph, and check its typed inputs, optional `None` default and return type. No Download, Edit metadata or launch controls appear.
3. Select `germline_short_variant_discovery`; its signature includes `sample_ids: list[str]` and `cohort_id: str = 'cohort'` and returns `Variants`.
4. Select the Tasks tutorial: its notebook launch, workspace copy and download actions still appear. Switching off Stargazer removes SDK entries.
5. Exercise the same listing and filtering on the devbox and the test account's tenant dashboard. Stop test apps and check live runs.

## Verification

Measured 2026-12-01, infra PR [73](https://github.com/StargazerBio/infra/pull/73).

- `uv run pytest -q`: 480 passed, 20 infrastructure tests deselected. The new SDK route test failed before implementation because `apply_vqsr` was absent, then passed. Ruff check and formatting pass.
- Code `d0d9b84` deployed to the devbox and tenant test dashboard (`u-pryce`), with the installed SDK registry's 23 tasks and 4 workflows beside the four tutorials.
- Browser: `apply_vqsr` shows its description and typed signature with `float | None = None`; `germline_short_variant_discovery` shows `sample_ids: list[str]`, `cohort_id: str = 'cohort'` and `Variants`. Switching to Graph preserves the signature card. SDK rows and cards have no download, edit or launch controls.
- Task chip on devbox: 23 of 37. Workflow chip on tenant: 4 of 157. Turning off Stargazer leaves 0 of 126 under the workflow filter and clears the detail card. Tasks tutorial still offers its notebook actions on both surfaces.
- Devbox workflow listing route returned all four signatures. No devbox browser console errors.
- Teardown: verification tabs closed, devbox dashboard confirmed STOPPED. No notebook/probe apps started; tenant notebook/probe apps stopped. Tenant dashboard kept available with its idle timer per the verification skill. No running runs in either test project or the tenant builder project. The commits after the deployed revision only fix a test and wrap a docstring.

## Outcome

Dropped: StargazerBio/infra#73 was closed without merging, and its branch is deleted. The dashboard explorer doesn't list SDK tasks or workflows.

Related: [[board]].
