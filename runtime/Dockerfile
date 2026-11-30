# The Stargazer image: the SDK, marimo and the notebook runtime, one image
# wherever a notebook runs. A hosted pod (Union, the devbox) runs it under
# Flyte's `fserve`, which replaces the entrypoint with the pod's launch command
# (`launch-notebook.sh <mode> <path>`) and passes the pod contract in its env.
# `docker run` gets the entrypoint below, which opens the notebooks locally.
# Built from the repo root: `docker build -f runtime/Dockerfile .`

# The agents for marimo's agent panel, pinned: Claude Code's Agent Client
# Protocol adapter, with the Claude Code binary its agent SDK ships, and
# Pi with its ACP adapter. Node is copied
# into the image below.
FROM node:22.23.4-bookworm-slim AS agent
RUN npm install -g --omit=dev @agentclientprotocol/claude-agent-acp@0.99.1 \
        @earendil-works/pi-coding-agent@1.7.0 pi-acp@0.0.35 \
    && npm cache clean --force

FROM ghcr.io/prefix-dev/pixi:0.83.0 AS pixi

FROM python:3.14-slim-bookworm

RUN apt-get update \
    && apt-get install -y build-essential ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash flyte

# pixi, which `marimo --sandbox=pixi` builds each notebook's environment
# with, from its header: conda packages (bioconda's tools among them) and PyPI
# ones. It also installs the MCP server's environment below. Newer than the
# pixi Flyte's image builder uses, which wrote pixi.lock (cli/lock_envs.py):
# marimo needs its `install --script`, and this version installs that lock
# as it is.
COPY --from=pixi /usr/local/bin/pixi /usr/local/bin/

# uv, which builds the runtime's venv below.
RUN curl -LsSf https://astral.sh/uv/install.sh | sh \
    && install -m 755 /root/.local/bin/uv /root/.local/bin/uvx /usr/local/bin/

# `claude` on PATH, for `/login` in marimo's terminal, is the binary the agent
# runs, so the two are one version; the pin only holds with auto-update off.
COPY --from=agent /usr/local/bin/node /usr/local/bin/
COPY --from=agent /usr/local/lib/node_modules/@agentclientprotocol \
    /usr/local/lib/node_modules/@agentclientprotocol
COPY --from=agent /usr/local/lib/node_modules/@earendil-works \
    /usr/local/lib/node_modules/@earendil-works
COPY --from=agent /usr/local/lib/node_modules/pi-acp /usr/local/lib/node_modules/pi-acp
RUN ACP=/usr/local/lib/node_modules/@agentclientprotocol/claude-agent-acp \
    && ln -s "$ACP/dist/index.js" /usr/local/bin/claude-agent-acp \
    && ln -s "$(ls -d "$ACP"/node_modules/@anthropic-ai/claude-agent-sdk-linux-* \
        | grep -v musl)/claude" /usr/local/bin/claude \
    && claude --version && claude-agent-acp --help >/dev/null \
    && ln -s /usr/local/lib/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js /usr/local/bin/pi \
    && ln -s /usr/local/lib/node_modules/pi-acp/dist/index.js /usr/local/bin/pi-acp \
    && pi --version

# The runtime's venv: the proxy's packages from the project's `runtime` group,
# `flyte` among them (hosted pods start under it, and the proxy stores
# notebooks with it), and the launcher marimo, pinned: a notebook's header
# lists `marimo` unpinned, and `--sandbox` layers this version over every
# kernel's venv. pydantic-ai-slim is what marimo's AI chat and completions run
# on in the server, with the OpenAI and Anthropic providers; marimo only
# brings it in its `recommended` extra. The range is that extra's for this
# marimo (plus the Anthropic provider), so the two move together. The
# SDK isn't installed here: each notebook's environment installs it from
# /stargazer.
COPY pyproject.toml /tmp/runtime/
RUN python -m venv /opt/venv \
    && uv pip install --no-cache --python /opt/venv/bin/python \
        --group /tmp/runtime/pyproject.toml:runtime marimo==0.25.1 \
        "pydantic-ai-slim[openai,anthropic]>=1.107,<3" \
    && rm -rf /tmp/runtime

