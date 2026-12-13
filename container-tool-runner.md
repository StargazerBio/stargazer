---
title: container-tool-runner
status: later
priority: normal
created: 2026-12-12
blocked_by:
  - copilot-user-role
---

The helper a command-line task runs its tool through, and `haplotype_caller` as the one task using it. On the cluster the tool is a container task in its own image; anywhere else it's a subprocess, as now. The design and the measurements behind it are in [[container-tasks]].

This is where the migration is decided: compare the converted task with today's on a whole-genome-sized BAM, then go on or stop.

## Plan

### Piece 1: companions without their bytes

- [ ] `Asset.files()` in `src/stargazer/assets/asset.py`: this asset's `File` and its companions', by filename, from `StorageClient.companions()` and nothing downloaded. It skips a companion named like the asset, as `fetch()` does
- [ ] `Reference.contigs()` downloads only the `.fai`. Today it fetches the whole reference and every index to read a few lines

### Piece 2: store a file that's already in the store

- [ ] `Asset.store()` takes a `File` as well as a `Path`, for the asset and for `companions`. A `File` is streamed through `CidBuilder`, then indexed where it is with `StorageClient.adopt()`
- [ ] Read ahead in parallel ranges and feed the builder in order. One stream measured 58 MiB/s, which is about 30 minutes for a 100 GB BAM. Record what the ranges reach on 1 and 2 CPUs

### Piece 3: `run_tool`

- [ ] `src/stargazer/utils/tool.py`:

```python
@dataclass(frozen=True)
class Output:
    """A path in the tool's output directory."""
    name: str


async def run_tool(
    name: str, image: str, cmd: Sequence[Any], *,
    outputs: Sequence[str], resources: flyte.Resources,
) -> dict[str, File | Path]:
    """Run `cmd`; return its `outputs` by name. An Asset in `cmd` becomes its staged path."""
```

On the cluster (`flyte.ctx().is_in_cluster()`, as `require_cluster_storage()` asks):

```python
files = await _staged(a for a in cmd if isinstance(a, Asset))   # {filename: File}, companions included
args = [f"/var/inputs/{a.path.name}" if isinstance(a, Asset)
        else f"/var/outputs/{a.name}" if isinstance(a, Output) else str(a) for a in cmd]
# Copilot reports a missing output in place of the tool's own error, so a
# failed tool leaves its outputs there, empty, and exits with its own code.
guard = f'"$@" || {{ rc=$?; cd /var/outputs && touch {shlex.join(outputs)}; exit $rc; }}'
task = ContainerTask(
    name=name, image=image, command=["sh", "-c", guard, name, *args],
    inputs=dict.fromkeys(files, File), outputs=dict.fromkeys(outputs, File),
    resources=resources,
)
flyte.TaskEnvironment.from_task(name, task)   # a task built in a task needs an environment
```

Anywhere else: `fetch()` each asset, put outputs under `temp_dir()`, and `run()` the same list.

- [ ] Two different files with one name can't share `/var/inputs`: raise, naming both. The same CID twice is fine
- [ ] An asset with no CID can't be staged on the cluster: raise
- [ ] `outputs` is what's collected, and `Output` is only a path, so a prefix (`bwa index -p`) or an index the tool writes on its own needs no special case
- [ ] No `cache=` here. `adopt()` deletes a duplicate's file and a user can delete an asset, and either leaves a cached result pointing at nothing. [[data-aware-caching]] settles that first
- [ ] Image tags live beside the tasks that use them, pinned to a full biocontainers tag

### Piece 4: no wrapper action inside a workflow

- [ ] An environment for the command-line tasks whose tasks run in the caller's pod. Measured on the tenant with this class: 12 calls from one workflow made 12 container actions and no others, and the same task submitted on its own was two actions

```python
class InCallerTask(AsyncFunctionTaskTemplate):
    """A task that runs in its caller's pod when a task calls it, and as its own action when run alone."""

    def __call__(self, *args, **kwargs):
        return self.forward(*args, **kwargs)

    async def aio(self, *args, **kwargs):
        return await self.forward(*args, **kwargs)


TaskPluginRegistry.register(InCaller, InCallerTask)
```

- [ ] `.override(resources=...)` on such a task must reach its container. `crop-gmm` sizes `bwa_mem2_mem` that way, and a call in the caller's pod would drop it silently. Same for `retries` and `timeout`
- [ ] A unit test that calling one inside a local run starts only the tool, and that the registry still lists it with its types

### Piece 5: `haplotype_caller`

```python
gvcf = f"{alignment.sample_id}.g.vcf"
out = await run_tool(
    "gatk_haplotype_caller", GATK_IMAGE,
    ["gatk", "HaplotypeCaller", "-R", ref, "-I", alignment, "-O", Output(gvcf),
     "--emit-ref-confidence", "GVCF"],
    outputs=[gvcf, f"{gvcf}.idx"], resources=GATK_RESOURCES,
)
return await Variants.store(out[gvcf], ..., companions={VariantsIndex: out[f"{gvcf}.idx"]})
```

- [ ] Its existing test passes unchanged in the tasks tier, which covers the subprocess side
- [ ] A unit test that the GATK version in the image tag is the one `env.py.pixi.lock` holds
- [ ] `docs/architecture/tasks.md`, `docs/guides/writing-a-task.md` and the `tasks-and-workflows` skill describe `run_tool`
- [ ] A `flyte-container-tasks` wiki page with the copilot behaviour measured in [[container-tasks]]

## Verification recipe

TOOL-RUNNER: the converted task on the tenant, as a test account.

1. Run `haplotype_caller` on the TP53 alignment and reference. Passes: 2429 records, identical to the same call on `main`; the GVCF and its index are in the index, and `fetch()` in another pod brings both.
2. Run it on an alignment whose reference has no `.dict`. Passes: the parent's error holds GATK's own message, not "file not found at path".
3. Read the container pod's environment. Passes: no `PINATA_JWT` and no API key.
4. A BAM of 50 GB or more through `main` and the branch. Record wall time, the wrapper's share of it, and peak disk.
5. The same notebook cell **On this machine**, in a hosted pod whose header lists the tools.

**Decide:** go on if step 4's added time is small beside the tool's own.

Related: [[board]], [[container-tasks]], [[copilot-user-role]], [[incremental-cid]], [[run-modes]], [[flyte-io]], [[flyte-errors]]
