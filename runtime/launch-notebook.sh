#!/usr/bin/env bash
# Launch script for notebook pods: baked at /usr/local/bin/launch-notebook.sh
# in the Stargazer image (runtime/Dockerfile).
# Invoked as the per-notebook AppEnvironment's args:
#
#     /usr/local/bin/launch-notebook.sh <mode> <notebook_path>
#
# Run locally, the image's entrypoint (start-local.sh) passes the Assets
# tutorial, with the rest of its notebooks beside it in /workspace.
#
# With `SG_NOTEBOOK_MANIFEST` set (a hosted workspace notebook), the notebook is
# its own volume, mounted by the proxy at the notebook's folder, so the
# notebook's path is /workspace/<slug>/<file>. With none (a built-in notebook,
# locally) nothing is mounted and the notebook is a plain file.
#
# On startup, in code order:
#
#   1. In the background, wait for the notebook's file to exist (for a volume,
#      the proxy mounting it), then seed the agents' AGENTS.md/CLAUDE.md,
#      link their sessions into a volume notebook's folder, fix up the
#      notebook's header (sg_notebook_header.py), install its environment for
#      marimo's terminal, and start marimo on 127.0.0.1:8081 in pixi's sandbox
#      mode, in the notebook's folder.
#   2. In edit mode, start the `stargazer` MCP server on 127.0.0.1:8000, which
#      the agents in marimo's terminal connect to through their user configs.
#   3. `exec` the reverse proxy on 0.0.0.0:8080 (the public port). Its startup
#      mounts the notebook's volume, and in edit mode it commits changes to it
#      on an interval.
#
# The final commit on SIGTERM: see the `exec uvicorn` line.
set -euo pipefail

MODE="$1"
NOTEBOOK_PATH="$2"

WORKSPACE_DIR="/workspace"

# The proxy reads these to find, mount and name the notebook's volume.
export SG_NOTEBOOK_MODE="${MODE}" SG_NOTEBOOK_PATH="${NOTEBOOK_PATH}"

# The proxy's `[sg]` lines reach the pod log as they're printed, not when
# Python's buffer for a piped stdout fills.
export PYTHONUNBUFFERED=1

# marimo (backgrounded) and the proxy (exec'd) inherit this cwd, which the
# proxy moves into the notebook's folder once it has mounted it.
cd "${WORKSPACE_DIR}"

# marimo's cwd, where its terminal and the agents it starts open: a volume
# notebook's folder, else /workspace, the root of a local notebook's file
# explorer.
WORKDIR="${WORKSPACE_DIR}"
[[ -n "${SG_NOTEBOOK_MANIFEST:-}" ]] && WORKDIR="$(dirname "${NOTEBOOK_PATH}")"

# `--watch` brings the agent's edits to the open notebook into the editor,
# which otherwise keeps its own copy and saves it back over them.
WATCH=()
[[ "${MODE}" == "edit" ]] && WATCH=(--watch)

