# Configuration

Asset storage has three parts: an **object store** for the bytes, an **index** for the metadata, and a **local cache** in front of both. A fourth, the **public tier**, holds shared data on Pinata's public network. The same code runs locally and on a hosted deploy; only the locations differ.

| Part | Locally | On Union | Set by |
|------|---------|----------|--------|
| Object store | `~/.stargazer/store` | The user's own prefix in the user bucket | `STARGAZER_STORE_ROOT` |
| Index | `~/.stargazer/index.db` (SQLite) | The user's own table on Aurora DSQL | `STARGAZER_INDEX_URL` |
| Local cache | `~/.stargazer/local` | The pod's disk | `STARGAZER_LOCAL` |
| Public tier | Off without a key | Pinata's public network | `PINATA_JWT` |

**On Union every pod in the user's project runs as the user's own cloud role**: the dashboard, their notebook pods and the task pods their runs start. That role reaches their prefix of the store, their index table and nothing of anyone else's, and the pods reach both directly, with no service in between. On the devbox, the local development cluster, the index is a Postgres server that every pod reaches the same way ([Contributing → Running on the Devbox](../guides/contributing.md#running-on-the-devbox)).

## Identity and layout

An asset's identity is its **IPFS CID**, computed locally from the bytes with the same parameters Pinata uses, so a file's working CID is the CID it keeps if it's ever published. Each user's files are stored once, at `<store root>/users/<owner>/assets/<cid>/<name>`, where the owner is `STARGAZER_OWNER` (the Union subject) or `local`. An asset's `path` is a `flyte.io.File` naming that stored location, so an asset passed between tasks points somewhere every pod can read.

The index holds one row per CID: where the bytes live, and the file name and keyvalues they were last stored with. Rows are written after the bytes, so a row never points at a missing file. The cache keeps each downloaded file at `<STARGAZER_LOCAL>/<cid>/<name>`; uploads seed it with an independent copy, so editing the original file leaves the cached bytes intact. Record names and CIDs must each be a single path component, and concurrent downloads install completed files atomically.

## Environment Variables

All defaults are set in `config.py`. Importing the SDK preserves the host application’s logging handlers; the MCP entrypoint explicitly configures its file and stderr logging with `configure_logging()`. If a variable is set (even to an empty string), the value is used exactly; if unset, the default applies.

| Variable | Purpose | Default |
|----------|---------|---------|
| `STARGAZER_STORE_ROOT` | Object-store root: a directory or a bucket URI | `~/.stargazer/store` |
| `STARGAZER_INDEX_URL` | Index: a SQLite file path, a `postgresql://` URL, or a `dsql://` URL | `~/.stargazer/index.db` |
| `STARGAZER_LOCAL` | Temp space for task outputs, and the download cache | `~/.stargazer/local` |
| `STARGAZER_OWNER` | Owner of new assets: their folder in the store, and `_owner` | unset → `local` |
| `PINATA_JWT` | Turns on the public tier. On a hosted tenant it's a read key | unset |
| `STARGAZER_PUBLISHER_URL` | The service that signs public uploads; without it, publishing uploads with `PINATA_JWT` | unset |
| `PINATA_GATEWAY` | IPFS gateway for public downloads | The project's dedicated gateway |
| `STARGAZER_API_KEY_SECRET` | The Flyte secret holding the project's API key (needed on a cluster with a login, such as Union) | unset |
| `AWS_CONFIG_FILE` | The AWS config a bucket store reads a named `AWS_PROFILE` from (Flyte's storage ignores the profile without it) | `~/.aws/config` when `AWS_PROFILE` is set and that file exists |

A hosted project's settings carry the store, index, owner, publisher and key secret's name to every task pod, so an environment passes no variables. `STARGAZER_ENV_VARS` forwards the submitter's explicitly-set ones for a cluster whose projects don't (the devbox), and the domain environments pass it for that reason. A cluster task whose store or index is still the local default raises on first use of the storage client instead of storing on the pod's disk.

Where images are pushed is Flyte's own setting, `FLYTE_IMAGE_REGISTRY`; Stargazer sets none. Set it in the environment of whatever targets a cluster that needs one (the devbox's is `localhost:30000`), never in a config file a Union run might also find.

