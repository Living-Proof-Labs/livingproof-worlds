#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# The shared development image marks its prepared toolchain explicitly; do not infer
# it from Docker availability.
set -euo pipefail
if [[ ${LIVINGPROOF_TOOLING:-} == 1 ]]; then
  exec task -t Taskfile.runtime.yml "$@"
fi
if ! command -v docker >/dev/null; then
  echo 'Host tasks require Docker. Inside an already prepared environment use: task -t Taskfile.runtime.yml setup (then verify).' >&2
  exit 1
fi
export LOCAL_UID="${LOCAL_UID:-$(id -u)}"
export LOCAL_GID="${LOCAL_GID:-$(id -g)}"
args=(compose run --rm)
if [[ ${LOCAL_UID} != 1000 ]]; then
  args+=(-e HOME=/tmp/home)
fi
exec docker "${args[@]}" tooling task -t Taskfile.runtime.yml "$@"
