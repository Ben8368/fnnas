#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR [NEW_OUTPUT_DIR]"
  exit 0
fi
if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 PINNED_UEFI_SOURCE_DIR [NEW_OUTPUT_DIR]" >&2
  exit 2
fi
if [[ $(uname -s) != Linux || ( $(uname -m) != x86_64 && $(uname -m) != aarch64 ) ]]; then
  echo "The upstream UEFI builder recommends Linux x86_64/aarch64; refusing this unqualified host." >&2
  exit 1
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(cd -- "$1" && pwd)
for tool in flock mkfs.fat fsck.fat mcopy; do
  if ! command -v "$tool" >/dev/null; then
    echo "missing $tool (install util-linux, dosfstools and mtools)" >&2
    exit 1
  fi
done
exec 9>"$source_dir/.git/sm8250-umi-uefi.lock"
flock -n 9 || { echo "another Umi UEFI build is using $source_dir" >&2; exit 1; }
if [[ $# -eq 2 ]]; then
  mkdir -- "$2"
  output_dir=$(cd -- "$2" && pwd)
else
  output_dir=$(mktemp -d "$source_dir/umiLinux-run.XXXXXX")
fi
printf 'Umi UEFI evidence directory: %s\n' "$output_dir"

cd "$source_dir"
{
  "$script_dir/verify-source.sh" "$source_dir"
  if ! git diff --quiet --ignore-submodules=all HEAD --; then
    echo "tracked UEFI checkout files differ from the pin; use a clean fetched clone" >&2
    exit 1
  fi
  printf 'SM8250-UMI HEAD: %s\n' "$(git -C "$script_dir" rev-parse HEAD)"
  printf 'Profile: umiLinux DEBUG CLANGPDB AARCH64 (firmware only)\n'
  if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf 'Actions run: %s, attempt: %s\n' "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"
  fi
  sha256sum "$script_dir"/{source-lock.json,prepare-linux-profile.py,package-ram-experiment.py,build-linux-ram-experiment.sh,verify-source.sh}
  sha256sum Resources/MuPatches/{AsmMacroLib,Auth-Service,Boot-Manager,Timer,Usb-Bus}.patch
  python3 -u "$script_dir/prepare-linux-profile.py" "$source_dir"
  export CLANGPDB_AARCH64_PREFIX=${CLANGPDB_AARCH64_PREFIX:-aarch64-linux-gnu-}
  # Stuart imports DeviceBuild.py from the hashed overlay.
  export PYTHONDONTWRITEBYTECODE=1
  python3 -u build_uefi.py --device umiLinux --release DEBUG
} 2>&1 | tee "$output_dir/build.log"

fd=Build/umiLinuxPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd
cp BootShim/BootShim.bin "$fd" Resources/DTBs/umiLinux.dtb \
  Platforms/Xiaomi/umiLinuxPkg/overlay-manifest.json Build/BUILDLOG_umiLinuxPkg.txt "$output_dir/"
cmp Mu-umiLinux-0.bin <(cat BootShim/BootShim.bin "$fd")
{
  ramdisk="$output_dir/ram-fat.img"
  truncate -s 8M "$ramdisk"
  mkfs.fat --invariant -F 16 -s 1 -n UMIDIAG "$ramdisk"
  printf 'FnNAS Xiaomi Umi diagnostic RAM payload\n' > "$output_dir/README.TXT"
  TZ=UTC touch -t 202001010000 "$output_dir/README.TXT"
  TZ=UTC mcopy -m -i "$ramdisk" "$output_dir/README.TXT" ::README.TXT
  fsck.fat -n "$ramdisk"
  mcopy -i "$ramdisk" ::README.TXT - | cmp - "$output_dir/README.TXT"
  python3 "$script_dir/package-ram-experiment.py" "$output_dir" \
    --mkbootimg "$source_dir/Resources/Scripts/mkbootimg.py"
} 2>&1 | tee "$output_dir/audit.log"
(
  cd "$output_dir"
  sha256sum BootShim.bin SILICIUM_UEFI.fd umiLinux.dtb ram-fat.img README.TXT \
    overlay-manifest.json BUILDLOG_umiLinuxPkg.txt build.log audit.log Mu-umiLinux-*.img > SHA256SUMS
  sha256sum -c SHA256SUMS
)
