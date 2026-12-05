#!/usr/bin/env bash
# Build an offline SDK expedition beside the import diagrams.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH=src

# Resolve from the main checkout so this also works inside nested worktrees.
main="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
vendor="${STARGAZER_FORCE_GRAPH:-$(dirname "$main")/infra/app/static/force-graph.min.js}"
if [ ! -f "$vendor" ]; then
    echo "Missing force-graph: $vendor (set STARGAZER_FORCE_GRAPH to its local path)" >&2
    exit 1
fi
mkdir -p diagrams
deps="$(mktemp "$PWD/diagrams/explore-deps.XXXXXX")"
trap 'rm -f "$deps"' EXIT
# pydeps 3 only writes --deps-output when --show-deps is enabled.
pixi run -e diagrams pydeps src/stargazer --no-output --show-deps --deps-output "$deps"
pixi run -e diagrams python cli/explorer/explore.py "$deps" "$vendor"
echo "diagrams/explore.html"