start_marimo() {
  # A volume notebook's file isn't there until the proxy has mounted the
  # volume, which it does in its startup, after this script has exec'd it, and
  # which can take minutes when the previous pod died holding the notebook. So
  # wait as long as the proxy is alive. A mount that fails stops the proxy, so
  # marimo is never started without one. This subshell's `$$` is the script's
  # PID, which the `exec` below keeps for the proxy, so `kill -0` holds before
  # and after the `exec`.
  until [[ -z "${SG_NOTEBOOK_MANIFEST:-}" || -e "${NOTEBOOK_PATH}" ]]; do
    if ! kill -0 "$$" 2>/dev/null; then
      echo "error: the proxy exited before ${NOTEBOOK_PATH} appeared; the notebook's volume is not mounted, so marimo is not started" >&2
      return 1
    fi
    sleep 0.5
  done

  # The broker mount resolves outside /workspace, hiding its parent AGENTS.md,
  # so the agents' instructions are seeded in the notebook's own folder.
  python /usr/local/lib/sg_notebook_header.py "${WORKDIR}" "${NOTEBOOK_PATH}"

  # Keep the image's default configuration before linking the agent homes.
  if [[ -n "${SG_NOTEBOOK_MANIFEST:-}" ]]; then
    mkdir -p "${HOME}/.claude"
    cp -an "${HOME}/.claude" "${HOME}/.pi" "${HOME}/.claude.json" "${WORKDIR}/"
    rm -rf "${HOME}/.claude" "${HOME}/.pi" "${HOME}/.claude.json"
    ln -sfn "${WORKDIR}/.claude" "${HOME}/.claude"
    ln -sfn "${WORKDIR}/.pi" "${HOME}/.pi"
    ln -sfn "${WORKDIR}/.claude.json" "${HOME}/.claude.json"
  fi

  # The terminal, and every agent run from it, works in the notebook's own
  # environment, the kernel's: ~/.bashrc activates SG_NOTEBOOK_ENV as marimo
  # activates it for the kernel. pixi keeps a script's environment at one path
  # per notebook, so marimo's own install of this header finds it done, and a
  # later install from the terminal updates it in place. marimo itself stays in
  # the runtime venv. A header that doesn't install leaves the terminal in the
  # image's environment, and marimo shows the error.
  local env
  if env="$(pixi-env.sh "${NOTEBOOK_PATH}")"; then
    export SG_NOTEBOOK_ENV="${env}"
  else
    echo "warning: the notebook's environment did not install; the terminal runs in the image's" >&2
  fi

  cd "${WORKDIR}"
  # `-q`: marimo's banner advertises its own port, 8081, which only the proxy
  # can reach.
  # marimo layers the launcher's version over the server and each kernel with
  # `uv run --with`, whose dependencies are unpinned. Resolved as of the image's
  # warm step (runtime/Dockerfile), they match the warmed layers, which uv would
  # otherwise download and install again at every start once any of them has a
  # newer release. pixi ignores the setting, so the notebook's own environment
  # resolves as it always does.
  UV_EXCLUDE_NEWER="$(cat /opt/uv-exclude-newer)" \
  exec marimo -q "${MODE}" --sandbox=pixi "${WATCH[@]}" "${NOTEBOOK_PATH}" \
    --port 8081 --host 127.0.0.1 --headless --no-token
}
# A subshell, so its `cd` and `exec` leave this script's alone.
( start_marimo ) &

# The server runs here, with the pod's whole env, so it can start runs in the
# owner's project. It is edit mode's only.
if [[ "${MODE}" == "edit" ]]; then
  /opt/mcp/bin/stargazer --http &
fi

# Pending edits are committed one last time by the proxy's FastAPI shutdown hook
# (`lifespan`) before Knative idles the pod, which fires on SIGTERM. For that to
# work the proxy (uvicorn) must be the process Flyte's `fserve` wrapper signals.
# `fserve` is PID 1; it runs this script via `Popen(cmd, shell=True)` and on
# SIGTERM forwards the signal to that ONE direct child only (it does not signal
# the whole tree). So uvicorn must end up as `fserve`'s direct child:
#   - The AppEnvironment args prepend `exec` (the dashboard's launch), so the
#     `sh -c` wrapper `fserve` spawns replaces itself with this script instead
#     of lingering as an intermediate shell. (Debian's /bin/sh does not always
#     exec-collapse a bare `sh -c "script"`; the explicit `exec` guarantees it.)
#   - This script then `exec`s uvicorn below, so uvicorn inherits that same
#     direct-child slot and receives the forwarded SIGTERM, running the flush.
# An intermediate shell anywhere in this chain swallows SIGTERM and the flush is
# silently skipped, losing unsaved edits at scale-to-zero.
#
# `--timeout-graceful-shutdown` is required for the shutdown flush to run, not
# just a tuning knob. On SIGTERM uvicorn drains open connections and in-flight
# background tasks BEFORE firing the FastAPI `lifespan` shutdown (the final commit
# of the notebook's edits). The proxy holds a long-lived task to the local marimo
# backend that does not drain on its own, so with the uvicorn default
# (`timeout_graceful_shutdown=None`) the drain waits forever and the flush never
# runs — verified empirically: the pod sat at "Waiting for background tasks to
# complete" indefinitely, even after the browser tab closed. A bounded timeout
# makes uvicorn cancel the lingering task and then still run `lifespan.shutdown`
# (it only skips the flush on a *second* SIGTERM / force-quit). 15s leaves ample
# room for the upload under the pod's 300s termination grace period.
exec uvicorn sg_proxy:asgi_app --host 0.0.0.0 --port 8080 \
  --timeout-graceful-shutdown 15