# The proxy is a top-level module, not under `app/`: a hosted pod's code bundle
# unpacks an `app/` package into the working directory, which would shadow it.
COPY runtime/proxy.py /usr/local/lib/sg_proxy.py
COPY runtime/sockets.html /usr/local/lib/
COPY runtime/launch-notebook.sh runtime/start-local.sh /usr/local/bin/
# Owned by the runtime user: each notebook's environment builds `stargazer-bio`
# from this tree, as a package, not editable, and the build writes its
# egg-info here. Installed, a kernel's SDK builds its task images from their
# domains' headers with this release on top, from PyPI (`task_image()` in
# images.py).
# pixi.lock is the MCP server's environment below, editable from this tree,
# so the runs it starts build their task images here: a domain's `env.py`
# header and the lock beside it in src/, or a notebook's own header.
# .dockerignore keeps the MCP server's environment, in .pixi/, out of the
# source layer of each.
COPY --chown=flyte:flyte pyproject.toml pixi.lock README.md .dockerignore /stargazer/
COPY --chown=flyte:flyte src/ /stargazer/src/

# The `stargazer` MCP server for the agent panel, which the launch script
# starts: pixi.lock's `mcp` environment, the SDK with the `mcp` extra, at the
# versions development runs, so it submits runs with the `flyte` the task
# images run. The runtime venv holds no SDK. Editable, so `init_flyte()`
# bundles a run from /stargazer, as a notebook's does; the chown hands the
# environment and the egg-info back to the runtime user.
RUN PIXI_CACHE_DIR=/tmp/pixi-cache pixi install --locked \
        --manifest-path /stargazer/pyproject.toml --environment mcp \
    && rm -rf /tmp/pixi-cache \
    && ln -s /stargazer/.pixi/envs/mcp /opt/mcp \
    && chown -R flyte:flyte /stargazer

# /workspace holds the agent's context, AGENTS.md, a parent of the folder a
# hosted notebook's volume is mounted at (/workspace/<slug>) and of the agents'
# working directory there. It's owned by the runtime user, so the volume
# client can make that mount's link.
# ~/.stargazer exists so a volume mounted there takes its ownership.
COPY --chown=flyte:flyte runtime/notebook_agent.md /workspace/AGENTS.md
COPY --chown=flyte:flyte runtime/marimo.toml /home/flyte/.config/marimo/marimo.toml
COPY --chown=flyte:flyte runtime/pi-mcp.json /home/flyte/.pi/agent/mcp.json
# Claude Code signs in from CLAUDE_CODE_OAUTH_TOKEN, but without this it still
# runs its first-time setup (theme picker) in every new pod's terminal.
COPY --chown=flyte:flyte runtime/claude.json /home/flyte/.claude.json
RUN mkdir -p /home/flyte/.stargazer \
    && chown -R flyte:flyte /workspace /home/flyte/.stargazer /home/flyte/.config

# What a local /workspace starts with: the SDK's whole notebooks folder
# (templates and tutorials), without the package files: the notebooks
# are in its section directories, and the modules beside them (`ui.py`) aren't.
RUN mkdir /opt/workspace \
    && cp -r /stargazer/src/stargazer/notebooks /opt/workspace/ \
    && find /opt/workspace/notebooks -maxdepth 1 -name '*.py' -delete \
    && find /opt/workspace \( -name __init__.py -o -name __pycache__ \) \
        -prune -exec rm -rf {} + \
    && cp /workspace/AGENTS.md /opt/workspace/

# A locale the slim image has: marimo's terminal sets en_US.UTF-8 unless one
# is set, and bash warns that it doesn't exist. An environment links its
# packages from the caches below, which are in an image layer, where a hardlink
# costs a copy of the file, synced to disk: 20 s for a notebook on the core
# SDK, against 3 s with symlinks. pixi copies the conda packages' files
# instead, and symlinks the PyPI ones, as uv does.
ENV PATH="/opt/venv/bin:${PATH}" \
    LANG="C.UTF-8" \
    LC_ALL="C.UTF-8" \
    PYTHONPATH="/usr/local/lib" \
    PIXI_CACHE_DIR="/opt/pixi-cache" \
    PIXI_NO_HARD_LINKS="true" \
    PIXI_NO_REF_LINKS="true" \
    UV_CACHE_DIR="/opt/uv-cache" \
    UV_LINK_MODE="symlink" \
    DISABLE_AUTOUPDATER="1"

