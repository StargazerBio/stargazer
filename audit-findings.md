---
title: Fix SDK audit findings
status: done
priority: high
created: 2026-12-01
pr: 192
---

Correct the audit's actionable defects in storage/cache handling, typed metadata, bundle registration, BWA process status, VQSR companion selection and MCP execution. Consolidate repeated BWA execution and async output collection. Preserve application logging on SDK import. Correct documentation and replace redundant tool runs with stronger behavioral assertions. Keep the one-row-per-CID contract unchanged; [[asset-record-identity]] owns that design decision. [[runtime-proxy-responsibilities]] owns the broader runtime restructuring.

## Verification recipe: SDK audit fixes

The SDK, MCP client and notebook must store and return the same typed assets while handling failed processes and concurrent cache access correctly.

### Sub-features

- Storage: an edited upload source leaves cached bytes intact; parallel downloads complete; failed bundle downloads create no index entry.
- Types: valid SDK metadata round-trips and wrong JSON value types are refused.
- Tools: both BWA process statuses matter; VQSR selects its model publisher's tranche.
- Execution: local and remote outputs restore their types without blocking MCP's event loop.
- Notebook: the built-in assets and execution tutorials export against an isolated store and their stored outputs agree with their metadata.

### How to get to it (user POV)

Import SDK assets/tasks, use the MCP tools, or open the built-in Assets and Execution tutorials.

### Driving it

1. Run `pixi run pytest -q` and `pixi run pytest -q -m postgres`.
2. Run `pixi run python cli/docker_task_tests.py`; inspect stored BAM/VCF/H5AD outputs in the task tests. The VQSR regression must first fail on the original implementation with the wrong public tranche, then pass on the fixed implementation.
3. Set all three STARGAZER storage paths to a fresh temporary directory, and `PINATA_JWT=`. Export the Assets and Execution tutorials with `pixi run marimo export html ...`; inspect the index and fetched bytes.
4. In the GATK task image, start the actual MCP server over stdio, upload the tiny reference through `upload_file`, execute `samtools_faidx` through `run_task`, and download and inspect the resulting index through `download_file`.
5. Run the devbox asset handoff and germline tests with `FLYTE_IMAGE_REGISTRY=localhost:30000`, if the configured local cluster is healthy.

### Gotchas

Keep all storage isolated and leave the user's real assets alone. Preserve existing locked versions when adding the direct Pydantic dependency; the domain and development Flyte versions must match.

## Verification evidence

PR: https://github.com/StargazerBio/stargazer/pull/192, commit `93a05cb9`.

- All pre-commit hooks passed; 329 unit tests.
- Task-image tests: 22 GATK/general and 12 scRNA passed. VQSR's conflicting-owner regression first failed with the original code (`Expected 11 elements in header line not a valid tranche`), then passed with the publisher-scoped selection.
- 20 Postgres tests passed.
- 2 devbox tests passed. Runs `rgw8gb4nsjh6pjxdjhw2`, `rwfkxdrvkr88286ww7qs`, `rcdqv2hfmqf9fl8ww2vh` all completed. The fixture now uses Flyte's configured discovery instead of a removed checkout-local config. A separately held rustfs port-forward made the cluster's storage reachable for this drive.
- Assets and Execution tutorials exported successfully. The execution export used a temporary local-persistence config and a uv overlay for its header's matplotlib dependency. All three persisted JSON summaries matched the expected sample/organism counts, index metadata and CIDs.
- Actual MCP stdio upload → `samtools_faidx` → download returned a typed storage record and `chrT\t4\t6\t4\t5\n` with the correct companion link.
- No Union, Pinata or DSQL calls. No apps started, no live test runs left; the temporary port-forward was stopped.

## Outcome

Shipped as StargazerBio/stargazer#192 (77e00446): the audit's storage, typed metadata, bundle registration, BWA status, VQSR companion selection, MCP execution and logging defects are fixed, with the duplicated execution paths consolidated and the docs corrected.

Verified with all pre-commit hooks including the unit tier, 22 GATK/general and 12 scRNA task-image tests, 20 Postgres tests, 2 devbox tests, both tutorial notebooks exported against an isolated store, and an MCP stdio upload, `samtools_faidx` and download round trip. The VQSR regression failed on the original code and passes now. No Union, Pinata or DSQL calls were made.

Left: the blob-versus-record identity decision is [[asset-record-identity]] and the runtime proxy restructuring is [[runtime-proxy-responsibilities]]. The README's full-provenance wording needs author review.

Related: [[board]], [[asset-record-identity]], [[runtime-proxy-responsibilities]]
