---
title: Fix SDK audit findings
status: doing
priority: high
created: 2026-12-01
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

Related: [[board]], [[asset-record-identity]], [[runtime-proxy-responsibilities]]
