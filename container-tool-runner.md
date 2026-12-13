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

- [ ] `Asset.store()` takes a `File` as well as a `Path`, for the asset and for `companions`. A `File` whose hash is its CID is indexed where it is with `StorageClient.adopt()`, and its bytes aren't read
- [ ] A static `linux/amd64` program that prints a file's CID, run on each output after the tool. The prototype is 119 lines of Go on its standard library, 1.8 MB, and matched `compute_cid` on 12 of 12 sizes, at and around every boundary (one leaf, one node, two and three levels). It works in any image with `sh`
- [ ] It reaches the tool's container through the pod, not as an input. `run_tool` gives every container task one `PodTemplate`: a small init container copies the program onto a shared volume, which the tool's container mounts at `/sgtools`. So it isn't in the task's inputs, its signed links or its content cache. Measured on the tenant with BusyBox standing in for the program: the init container ran beside both copilot containers, and a stock samtools container ran the copied program on a staged input, with the right answer
- [ ] Its source lives in the repo, and CI publishes it as a public image of a few MB, holding the program and a way to copy itself, pinned by digest in `tool.py`
- [ ] A unit test that the program and `compute_cid` agree, on those sizes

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

Anywhere else, a hosted notebook's **On this machine** included: that's Flyte's local mode, where `is_in_cluster()` is false although the kernel is in a pod, and a pod has no docker. So no container task is built there, and the tool comes from the notebook's header, as today. `fetch()` each asset, put outputs under `temp_dir()`, and `run()` the same list.

- [ ] On success the guard also runs the CID program on each output. The CIDs come back as a small output, and each `File` is returned with its CID as its hash
- [ ] The CIDs come back as one more declared output, `cids: str`, a line per file, which the wrapper writes to `/var/outputs/cids` after the tool. Flyte returns it inline, so `run_tool` sets each `File`'s hash from it and the caller passes that `File` to `store()`. Measured on the tenant from a workflow, with `sha256sum` standing in for the CID program: two outputs came back with their hashes, both right
- [ ] The template's primary container sets `termination_message_policy="FallbackToLogsOnError"`. With a pod template and without that, a failed tool's stderr is lost (measured both ways). The template also needs the `kubernetes` package wherever a workflow builds it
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
4. A BAM of 50 GB or more through `main` and the branch. Record wall time, the hashing's share of it, and peak disk.
5. The same notebook cell **On this machine**, in a hosted pod whose header lists the tools.

**Decide:** go on if step 4's added time is small beside the tool's own.

## The CID program's prototype

Built with `CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -ldflags="-s -w"`, Go 1.25.

```go
// cid prints the CIDv1 of each file named: raw 256 KiB leaves, a balanced
// dag-pb tree of 174 links, sha2-256, as stargazer.utils.cid computes it.
package main

import (
	"crypto/sha256"
	"encoding/base32"
	"encoding/binary"
	"fmt"
	"io"
	"os"
	"runtime"
	"strings"
	"sync"
)

const chunk, maxLinks = 256 * 1024, 174

type node struct {
	cid         []byte
	tsize, size uint64
}

func cid(codec byte, block []byte) []byte {
	h := sha256.Sum256(block)
	return append([]byte{1, codec, 0x12, 0x20}, h[:]...)
}
func num(b []byte, field int, v uint64) []byte {
	return binary.AppendUvarint(binary.AppendUvarint(b, uint64(field<<3)), v)
}
func bytesField(b []byte, field int, p []byte) []byte {
	return append(binary.AppendUvarint(binary.AppendUvarint(b, uint64(field<<3|2)), uint64(len(p))), p...)
}
func parent(kids []node) node {
	var block, sizes []byte
	var n node
	for _, k := range kids {
		link := num(bytesField(bytesField(nil, 1, k.cid), 2, nil), 3, k.tsize)
		block = bytesField(block, 2, link)
		sizes = num(sizes, 4, k.size)
		n.size += k.size
		n.tsize += k.tsize
	}
	block = bytesField(block, 1, append(num(num(nil, 1, 2), 3, n.size), sizes...))
	n.tsize += uint64(len(block))
	n.cid = cid(0x70, block)
	return n
}
func sum(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil {
		return "", err
	}
	count := (st.Size() + chunk - 1) / chunk
	if count == 0 {
		count = 1
	}
	level := make([]node, count)
	const batch = 32
	var wg sync.WaitGroup
	var mu sync.Mutex
	var next int64
	var bad error
	for w := 0; w < runtime.GOMAXPROCS(0); w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			buf := make([]byte, batch*chunk)
			for {
				mu.Lock()
				i := next
				next += batch
				stop := bad != nil
				mu.Unlock()
				if stop || i >= count {
					return
				}
				want := min(int64(len(buf)), st.Size()-i*chunk)
				if _, err := io.ReadFull(io.NewSectionReader(f, i*chunk, want), buf[:want]); err != nil {
					mu.Lock()
					bad = err
					mu.Unlock()
					return
				}
				for j := int64(0); j == 0 || j*chunk < want; j++ {
					b := buf[j*chunk : min((j+1)*chunk, want)]
					level[i+j] = node{cid(0x55, b), uint64(len(b)), uint64(len(b))}
				}
			}
		}()
	}
	wg.Wait()
	if bad != nil {
		return "", bad
	}
	for len(level) > 1 {
		var up []node
		for i := 0; i < len(level); i += maxLinks {
			up = append(up, parent(level[i:min(i+maxLinks, len(level))]))
		}
		level = up
	}
	return "b" + strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(level[0].cid)), nil
}
func main() {
	for _, p := range os.Args[1:] {
		c, err := sum(p)
		if err != nil {
			fmt.Fprintln(os.Stderr, "cid:", err)
			os.Exit(1)
		}
		fmt.Println(c)
	}
}
```

Related: [[board]], [[container-tasks]], [[copilot-user-role]], [[incremental-cid]], [[run-modes]], [[flyte-io]], [[flyte-errors]]
