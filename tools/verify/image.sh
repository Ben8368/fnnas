#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
case ${1:-} in
    --help|-h) printf 'Usage: %s {base|native|uefi} ARGS...\n' "$0" ;;
    base) shift; exec bash "$repo/distributions/fnos/fnos.sh" inspect "$@" ;;
    native) shift; exec "${FNOS_PYTHON:-python3}" -B "$repo/distributions/fnos/scripts/native-rootfs.py" verify "$@" ;;
    uefi) shift; exec python3 -B "$repo/boot/loaders/edk2/package-ram-experiment.py" "$@" --verify-only ;;
    *) echo 'Select base, native or uefi; see --help.' >&2; exit 2 ;;
esac
