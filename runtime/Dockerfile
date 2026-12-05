# The Stargazer image: the SDK, marimo and the notebook runtime, one image
# wherever a notebook runs. A hosted pod (Union, the devbox) runs it under
# Flyte's `fserve`, which replaces the entrypoint with the pod's launch command
# (`launch-notebook.sh <mode> <path>`) and passes the pod contract in its env.
# `docker run` gets the entrypoint below, which opens the notebooks locally.
# Built from the repo root: `docker build -f runtime/Dockerfile .`

# The agents for marimo's agent panel, pinned: Claude Code's Agent Client
# Protocol adapter, with the Claude Code binary its agent SDK ships, and
# OpenCode, a native binary that speaks the protocol itself. Node is copied
# into the image below. Pi is installed for the notebook terminal.
FROM node:22.23.4-bookworm-slim AS agent
RUN npm install -g --omit=dev @agentclientprotocol/claude-agent-acp@0.99.1 \
        opencode-ai@1.19.5 @earendil-works/pi-coding-agent@1.7.0 \
    && npm cache clean --force

FROM ghcr.io/prefix-dev/pixi:0.83.0 AS pixi

FROM python:3.14-slim-bookworm AS base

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

# Install the server environment independently of SDK source and agent tools.
# The real manifest is the only dependency input; uv reads its runtime group.
FROM base AS runtime-env
COPY pyproject.toml /tmp/runtime/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    python -m venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python \
        --group /tmp/runtime/pyproject.toml:runtime marimo==0.26.1 \
        "pydantic-ai-slim[openai,anthropic]>=1.107,<3"

# Install locked third-party MCP dependencies before copying SDK source.
# Both installs use the release's unchanged manifest and lockfile.
FROM base AS sdk
COPY --chown=flyte:flyte pyproject.toml pixi.lock README.md .dockerignore /stargazer/
RUN --mount=type=cache,target=/tmp/pixi-cache \
    PIXI_CACHE_DIR=/tmp/pixi-cache pixi install --locked --skip stargazer-bio \
        --manifest-path /stargazer/pyproject.toml --environment mcp
COPY --chown=flyte:flyte src/ /stargazer/src/
RUN --mount=type=cache,target=/tmp/pixi-cache \
    PIXI_CACHE_DIR=/tmp/pixi-cache pixi install --locked \
        --manifest-path /stargazer/pyproject.toml --environment mcp \
    && ln -s /stargazer/.pixi/envs/mcp /opt/mcp \
    && rm -rf /stargazer/build \
    && chown -R flyte:flyte /stargazer

FROM sdk AS final
COPY --from=runtime-env /opt/venv/ /opt/venv/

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
# setting, so what a user installs with uv there isn't held back. It activates
# the notebook's environment, which the launch script installs, as marimo does
# for the kernel: the prefix's bin first on PATH, no activation scripts.
RUN install -d -o flyte -g flyte /opt/pixi-cache /opt/uv-cache \
    && install -o flyte -g flyte -m 644 /dev/null /opt/uv-exclude-newer \
    && printf '%s\n' 'unset UV_EXCLUDE_NEWER' \
        'if [ -n "${SG_NOTEBOOK_ENV:-}" ]; then' \
        '  export CONDA_PREFIX="$SG_NOTEBOOK_ENV" CONDA_DEFAULT_ENV="${SG_NOTEBOOK_ENV##*/}"' \
        '  export PATH="$SG_NOTEBOOK_ENV/bin:$PATH"' \
        'fi' >> /home/flyte/.bashrc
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
        --python /opt/venv/bin/python --with "marimo[lsp]==0.26.1" \
        -- python -c 'import marimo' \
    && DOMAINS="$([ "$(uname -m)" != x86_64 ] \
        || echo /stargazer/src/stargazer/tasks/*/env.py)" \
    && for nb in $(find /stargazer/src/stargazer/notebooks -mindepth 2 \
            -name '*.py' ! -name __init__.py) $DOMAINS; do \
        env="$(pixi install --script "$nb" 2>&1 \
            | tee /dev/stderr \
            | sed -n "s/.*installed at '\(.*\)'\.$/\1/p")" \
        && [ -n "$env" ] \
        && rm -rf "${env%/envs/*}" \
        || exit 1; \
    done

