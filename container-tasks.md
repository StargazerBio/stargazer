---
title: container-tasks
status: later
priority: low
created: 2026-12-12
---

Run the command-line tasks' tools as [Flyte container tasks](https://www.union.ai/docs/v2/union/user-guide/tasks/task-programming/container-tasks.md): the tool runs in a stock image (biocontainers) with no SDK in it, and the Stargazer task around it only handles assets. This ticket holds the evaluation, the design and the order of the work. The pieces are the tickets under Order.

**Shelved, 2026-12-12.** It works, but not for what it costs on Union: signed links, a storage grant, a setup container, a second CID program, and two ways to run every tool. Most of the gain comes without it. Re-runs that skip finished work are [[data-aware-caching]], tools are already sized one by one with `.override(resources=...)`, and a workflow can run `preprocess_sample` in its own pod today. Only stock tool images and a tool pod without our keys need container tasks. Pick it up again if Union's copilot comes to run as the project's role, or if one of those two becomes the reason. The tickets under Order stay `later`, with what was measured.

## Verdict

No nesting is added: a workflow starts each tool directly, with no wrapper action in between.

Feasible, with one blocker and a moderate change to the SDK. Task names, signatures and stored keyvalues stay as they are, so the MCP server, the notebooks' dispatch and callers don't change.

**Blocked until the file access is settled.** Flyte stages a container task's files with its copilot containers, and they don't run as the user's role, so they can't read or write the user's bucket. Nothing below ships until [[copilot-user-role]] is settled. Signed links for inputs and a write-only grant for outputs would settle it without Union.

**The gate after the first task.** [[container-tool-runner]] converts `haplotype_caller` alone and measures it against today's. Go on only if the whole task is no slower at whole-genome size.

### What it buys

- **A task cache that works.** Container tasks version their cache by image and command, and take companions as declared inputs. Assets already carry their CID as the file's hash, so the cache keys on content. That settles most of [[data-aware-caching]].
- **Nothing of ours in the tool's pod.** No SDK, Pinata key or API key beside third-party binaries.
- **Each tool has its own version, image and resources.** A GATK bump is one image tag, with no relock or rebuild for the cluster.
- **Light parents.** A wrapper no longer downloads its inputs, so it needs no tool-sized memory or disk.
- **The exact command is in the run's page**, as the task's own spec.

### What it costs

- **A second implementation of the CID.** Stock images have no SDK, so each output is hashed in the tool's container by a small static program that the pod's setup puts there ([[container-tool-runner]]). No pod reads an output back. A unit test holds the program equal to `compute_cid`.
- **Two ways to run a tool.** On the cluster it's a container. On this machine it stays a subprocess in the kernel (decided in [[run-modes]]: no docker there). One helper hides the split.
- **Tool versions in two places**: the image tag, and `gatk_env`'s header, which the tasks tier and local runs still use. A unit test holds them equal.
- **One more action when a tool is run on its own**, from the MCP server or a notebook's `dispatch`: the task, and the container it starts. Something has to hold the typed assets and index the output, and no workflow is there to do it. Inside a workflow there's no such layer.

### What doesn't move

The six `scrna` tasks are Python over scanpy, so they stay. All 21 command-line tasks can move: 7 run one command on single inputs, 7 take lists or several steps, 7 are alignment and samtools.

## Measured, 2026-12-12

flyte 2.15.0, on the tenant and in Flyte's local mode, with the TP53 fixtures. "Shared storage" means `flytesnacks`, whose pods use Union's own bucket and role.

