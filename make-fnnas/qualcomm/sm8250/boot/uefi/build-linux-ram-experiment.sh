#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR" >&2
  exit 2
fi
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "The locked reference build is qualified only on macOS ARM64; refusing an unqualified build host." >&2
  exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(cd -- "$1" && pwd)
"$script_dir/verify-source.sh" "$source_dir"
python3 "$script_dir/prepare-linux-profile.py" "$source_dir"

cd "$source_dir"
python3 build_uefi.py --device umiLinux --release DEBUG
printf '%s\n' 'Build finished. Inspect the output and Android Boot wrapper; this script never flashes a device.'