# Exercise a fresh non-editable install from the tree notebooks install. Check
# every Python file, then import tasks without the editable MCP SDK on sys.path.
COPY --chown=flyte:flyte runtime/check_package.py /tmp/check_package.py
RUN env="$(pixi install --script /stargazer/src/stargazer/notebooks/templates/basic.py 2>&1 \
        | tee /dev/stderr | sed -n "s/.*installed at '\(.*\)'\.$/\1/p")" \
    && [ -n "$env" ] \
    && "$env/bin/python" /tmp/check_package.py /stargazer \
    && rm -rf "${env%/envs/*}" /tmp/check_package.py /stargazer/build

USER root

# `claude` on PATH, for `/login` in marimo's terminal, is the binary the agent
# runs, so the two are one version; the pin only holds with auto-update off.
COPY --from=agent /usr/local/bin/node /usr/local/bin/
COPY --from=agent /usr/local/lib/node_modules/@agentclientprotocol \
    /usr/local/lib/node_modules/@agentclientprotocol
COPY --from=agent /usr/local/lib/node_modules/@earendil-works \
    /usr/local/lib/node_modules/@earendil-works
COPY --from=agent /usr/local/lib/node_modules/opencode-ai/bin/opencode.exe \
    /usr/local/bin/opencode
RUN ACP=/usr/local/lib/node_modules/@agentclientprotocol/claude-agent-acp \
    && ln -s "$ACP/dist/index.js" /usr/local/bin/claude-agent-acp \
    && ln -s "$(ls -d "$ACP"/node_modules/@anthropic-ai/claude-agent-sdk-linux-* \
        | grep -v musl)/claude" /usr/local/bin/claude \
    && claude --version && claude-agent-acp --help >/dev/null \
    && opencode --version \
    && ln -s /usr/local/lib/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js /usr/local/bin/pi \
    && pi --version

# The proxy is a top-level module: a hosted pod's code bundle unpacks an
# app/ package into the working directory, which would shadow it.
COPY runtime/proxy.py /usr/local/lib/sg_proxy.py
COPY runtime/sockets.html runtime/session.html /usr/local/lib/
COPY runtime/launch-notebook.sh runtime/start-local.sh /usr/local/bin/

# Each notebook's environment builds the SDK from /stargazer. Its source and
# build metadata must remain writable by the runtime user.
# /workspace holds the default AGENTS.md. After a notebook volume mounts,
# the launcher seeds instructions inside it: the broker's mount symlink
# resolves outside /workspace, so agents cannot discover this parent file.
# The runtime user owns /workspace so the volume client can make that link.
# ~/.stargazer exists so a volume mounted there takes its ownership.
COPY --chown=flyte:flyte runtime/notebook_agent.md /workspace/AGENTS.md
COPY --chown=flyte:flyte runtime/marimo.toml /home/flyte/.config/marimo/marimo.toml
COPY --chown=flyte:flyte runtime/marimo.css /home/flyte/.config/marimo/stargazer.css
COPY --chown=flyte:flyte runtime/opencode.jsonc /home/flyte/.config/opencode/opencode.jsonc
# Claude Code signs in from CLAUDE_CODE_OAUTH_TOKEN. Its user config skips
# first-time setup and connects terminal sessions to the local MCP server.
COPY --chown=flyte:flyte runtime/claude.json /home/flyte/.claude.json
COPY --chown=flyte:flyte runtime/pi-mcp.json /home/flyte/.pi/agent/mcp.json
RUN mkdir -p /home/flyte/.stargazer /opt/workspace \
    && chown -R flyte:flyte /workspace /home/flyte/.stargazer /home/flyte/.config \
    && cp -r /stargazer/src/stargazer/notebooks /opt/workspace/ \
    && find /opt/workspace/notebooks -maxdepth 1 -name '*.py' -delete \
    && find /opt/workspace \( -name __init__.py -o -name __pycache__ \) \
        -prune -exec rm -rf {} + \
    && cp /workspace/AGENTS.md /opt/workspace/
USER flyte

# Not /workspace: a hosted pod's `fserve` unpacks its code bundle and writes
# its parameters file into the working directory, and a notebook's volume is
# mounted under /workspace. The launch script moves into the notebook's folder.
WORKDIR /home/flyte

EXPOSE 8080
ENTRYPOINT ["start-local.sh"]