## Connecting to Flyte

Notebooks, the MCP server and the tests connect with `init_flyte()` from `config.py`, exported at the package root; a notebook's first `dispatch()` calls it when nothing has. Locally it reads the Flyte config it finds (`~/.flyte/config.yaml` when the checkout has none of its own), and with no config file runs stay in the caller's own process. A hosted notebook pod has no config file, so it connects to the owner's project on its own cluster, with the project's API key. Every task environment declares that key's secret, so the tasks a pod starts can start their own children. A cluster without a login, such as the devbox, has no key and declares none.

## Writing and reading

```mermaid
flowchart TD
    U([Asset.store path]) --> C("Compute the CID")
    C --> S{Already in the store?}
    S -->|No| P("Put the bytes at users/owner/assets/cid/name") --> R
    S -->|Yes| R("Upsert the index row, stamping _owner")
    R --> F("asset.path = the stored File; seed the cache")

    G([Asset.fetch]) --> H{In the cache?}
    H -->|Yes| L([Return the local path])
    H -->|No| E{File where the path says?}
    E -->|Yes| D("Download it") --> L
    E -->|"No, or no path"| F2("Locate it: the index row's file, else the public gateway") --> D
    L --> M("Link companions into the same directory")
```

`fetch()` returns the local path. Companions — assets whose `companion_of` is this asset's CID, such as an index or dictionary — land in the same directory, where tools like GATK look for them. They come from the user's own files first, then from public ones the user or the asset's original publisher uploaded; nobody else's are taken, so a popular reference never collects builds from several publishers. An asset known only by its CID is located through the index, then the public gateway. So is one whose path has nothing at it any more, keeping its file name: a deleted file that was published comes from the public copy, and one that wasn't raises a `FileNotFoundError` naming it.

`assemble(**filters)` asks the storage client for every record matching all the filters. Every key must match exactly; a list value matches any of its entries. With a Pinata key, public records join the user's rows, deduplicated by CID, with the user's own winning.

## The public tier

Shared data — bundles, reference genomes — lives on Pinata's public network, the part of the asset graph every user can read: anyone can read it, and `_owner` records who uploaded it. Every public record needs an `_owner`, so publishing needs `STARGAZER_OWNER`. The SDK reads Pinata's public index (which needs `PINATA_JWT` even for public files) and downloads public bytes from `PINATA_GATEWAY`. On Union the key is a Flyte secret every task environment, dashboard and notebook pod declares, so its value never appears in a task's or app's spec. On a hosted tenant, where a publisher signs uploads, that key only reads. The devbox drops app secrets, so devbox dashboards and notebook pods have no public tier.

**On a hosted tenant, writing to the public tier goes through the publisher** (`STARGAZER_PUBLISHER_URL`). The one key that can write lives only there, outside any project a user runs code in. A pod asks it for a signed upload URL per file, signing the request with its own AWS role, which is the user's, and uploads the bytes to that URL itself; the publisher never sees them. A signed URL takes one upload, expires within minutes, and binds the file's name and keyvalues, with `_owner` stamped by the publisher as the calling user, whatever the upload sends. So a user's code can publish only as its own owner, and can't edit or delete anyone's public files. Locally and on the devbox, with no `STARGAZER_PUBLISHER_URL`, a full key in `PINATA_JWT` uploads directly.

**The SDK supports direct Pinata CRUD with your own credentials.** `PinataClient` accepts a JWT explicitly or through `PINATA_JWT` and provides uploads, queries, record lookup, metadata updates and deletion on the public network. It also supports signing upload URLs and sending uploads in chunks. Direct operations use the supplied key’s permissions; new files and metadata patches carry `_owner`. Hosted applications use `PublisherClient` for writes so the service can enforce ownership while keeping its write key outside user pods.

```mermaid
flowchart LR
    pod[Task or notebook pod] -- "query, with the read key" --> P[(Pinata public network)]
    pod -- "sign: SigV4, the user's role" --> S[Publisher]
    S -- "signed URL" --> pod
    pod -- "the bytes, to the signed URL" --> P
    S -. "full key" .- P
```

