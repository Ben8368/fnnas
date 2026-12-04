#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR" >&2
  exit 2
fi
if [[ $(uname -s) != Linux || ( $(uname -m) != x86_64 && $(uname -m) != aarch64 ) ]]; then
  echo "The upstream UEFI builder recommends Linux x86_64/aarch64; refusing this unqualified host." >&2
  exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(cd -- "$1" && pwd)
expected_source=$(python3 - "$script_dir/source-lock.json" <<'PY'
import json
import sys

print(json.load(open(sys.argv[1], encoding="utf-8"))["commit"])
PY
)
actual_source=$(git -C "$source_dir" rev-parse HEAD)
if [[ "$actual_source" != "$expected_source" ]]; then
  echo "source revision mismatch: expected $expected_source, got $actual_source" >&2
  exit 1
fi
git -C "$source_dir" submodule update --init -- Mu_Basecore
"$script_dir/verify-source.sh" "$source_dir"
git -C "$source_dir/Mu_Basecore" submodule update --init -- \
  MdePkg/Library/MipiSysTLib/mipisyst \
  MdePkg/Library/BaseFdtLib/libfdt \
  MdeModulePkg/Library/BrotliCustomDecompressLib/brotli \
  SecurityPkg/DeviceSecurity/SpdmLib/libspdm
python3 "$script_dir/prepare-linux-profile.py" "$source_dir"

cd "$source_dir"
python3 build_uefi.py --device umiLinux --release DEBUG
python3 "$script_dir/verify-android-boot-v2.py" \
  "$source_dir/Mu-umiLinux-0.img" \
  "$source_dir/Resources/DTBs/umiLinux.dtb"
printf '%s\n' 'Build finished. Inspect the output and Android Boot wrapper; this script never flashes a device.'
