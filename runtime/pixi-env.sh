#!/usr/bin/env bash
# Installs a notebook's (or a domain's env.py) pixi environment from its PEP 723
# header and prints the environment's prefix on stdout. pixi's log streams to
# stderr as it installs. Exits non-zero when pixi fails or its
# "installed at '<prefix>'." message, the only place it names the prefix, is
# not there.
#
#     pixi-env.sh <script>
set -uo pipefail

log="$(mktemp)"
trap 'rm -f "${log}"' EXIT
pixi install --script "$1" 2>&1 | tee "${log}" >&2
if [[ "${PIPESTATUS[0]}" -ne 0 ]]; then
  exit 1
fi
prefix="$(sed -n "s/.*installed at '\(.*\)'\.$/\1/p" "${log}")"
if [[ -z "${prefix}" ]]; then
  echo "pixi-env.sh: no environment prefix in pixi's output for $1" >&2
  exit 1
fi
echo "${prefix}"
