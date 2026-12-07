#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 [xiaomi-umi] (prints source metadata; no device access)"
    exit 0
fi
[[ $# -le 1 && ${1:-xiaomi-umi} == xiaomi-umi ]] || { echo 'Supported device: xiaomi-umi' >&2; exit 2; }
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cat "$repo/devices/xiaomi/umi/board.yaml"