# The warm step below writes its date to /opt/uv-exclude-newer, and the launch
# script resolves marimo's layers as of that date, so they match the warmed ones
# when a package in them has had a release since. The terminal drops the
# setting, so what a user installs with uv there isn't held back.
RUN install -d -o flyte -g flyte /opt/pixi-cache /opt/uv-cache \
    && install -o flyte -g flyte -m 644 /dev/null /opt/uv-exclude-newer \
    && echo 'unset UV_EXCLUDE_NEWER' >> /home/flyte/.bashrc
USER flyte

# A warm cache, so a notebook's environment starts from local disk and only
# what a header adds comes from the network. These are the calls marimo makes:
# the server starts under a `--with marimo[lsp]` layer over the runtime venv,
# and a notebook's sandbox installs its header's environment with pixi, then
# starts the kernel under a `--with marimo` layer over it, both layers by uv
# through `pixi exec`. pixi keys a notebook's environment on its path, so none
# is kept: every notebook builds its own from the cache where it's opened, and
# only the packages of each notebook's header stay. So are each domain's, from
# its `env.py` header: a notebook that runs a domain's tasks in its kernel lists
# those packages in its own header. The domains are locked for linux-64, the
# cluster's platform, so only that build of this image holds them. Within this
# layer hardlinks cost nothing. The marimo layers resolve as of this step's
# date, which the launch script reuses (above).
RUN export PIXI_NO_HARD_LINKS=false PIXI_NO_REF_LINKS=false \
        UV_LINK_MODE=hardlink UV_EXCLUDE_NEWER="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    && echo "$UV_EXCLUDE_NEWER" > /opt/uv-exclude-newer \
    && UV="pixi exec --spec uv>=0.12 uv" \
    && VIRTUAL_ENV=/opt/venv $UV run -q --active --no-project \
        --python /opt/venv/bin/python --with "marimo[lsp]==0.25.1" \
        -- python -c 'import marimo' \
    && DOMAINS="$([ "$(uname -m)" != x86_64 ] \
        || echo /stargazer/src/stargazer/tasks/*/env.py)" \
    && for nb in $(find /stargazer/src/stargazer/notebooks -mindepth 2 \
            -name '*.py' ! -name __init__.py) $DOMAINS; do \
        env="$(pixi install --script "$nb" 2>&1 \
            | sed -n "s/.*installed at '\(.*\)'\.$/\1/p")" \
        && [ -n "$env" ] \
        && rm -rf "${env%/envs/*}" \
        || exit 1; \
    done

USER root

# marimo 0.25.1 has a fixed agent registry. Register Pi in the panel and
# transport table, retaining the existing port. Patch the warmed copies too;
# fail the build if a marimo upgrade changes either registry.
RUN python - <<'PYCODE'
from pathlib import Path
panels = [p for root in ("/opt/venv", "/opt/uv-cache") for p in Path(root).rglob("agent-panel-*.js")]
assert panels, "marimo agent panel missing"
for panel in panels:
    source = panel.read_text()
    assert 'id:`opencode`,displayName:`OpenCode`' in source or 'id:`pi`,displayName:`Pi`' in source, panel
    panel.write_text(source.replace('id:`opencode`,displayName:`OpenCode`', 'id:`pi`,displayName:`Pi`').replace('iconId:`opencode`', 'iconId:`pi`'))
    registries = [p for p in panel.parent.glob("index-*.js") if 'command:`npx opencode-ai acp`' in p.read_text() or 'command:`pi-acp`' in p.read_text()]
    assert len(registries) == 1, "marimo agent transport registry changed"
    registry = registries[0]
    registry.write_text(registry.read_text().replace('`opencode`', '`pi`').replace('opencode:{port:3023,command:`npx opencode-ai acp`', 'pi:{port:3023,command:`pi-acp`'))
PYCODE
USER flyte

# Not /workspace: a hosted pod's `fserve` unpacks its code bundle and writes
# its parameters file into the working directory, and a notebook's volume is
# mounted under /workspace. The launch script moves into the notebook's folder.
WORKDIR /home/flyte

EXPOSE 8080
ENTRYPOINT ["start-local.sh"]
