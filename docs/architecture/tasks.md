# Task Model

Tasks are async Flyte v2 functions that perform a single bioinformatics operation. Each task receives typed `Asset` inputs, fetches them to disk, runs a tool against their paths, and stores its outputs as new assets via `store()`, writing them into the asset graph. For the full pattern with code, see [Writing a Task](../guides/writing-a-task.md).

## Conventions

- One task per function, one function per operation
- An output records the assets it was made from in `<asset>_cid` fields, so the asset graph can be queried for lineage
- Task files live in a domain subdirectory of `src/stargazer/tasks/` (`gatk/`, `general/`, `scrna/`), one file per tool
- Async is preferred for I/O operations
- Each task runs on a `TaskEnvironment` from its domain's `env.py` — `gatk_env` (GATK, BWA, BWA-MEM2, samtools; `general/` shares it) or `scrna_env` (scanpy) — whose image carries its tool and which sets its resources. A domain's packages import inside the task bodies, so importing a task needs only the core
- Outputs are written to a fresh temp directory per task, so samples run side by side don't collide

## Caching

A task call is reused when the call is the same as an earlier one. What counts as the same is set where each part lives:

- **Inputs are keyed on content.** An asset with a CID is its asset type, its CID and its declared fields; where its file sits, any extra metadata on it and its owner stamp don't count, so annotating a stored file or copying a public one into your own store doesn't run its tasks again, while a different file or a corrected `sample_id` does. A local file that was never stored is keyed on its bytes, so editing it runs the task again. This is `stargazer.assets.transformer`.
- **The version is the task's own body, under a salt.** Flyte's `auto` cache hashes the task function, so editing its body runs it again. The salt, `task_cache()` in `stargazer.caching`, set on each domain environment, is `CACHE_VERSION`, the domain's lock (the tools), and the store and owner the process is set to, so a tool upgrade runs tasks again and nothing is shared across stores or owners. Nothing else counts, `env.py`'s resources and the code a task calls included: bump `CACHE_VERSION` when a change to a shared helper alters results.
- **Workflows aren't cached.** A workflow queries the asset graph, so it runs every time, and the tasks it calls are reused where their inputs are unchanged: a re-run after a sample is added runs only that sample's tasks and the steps that gather across samples.
- **A cached result isn't checked against the store.** It names its files by CID and location, and either may be deleted later. Fetching one that was published finds the public copy ([Writing and reading](configuration.md#writing-and-reading)); fetching one that wasn't fails, naming the file, until the step that made it runs on its own.
- **A task run on its own runs.** `dispatch` and the MCP server's `run_task` run the one task asked for without reusing a stored result. On a cluster the new result replaces the stored one, which restores a deleted output; in local mode the stored one is left as it was, so a file that comes out with other bytes is only picked up once Flyte's local cache is cleared.

## Available Tasks

The MCP registry and the [Catalog](../reference/catalog.md#tasks) list the tasks `stargazer.tasks` exports.
