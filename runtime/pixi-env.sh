#!/usr/bin/env bash
# Installs a notebook's (or a domain's env.py) pixi environment from its PEP 723
# header and prints the environment's prefix on stdout. pixi's log goes to
# stderr. Exits non-zero when pixi fails or its "installed at '<prefix>'."
# message, the only place it names the prefix, is not there.
#
#     pixi-env.sh <script>
set -uo pipefail

log="$(mktemp)"
trap 'rm -f "${log}"' EXIT
if ! pixi install --script "$1" >"${log}" 2>&1; then
  cat "${log}" >&2
  exit 1
fi
cat "${log}" >&2
prefix="$(sed -n "s/.*installed at '\(.*\)'\.$/\1/p" "${log}")"
if [[ -z "${prefix}" ]]; then
  echo "pixi-env.sh: no environment prefix in pixi's output for $1" >&2
  exit 1
fi
echo "${prefix}"