| Question | Result |
|---|---|
| Same output as today? | Yes. HaplotypeCaller in `quay.io/biocontainers/gatk4:4.6.2.0--py310hdfd78af_1` gave 2429 records, identical to `gatk_env`'s image (same SHA-1), locally and on Union's shared storage |
| Do companions land beside their file? | Yes, when each input's key is the filename (`inputs={"GRCh38.fa": File, "GRCh38.fa.fai": File, "GRCh38.dict": File}`) |
| Public files from an `https` URI? | Staged on the cluster. Refused in Flyte's local mode, which tries to mount the URL |
| Files over 5 GiB? | A 6 GiB output took 97 s as a whole action (generating it included), and a 6 GiB input 159 s |
| CID of a stored 6 GiB file, streamed back? | 106 s on 1 CPU (about 58 MiB/s, one stream), 170 MiB peak memory. Not done: see the next row |
| CID of a 6 GiB file where it was written? | 72 s as today (`compute_cid` in the tool's pod), 49 s with the static program in a stock samtools container, the same CID. 4 CPUs were no faster than 1, so the disk sets the pace (about 125 MiB/s). One run each |
| Server-side copy of 6 GiB? | Failed through Flyte's storage layer. `StorageClient.adopt()` needs no copy |
| Cache on content? | Same hashes at different URIs hit |
| In a per-user project? | Copilot gets 403 on the user's bucket, as `userflyterole` |
| An input copilot is refused? | The tool **starts anyway** with an empty `/var/inputs` |
| Tool fails, no output written? | The error is copilot's "file not found", and the tool's stderr is lost. Creating the declared outputs on failure brings back the exit code and stderr. OOM is reported as `OOMKilled` either way |
| Tool fails in Flyte's local mode? | **Passes silently** if the output file exists: `ContainerTask.execute` ignores the exit code |
| A container task built inside a task? | Fails with "no parent environment name" until `flyte.TaskEnvironment.from_task(name, task)` is called on it, unlike the docs' example |
| Waiting parents and the run's 10-action cap? | They hold slots: 10 parents each awaiting a child hung. See [[bound-nested-fanout]] |

Compressed image sizes: `stargazer-gatk` 1052 MB; biocontainers' gatk4 676 MB, samtools 49 MB, bwa with samtools 50 MB; an image with only the released SDK 282 MB.

Read in source, not run: `list[File]` inputs are staged as `0`, `1`, … by default, and `NAMED_DIR` names them by the URI's last segment, which for a gateway file is its CID. So neither replaces keys as filenames.

Shown later the same day in `u-pryce`: a workflow signed a link to a file in the user's bucket, 12 samtools containers read it, and each one's output came back to the workflow. The outputs went through Union's bucket, standing in for the write-only grant [[copilot-user-role]] proposes. The run's actions were the workflow and 12 containers, more than its 10 slots, and it didn't hang.

## Design

```mermaid
flowchart LR
  W[workflow or wrapper task: assets, companions, checks] -->|Files by reference, hash = CID| T[container task: stock image, one command]
  T -->|Files in the user's raw data, and their CIDs| W
  W -->|adopt in place, index| S[(store and index)]
```

- **The public task stays a Python task** (`@gatk_env.task`, typed assets in and out). Only its middle changes, from `fetch` + `run` + `store(path)` to `run_tool(...)` + `store(file)`. The registry reads `.func` and its type hints, which a bare `ContainerTask` doesn't have, so replacing the tasks outright would break the MCP server and dispatch.
- **A task that calls it runs it in its own pod.** The command-line tasks live on an environment whose tasks run in the caller's pod when another task calls them, and as an ordinary action when they're the run itself. Flyte picks the class from the environment's `plugin_config`, its supported extension point. So `await sort_sam(...)` in any workflow, a notebook's included, starts the container and nothing else, and nobody has to remember `.forward()`.
- **The container task is built per call**, with the command's real values, so the lists and flags stay ordinary Python.
- **Not `flyte.extras.shell`.** It sends the tool's stdout and stderr to files, so a failure on the cluster would show neither (read in source), and its inputs use `NAMED_DIR`.
- **Outputs are adopted where copilot wrote them.** A project's raw data is already in the user's own bucket, which expires only noncurrent versions, and `adopt()` indexes a file in place. The workflow handles names, CIDs and index rows, never an output's bytes.

## Order

1. [[copilot-user-role]], the blocker
2. [[container-tool-runner]]: the helper, and `haplotype_caller` on it. Decide here whether to go on
3. In any order, side by side: [[container-single-command-tasks]], [[container-multi-input-tasks]], [[container-alignment-tasks]]
4. [[container-germline-workflow]]: the workflows on the converted tasks, measured end to end
5. [[container-tasks-finish]]: the slim image and the leftovers

[[bound-nested-fanout]] is a bug in today's workflow, found on the way. It doesn't wait for any of this.

Worth reporting upstream, once the user agrees to post: the ignored exit code in local mode, and the tool starting after copilot is refused an input.

Related: [[board]], [[data-aware-caching]], [[run-modes]], [[per-user-storage-isolation]], [[flyte-io]], [[flyte-caching]], [[flyte-images]], [[gatk]]