**Publishing moves a stored asset into the public tier, with its companions.** `StorageClient.publish(cid)` uploads one of the user's stored files to Pinata with its keyvalues, `_owner` restamped, then the user's own companions of it (the newest per name, the same ones `fetch()` takes first), each with its own keyvalues. A reference goes public as the set of files tools need, and since the same owner published the parent and its companions, every later `fetch()` of it takes them. Every file in the set is checked against Pinata's metadata limits before anything is sent, so a set never goes half public over a limit. A companion already public beside the parent under the same owner isn't sent again. Each CID must come back the same, or it raises. The user's own rows stay, so the assets are in both tiers. The MCP server exposes it as `publish_file`, which returns a record for each file that went public.

A new public file holds at most 9 keyvalues (`_owner` included), each at most 250 characters. The user's own index has no such limits.

## Container Images

| Image | Source | Where it runs |
|-------|--------|---------------|
| `stargazer-scrna` | `tasks/scrna/env.py` (`scrna_env`) | scRNA-seq tasks (`tasks/scrna/`) |
| `stargazer-gatk` | `tasks/gatk/env.py` (`gatk_env`) | GATK + alignment tasks (`tasks/gatk/`, `tasks/general/`) |
| `stargazer` | `runtime/Dockerfile` | Every notebook: `docker run` locally, and hosted notebook pods ([Notebook Runtime](runtime.md)) |

**A domain's dependencies belong to the environment that runs its tasks, not to the package.** The PEP 723 header at the top of its `env.py` lists them, locked on their own in the `env.py.pixi.lock` beside it, so one domain's pins never constrain another's. Each task image installs that environment as a layer of its own (rebuilt only when the header or lock changes), then the stargazer package on top, so a workflow's child tasks load by their installed module names wherever the run was submitted from. The package's own dependencies are only what defining and submitting a task needs: a domain's packages import inside the task bodies.

**Flyte builds the task images** the first time a run needs them, tagged by content hash, with the builder the Flyte config picks: Union's on a hosted project, Docker locally. From a checkout the stargazer package on top is the checkout's source; an installed `stargazer-bio`, a notebook's kernel among them, puts its own version on top from PyPI, from the header and lock it ships with. Releases publish no task images; one that a published notebook pins is pushed to GHCR by hand ([Contributing](../guides/contributing.md#publishing-a-task-image)). Task images are `linux/amd64` only, the architecture Union runs. A run on the notebook's own machine uses none of them ([Notebooks → Execution Context](notebook.md#execution-context)). The `stargazer` image is published for `amd64` and `arm64`; joint calling works only in the `amd64` variant. Build commands are in [Contributing → Building Images](../guides/contributing.md#building-images).

**One rule covers every task's image: an SDK task's builds from its domain's `env.py` header, and a notebook's own task's from the notebook's header** (`notebook_image()` in `images.py`), the template's and the tutorials' included. A finished notebook can [pin both by digest](../guides/where-your-code-runs.md#pinning-a-published-notebook) instead, and Flyte then builds nothing for it. How a notebook's image is built from its header is in [Where Your Code Runs](../guides/where-your-code-runs.md#on-the-cluster). Every lock an image installs, `pixi.lock` included, is written by the pixi version Flyte's image builder runs, since that pixi refuses a newer one's lock.

To add a tool a task wraps, or a package its body imports, add it to the header of its environment's `env.py`, then relock. A tool notebooks should reach directly goes in the bioconda line of `runtime/Dockerfile`. See [Writing a Task](../guides/writing-a-task.md).

## Resource Bundles

Bundles are curated sets of public files (reference genomes, demo datasets) defined as YAML manifests in `src/stargazer/bundles/`. A manifest carries a `name`, a `description`, and a `files` list of each file's `cid`, `name` and `keyvalues`. `fetch_resource_bundle(bundle_name)` downloads each file by CID from the IPFS gateway and registers it in the user's index after the download succeeds, so it is findable with `assemble()` whether or not a Pinata key is set. Existing registrations keep their location and metadata.

The mechanics behind all of this are in the module docstrings of `utils/storage.py`, `utils/pinata.py` and `assets/asset.py`, and the docstrings of `images.py` and of each `env.py`.
