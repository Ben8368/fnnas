#!/usr/bin/env bash
# Host-only PR regressions. Run from the repository root on Linux.
set -euo pipefail
while IFS= read -r -d '' file; do
    if [[ -f "$file" ]]; then bash -n "$file"; fi
done < <(git ls-files -z -- ':(glob)make-fnnas/qualcomm/sm8250/**/*.sh' renas rekernel \
    'make-fnnas/fnnas-files/different-files/xiaomi-umi/rootfs/usr/local/bin/*' 'make-fnnas/fnnas-files/different-files/xiaomi-umi/rootfs/usr/local/sbin/*' \
    'make-fnnas/fnnas-files/different-files/xiaomi-umi/rootfs/usr/local/lib/umi/*')
locked_kernel=$(bash rekernel -b xiaomi-umi query locked)
[[ $locked_kernel =~ ^6\.18\.[0-9]+[[:space:]][0-9a-f]{40}$ ]]
bash renas -b xiaomi-umi kernel query --help >/dev/null
boot_help=$(bash renas -b xiaomi-umi boot --help)
[[ $boot_help == *'renas -b xiaomi-umi boot'* ]]

check_rejected_board_selection() {
    local output status=0
    output=$(bash renas "$@" --help 2>&1) || status=$?
    if [[ $status != 2 || $output != 'Select xiaomi-umi once, with no other board.' ]]; then
        printf 'Unexpected mixed-board result (%s): %s\n' "$status" "$output" >&2
        exit 1
    fi
}
check_rejected_board_selection -b xiaomi-umi -b rockchip
check_rejected_board_selection -b rockchip --board xiaomi-umi
check_rejected_board_selection -b xiaomi-umi --Board xiaomi-umi
check_rejected_board_selection -b xiaomi-umi_rockchip
check_rejected_board_selection -b rockchip_xiaomi-umi
bash renas -b xiaomi-umi -k 6.18.y -a true kernel query --help >/dev/null
if bash renas -b xiaomi-umi -k 6.18.y -a false kernel query --help; then
    echo 'A fixed Umi kernel selection must name a concrete version.' >&2
    exit 1
fi
bash renas -b xiaomi-umi build --help
bash renas -r Ben8368/fnnas -k 6.18.y --Autokernel true -b xiaomi-umi -- native --help
bash renas -b xiaomi-umi native-debug --help
bash renas -b xiaomi-umi native-acceptance --help
if bash renas -s 6000 -b xiaomi-umi native --help; then
    echo 'An unsupported upstream option reached the Umi backend.' >&2
    exit 1
fi
python3 -B -m unittest discover -v -s make-fnnas/qualcomm/sm8250/boot/abl-android-v2/tests
python3 -B -m unittest discover -v -s make-fnnas/qualcomm/sm8250/scripts/tests -p test_kernel_release.py
bash make-fnnas/qualcomm/sm8250/scripts/tests/test_kernel_patches.sh
python3 -B -m unittest discover -v -s make-fnnas/qualcomm/sm8250/kernel/config/csot/tests
bash make-fnnas/qualcomm/sm8250/scripts/tests/test-serial-enrollment.sh
bash make-fnnas/qualcomm/sm8250/scripts/tests/test-charge-limit.sh
