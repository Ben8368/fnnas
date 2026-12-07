#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Host-only regressions; no device commands or remote publication.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
while IFS= read -r -d '' file; do
    [[ -f $file ]] || continue
    if [[ $file == *.sh ]] || head -n 1 "$file" | grep -qE '^#!.*(([/ ]bash)|([/ ]sh))([[:space:]]|$)'; then
        bash -n "$file"
    fi
done < <(git ls-files -z -- boot devices distributions platforms tools)
locked_kernel=$(bash tools/build/kernel.sh query locked)
[[ $locked_kernel =~ ^6\.18\.[0-9]+[[:space:]][0-9a-f]{40}$ ]]
for entry in tools/source/fetch.sh tools/build/{kernel,ci-build,boot,uefi,image}.sh tools/verify/image.sh tools/device/info.sh; do
    bash "$entry" --help >/dev/null
done
for command in 'kernel query' boot build native native-debug native-local-debug native-acceptance; do
    read -ra args <<< "$command"
    bash tools/build/image.sh "${args[@]}" --help >/dev/null
done
if bash tools/device/info.sh rockchip || bash tools/build/image.sh --board rockchip; then
    echo 'Unsupported inputs were accepted.' >&2
    exit 1
fi
python3 -B tools/verify/check-repository.py
python3 -B -m unittest discover -v -s devices/xiaomi/umi/boot/abl/tests
python3 -B -m unittest discover -v -s devices/xiaomi/umi/kernel/csot/tests
python3 -B -m unittest discover -v -s distributions/fnos/scripts/tests -p test_kernel_release.py
python3 -B boot/loaders/edk2/test-fdt-replay.py
bash distributions/fnos/scripts/tests/test_kernel_patches.sh
bash distributions/fnos/scripts/tests/test-serial-enrollment.sh
bash distributions/fnos/scripts/tests/test-charge-limit.sh
