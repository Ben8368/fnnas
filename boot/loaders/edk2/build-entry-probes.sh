#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# No device access: derive a timing pair from the archived ABL control.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "usage: bash $0 PINNED_UEFI_CLONE ARCHIVED_CONTROL_DIR NEW_OUTPUT_DIR" >&2
  exit 2
fi
tools=$(cd -- "$(dirname -- "$0")" && pwd)
source_dir=$(cd -- "$1" && pwd)
control=$(cd -- "$2" && pwd)
pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$tools/source-lock.json")
mkdir -- "$3"
cd -- "$3"
{
  printf 'FnNAS HEAD: %s\nUEFI git objects: %s\nProfile: umi-entry-reset (3s/9s), no Linux kernel/package or EDK2 rebuild\n' "$(git -C "$tools" rev-parse HEAD)" "$pin"
  sha256sum "$tools"/{build-entry-probes.sh,headless-reset.patch,package-ram-experiment.py,source-lock.json}
  git -C "$source_dir" show "$pin:BootShim/BootShimProbe.S" > BootShimProbe.S
  git -C "$source_dir" show "$pin:Resources/Scripts/mkbootimg.py" > mkbootimg.py
  git -C "$source_dir" show "$pin:LICENSE" > upstream-LICENSE
  sha256sum BootShimProbe.S mkbootimg.py
  patch --batch --forward --fuzz=0 BootShimProbe.S < "$tools/headless-reset.patch"
  conduit=$(fdtget "$control/umiLinux.dtb" /psci method)
  printf 'CSOT DTB PSCI conduit: %s\n' "$conduit"
  [[ $conduit == smc ]] || { echo 'probe requires SMC' >&2; exit 1; }
  clang --version
  for seconds in 3 9; do
    clang --target=aarch64-linux-gnu -c BootShimProbe.S -o "reset-${seconds}s.o" \
      -DREQUIRES_KERNEL_HEADER=1 -DFD_BASE=0x9fc00000 -DFD_SIZE=0x300000 \
      -DPROBE_RESET=1 -DPROBE_DELAY_S="$seconds" -DCONTROL_SHIM_BYTES="$(stat -c %s "$control/BootShim.bin")"
    llvm-objcopy -O binary --only-section=.text "reset-${seconds}s.o" "reset-${seconds}s.bin"
    llvm-objdump -dr "reset-${seconds}s.o" > "reset-${seconds}s.dis"
  done
} 2>&1 | tee build.log
python3 "$tools/package-ram-experiment.py" "$control" --entry-probe-dir . --mkbootimg mkbootimg.py 2>&1 | tee audit.log
python3 "$tools/package-ram-experiment.py" "$control" --entry-probe-dir . --verify-only
sha256sum BootShimProbe.S mkbootimg.py upstream-LICENSE reset-* Mu-*.img build.log audit.log > SHA256SUMS
sha256sum -c SHA256SUMS
