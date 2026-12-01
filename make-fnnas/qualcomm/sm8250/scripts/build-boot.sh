#!/usr/bin/env bash
# Only the native Image and qualified CSOT DTB from the SAME kernel build.
set -euo pipefail
if (($# != 5 && $# != 7)); then
    echo "Usage: $0 MAIN_BOOT KERNEL_OUT NEW_INITRD ROOT_UUID NEW_OUTPUT_DIR [ANDROID_DTBO_TABLE DTBO_INDEX]" >&2
    exit 2
fi
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../.." && pwd)
main_boot=$1
kdir=$(realpath -e -- "$2")
ramdisk=$3
uuid=$4
out=$5
rate=$(cat "$kdir/refresh")
[[ $rate == 60 || $rate == 90 ]]
krel=$(< "$kdir/include/config/kernel.release")
version=${krel%-csot${rate}-sm8250}
[[ $version =~ ^6\.18\.(0|[1-9][0-9]*)$ && $krel == "$version-csot${rate}-sm8250" ]]
(cd "$kdir"; sha256sum -c SHA256SUMS)
mkdir -- "$out"
dtb="$kdir/boot-csot.dtb"
if (($# == 7)); then
    python3 "$repo/make-fnnas/qualcomm/sm8250/boot/abl-android-v2/tools/check-installed-dtbo.py" "$6" "$7" "$dtb" --protect-live
fi
image="$kdir/arch/arm64/boot/Image"
packer="$repo/make-fnnas/qualcomm/sm8250/boot/abl-android-v2/tools/pack-abl-v2.py"
kernel_limit=$(python3 - "$packer" "$main_boot" <<'PY_GZIP_WINDOW'
import runpy
import sys

with open(sys.argv[2], "rb") as stream:
    _, (kernel, ramdisk, _), _ = runpy.run_path(sys.argv[1])["layout"](stream.read(4096))
if ramdisk <= kernel:
    raise SystemExit("Invalid ABL kernel load window")
print(ramdisk - kernel)
PY_GZIP_WINDOW
)
gzip -n -9 -c -- "$image" > "$out/Image.gz"
if (( $(stat -c %s -- "$out/Image.gz") > kernel_limit )); then
    command -v libdeflate-gzip >/dev/null || {
        printf 'Kernel gzip exceeds the %s-byte ABL window. Install libdeflate-tools and rebuild.\n' "$kernel_limit" >&2
        exit 1
    }
    libdeflate-gzip -12 -c < "$image" > "$out/Image.gz"
    gzip -dc -- "$out/Image.gz" | cmp "$image" -
    printf 'ABL compressed kernel: %s of %s bytes (libdeflate)\n' "$(stat -c %s -- "$out/Image.gz")" "$kernel_limit"
fi
boot="$out/boot-umi-csot-${rate}hz-$version.img"
fs_args=()
if [[ ${UMI_NATIVE_BTRFS:-0} == 1 ]]; then fs_args+=(--native-btrfs); fi
# pack-abl-v2 checks exact v2 layout, root UUID and load-address overlap.
python3 "$packer" "$main_boot" "$out/Image.gz" "$ramdisk" "$dtb" "$boot" "$uuid" \
    --native-cmdline "$kdir/native-display-cmdline" "${fs_args[@]}"
unpack_bootimg --boot_img "$boot" --out "$out/verify" > "$out/verify.txt"
cmp "$out/Image.gz" "$out/verify/kernel"
cmp "$ramdisk" "$out/verify/ramdisk"
cmp "$dtb" "$out/verify/dtb"
grep -F "root=UUID=$uuid" "$out/verify.txt"
