---
sources:
  - "[[flyte-v2-docs]]"
  - "[[flyte-sdk-examples]]"
  - src/stargazer/caching.py
  - src/stargazer/assets/transformer.py
  - src/stargazer/workflows
---

# Flyte caching

Whether a task call reuses an earlier result. Source: [[flyte-sdk-examples#7. Caching]].

- **`cache` is set on the environment, the decorator or an override**, as a string or a `flyte.Cache` ([[flyte-task-environments]]).
- **`"auto"`** (or `Cache(behavior="auto")`) reruns only when the code or the inputs change.
- **`Cache(behavior="override", version_override="v2")`** reruns only when the version changes.
- **`ignored_inputs`** leaves named inputs out of the cache key.
- **`"disable"`** never caches.
- **`flyte.with_runcontext(overwrite_cache=True)`** reruns everything in that run and refreshes the cache.
- **A cache key** is a hash of the inputs, the task's name and interface, and the cache version. A dataclass input is hashed as its whole msgpack bytes unless its literal carries a `hash`, which stands in for them (`flyte/_internal/runtime/convert.py`). `"auto"`'s version is `FunctionBodyPolicy`, the task function's own source; a `CachePolicy` on `Cache(policies=[...])` replaces it, and `Cache(salt=...)` reaches every policy.
- **A cached result is an output literal,** not a check on the files it names, so a result can name a file that was deleted since.
- **Local mode** keeps its cache in `local-cache/cache.db` in the config file's directory (`~/.flyte`), shared by every run and every checkout. It reads no `overwrite_cache`; `disable_run_cache=True` runs the task without reading or writing the cache. A task run as the first step (`flyte.run(task)`) goes through the controller directly, not through the task's `__call__`.
- **`@flyte.trace`** adds checkpoints inside a task, finer than the task cache ([[flyte#The model]]).

## In Stargazer

- The `cache=` on each workflow's decorator in `src/stargazer/workflows/`: `"disable"`, since a workflow queries.
- `task_cache()`, the environments' `cache=`, in `src/stargazer/caching.py`: a custom `CachePolicy` hashing what a task runs on, in place of the function body. The task class beside it, registered through `flyte.extend.TaskPluginRegistry` and set as each environment's `plugin_config`, calls again, under a salt of the gone CIDs, when a result names a deleted file.
- The asset transformer in `src/stargazer/assets/transformer.py`: a type transformer registered for `Asset`, found through the type engine's walk up the class hierarchy, setting the literal's `hash` to an asset's content.
- `fresh_run()` in `src/stargazer/caching.py`: the run options for one task run on its own, `overwrite_cache` on a cluster and `disable_run_cache` locally.
