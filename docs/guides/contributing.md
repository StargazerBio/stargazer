# Contributing

Working on Stargazer's own source: the SDK, the notebook runtime and the images. Moving a task from a notebook into the SDK starts in [Notebooks → Promotion](../architecture/notebook.md#promotion).

## Setup

```bash
git clone https://github.com/StargazerBio/stargazer.git
cd stargazer
pixi run pre-commit install
```

This needs [pixi](https://pixi.prefix.dev/latest/installation/) and Docker. You now have:

- A development environment in `.pixi/`, from `pixi.lock`: Python, the stargazer package installed in editable mode, the core dependencies, the MCP server's, and the `dev` group (pytest, ruff, pre-commit, marimo). `pixi run <command>` runs in it, and installs it again when `pyproject.toml` changes
- A pre-commit hook that lints, checks docstrings, builds the docs and runs the unit tests on every commit

What each kind of task runs with, the bioinformatics tools (gatk, bwa, bwa-mem2, samtools) and scanpy among them, isn't in it: those are in the task images, and their tests run there (see [Running Tests](#running-tests)).

Without pixi, a checkout installs with `uv pip install -e ".[mcp]"` on Python 3.14+, which puts the `stargazer` MCP server on your path ([Using the MCP Server](mcp-server.md#connecting-a-client)). A task run in your own process needs its domain's packages installed beside it; a run on a cluster gets them from the task's image.

## Running on the Devbox

Use `flyte start devbox` to run a local Flyte cluster, much closer to production than a local run. See the [official devbox docs](https://www.union.ai/docs/v2/flyte/user-guide/run-modes/running-devbox/). After every fresh devbox, run `devbox/setup.sh` from the repo root to apply the cluster-side fixes, which also starts the Postgres server that holds the devbox's asset index. Stargazer's pods are x86_64, so on Apple silicon they run emulated (keep Docker Desktop's Rosetta setting on). Then point image builds at the devbox's registry:

```bash
export FLYTE_IMAGE_REGISTRY=localhost:30000
export FLYTE_DOCKER_BUILD_EXTRA_ARGS=--provenance=false  # Apple silicon only
```

To have submitted runs store their assets on the devbox, also export `STARGAZER_STORE_ROOT`, `STARGAZER_INDEX_URL` and `STARGAZER_OWNER` (the values are in `setup.sh`'s output and `devbox/postgres.yaml`) and keep its storage port-forward open. The devbox tests (`pytest -m devbox`) check that whole path.

## Running Tests

Each top-level directory under `tests/` belongs to one tier, and each tier has a pytest marker. The unit tier runs on every commit through pre-commit; run the others when your change reaches them.

```bash
pixi run pytest                            # unit: the dev environment
pixi run python cli/docker_task_tests.py   # tasks: in each task's image
pixi run pytest -m devbox                  # devbox: the local devbox
pixi run pytest -m pinata                  # the real Pinata API
pixi run pytest -m postgres                # the index on Postgres, in Docker
pixi run pytest -m dsql                    # the index on the real DSQL cluster
```

- **Unit** (`tests/assets`, `notebooks`, `unit`, `utils`) is the cheap tests that need only Python. Each test gets its own empty store, index, download cache and Flyte local-mode cache, and no `PINATA_JWT`.
- **Tasks** (`tests/tasks`) runs each task's tests in the image the task runs in, so the GATK and alignment tools never need to be on your machine. Run it when you add or change a task. Pass paths or `-k` for a subset.
- **Devbox** (`tests/devbox`) is anything that needs a cluster. The devbox must be up with its setup applied and `FLYTE_IMAGE_REGISTRY` exported.
- **Pinata** (`tests/pinata`) calls the real Pinata API with the key in `tests/.secrets/pinata_jwt`.
- **Postgres** (`tests/postgres`) runs the index tests against a Postgres container it starts itself (needs Docker). Run it when you change the index.
- **DSQL** (`tests/dsql`) runs them against the hosted Aurora DSQL cluster, as its admin (needs `STARGAZER_DSQL_CLUSTER_ARN`).

Outside its tier a test is deselected, never skipped, and inside it a missing tool or service fails the run. A new directory under `tests/` needs a tier in `TIERS` in `tests/conftest.py`. The full testing conventions are in [the `write-tests` skill](https://github.com/StargazerBio/stargazer/blob/main/.claude/skills/write-tests/SKILL.md).

## Code Style

```bash
pixi run ruff check --fix . && pixi run ruff format .
```

Pre-commit runs these too, along with `docstr-coverage` (a docstring on every module, class and function in `src/`), a regeneration of the catalog and API reference, the docs build, a check that the image locks are current and the unit tests.

Ruff is pinned twice — `rev:` in `.pre-commit-config.yaml` and the `ruff` entry in `pyproject.toml`'s dev group. **Bump both together**, or the commit hook and `pixi run ruff` will enforce different rules. Deliberate rule exceptions live in `[tool.ruff.lint]` in `pyproject.toml`, each with the reason.

### Import Layers

Ruff also enforces the [architecture's layers](../architecture/overview.md): a module imports from its own layer or the ones below it, never above. The rules are in `src/stargazer/ruff.toml`. To draw the import graph into the gitignored `diagrams/`, run `cli/diagrams.sh` (see `cli/README.md`).

## Submitting Changes

Every change goes through a pull request — nothing is committed directly to `main`.

1. Make a worktree on a branch cut from an up-to-date `main`, named after the change in short kebab-case. Worktrees live under `.claude/worktrees/` (gitignored), and your main checkout stays on `main`:

    ```bash
    git fetch origin
    git worktree add --no-track .claude/worktrees/scrna-oom -b fix/scrna-oom origin/main
    ```

    The worktree starts without your test secrets; link `tests/.secrets` from the main checkout when the change needs them. Your Flyte configs live in `~/.flyte/`, so every worktree finds them.

2. Commit as you go, one change per worktree.
3. When tests pass and the change works on its real surface, push and open a PR with `gh pr create --base main`. Say what changed and why, how you verified it, and anything deferred.
4. A maintainer reviews and merges. Address feedback with further commits on the same branch, then remove the worktree (`git worktree remove`) and `git pull` in your main checkout.

A task's cached result is keyed on the task's own body, so bump `CACHE_VERSION` in `src/stargazer/caching.py` when a change to shared code it calls alters results.

## Previewing the Docs

```bash
pixi run python docs/gen_catalog.py
pixi run zensical serve
```

The first command regenerates the catalog and API reference pages, and the second serves the site at `http://localhost:8001`, rebuilding as you edit. Every page under `docs/` needs an entry in `nav` in `zensical.toml`.

## Building Images

See [Configuration → Container Images](../architecture/configuration.md#container-images) for what each image is.

**Flyte task images (`stargazer-scrna`, `stargazer-gatk`)** build themselves, tagged by a hash of their recipe and the project's source, the first time a run or the tasks test tier needs them. An installed package builds them the same way, with its own version from PyPI in place of the source. `image.builder` in the Flyte config picks `local` (needs Docker) or `remote` (Union only).

Each installs the environment the header of its domain's `env.py` declares (`src/stargazer/tasks/gatk/env.py`, `src/stargazer/tasks/scrna/env.py`), from the `env.py.pixi.lock` beside it, which a build refuses if it's out of date with the header. After changing a header, relock with the pixi version Flyte builds the images with (it fetches that pixi itself):

```bash
pixi run python cli/lock_envs.py            # pixi.lock and every header; --check only checks
```

The development environment is `pyproject.toml`'s `[tool.pixi]`, locked in `pixi.lock`. The notebook image installs `pixi.lock` too (its `mcp` environment), so after `pixi add --pypi <package>` adds a core dependency, or any edit to `[tool.pixi]`, run the same command: your own pixi writes a lock the image builder refuses. Pre-commit checks it.

**The notebook image (`stargazer`)** builds from `runtime/Dockerfile`, from the repository root, when you change it or want the current source in it:

```bash
docker build -f runtime/Dockerfile -t ghcr.io/stargazerbio/stargazer:latest .
```

Merges to `main` publish it; the tag above lets `docker run` resolve your local build by the published name.

## Publishing a task image

A published notebook can pin an SDK environment's image by digest ([Where Your Code Runs](where-your-code-runs.md#pinning-a-published-notebook)), which needs the image to be public. Build it from the released package, in an environment of its own, and push it to GHCR with a token that can write the org's packages (`docker login ghcr.io`):

```bash
uv venv --python 3.14 /tmp/task-image
uv pip install --python /tmp/task-image/bin/python "stargazer-bio==2026.12.10"
cd /tmp && FLYTE_IMAGE_REGISTRY=ghcr.io/stargazerbio /tmp/task-image/bin/python -c "
import flyte
flyte.init(image_builder='local')
from stargazer.tasks.scrna.env import scrna_env
print(flyte.build(scrna_env.image).uri)"
```

Then tag what it printed with the release. Never move a release's tag to another build:

```bash
docker buildx imagetools create -t ghcr.io/stargazerbio/stargazer-scrna:2026.12.10 <printed image>
```

Build it with Docker as above rather than copying one from the hosted registry: Union builds its images in a format Docker can't unpack.

## Releasing

Every merge to `main` that changes `runtime/`, `src/`, `pyproject.toml`, `pixi.lock` or the **Release** workflow itself (`.github/workflows/release.yml`) makes it publish the notebook image to `ghcr.io/stargazerbio/stargazer` under the commit's full SHA, then commit to `StargazerBio/infra`'s `main` a pin of the package and the pods' image on that commit. It needs the repository secret `INFRA_PR_TOKEN`, a token that can push to that repository. The hosted dashboard picks the commit up at its next deploy from infra.

A release is named by its date. Set `version` in `pyproject.toml` to today's date (`2026.11.27`, or `2026.11.27.1` for a second release that day) in a PR. Merging it also releases: the workflow sees a version with no tag yet, tags the merge commit `v<version>`, publishes the package to PyPI as `stargazer-bio`, and tags the image `v<version>` and `latest`. If a publish fails, re-run the failed jobs from the run's page.
