#!/usr/bin/env bash
# Build a Umi kernel package on a disposable Ubuntu runner.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo"
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 PROFILE NEW_NATIVE_WORK_DIR"
    exit 0
fi
profile=${1:?specify a Umi kernel profile}
case $profile in release|csot-60|csot-90|csot-90-touch|csot-90-audio|csot-90-touch-audio|csot-90-touch-audio-lte|lab-60|lab-90) ;; *) exit 2 ;; esac
[[ $# == 2 ]] || { echo "Usage: $0 PROFILE NEW_NATIVE_WORK_DIR" >&2; exit 2; }
work=$(realpath -m -- "$2")
case $work in /mnt/*) echo 'Use a native Linux filesystem for kernel builds.' >&2; exit 2 ;; esac
mkdir -- "$work"
mkdir "$work/evidence"
exec > >(tee "$work/evidence/build.log") 2>&1
source platforms/qualcomm/sm8250/kernel/source.sh
release=${umi_boot_donor_url%/*}
boot=${umi_boot_donor_url##*/}
if [[ -n ${UMI_BASE_INPUT_DIR:-} ]]; then
    base_inputs=$(realpath -e -- "$UMI_BASE_INPUT_DIR")
    [[ -d $base_inputs ]] || { echo "Not a directory: $base_inputs" >&2; exit 1; }
    fetch() {
        [[ -f $base_inputs/$1 ]] || { echo "Missing cached base input: $base_inputs/$1" >&2; exit 1; }
        cp -- "$base_inputs/$1" "$work/$1"
    }
else
    fetch() { curl --fail --location --retry 4 --retry-all-errors -o "$work/$1" "$release/$1"; }
fi
git rev-parse HEAD > "$work/evidence/project.sha"
printf '%s\n' "$profile" > "$work/evidence/profile"
printf '%s\n' "$(git status --porcelain --untracked-files=no)" > "$work/evidence/project-status.txt"
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf '%s\t%s\t%s\t%s\n' "$GITHUB_REPOSITORY" "$GITHUB_REF_NAME" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" > "$work/evidence/actions.tsv"
fi
"${CROSS_COMPILE:-aarch64-linux-gnu-}gcc" --version
unset CSOT_REFRESH CSOT_LAB CSOT_TOUCH CSOT_AUDIO CSOT_MODEM
case $profile in
    release) export CSOT_REFRESH=60 ;;
    csot-90-touch) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts ;;
    csot-90-audio) export CSOT_REFRESH=90 CSOT_AUDIO=1 ;;
    csot-90-touch-audio) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts CSOT_AUDIO=1 ;;
    csot-90-touch-audio-lte) export CSOT_REFRESH=90 CSOT_TOUCH=st-fts CSOT_AUDIO=1 CSOT_MODEM=1 ;;
    *) export CSOT_REFRESH=${profile#*-} ;;
esac
fetch "$boot"
if [[ $profile == lab-* ]]; then
    export CSOT_LAB=1
fi
# The project builders verify source revisions and baseline SHA-256 before use.
UMI_PATCH_MANIFEST="$work/evidence/armbian-patches.tsv" bash tools/build/kernel.sh "$work/$boot" "$work/kernel"
kernel_out=$work/kernel/kernel-out
if [[ $profile == lab-* ]]; then
    kernel_out=$work/kernel/csot-out
fi
install -m644 "$kernel_out/touch-profile" "$work/evidence/touch-profile"
install -m644 "$kernel_out/audio-profile" "$work/evidence/audio-profile"
install -m644 "$kernel_out/modem-profile" "$work/evidence/modem-profile"
install -m644 "$kernel_out/kernel-source.tsv" "$work/evidence/kernel-source.tsv"
if [[ -f $work/kernel/trim-patches.tsv ]]; then
    install -m644 "$work/kernel/trim-patches.tsv" "$work/evidence/trim-patches.tsv"
fi
output=$work/evidence/kernel
for file in arch/arm64/boot/Image boot-csot.dtb native-display-cmdline \
    include/config/kernel.release .config SHA256SUMS; do
    install -Dm644 "$kernel_out/$file" "$output/$file"
done
(cd "$output"; sha256sum -c SHA256SUMS)
if [[ $profile != lab-* && ${PACKAGE_UMI_KERNEL:-false} == true ]]; then
    module_root=$work/kernel-modules
    krel=$(< "$kernel_out/include/config/kernel.release")
    make -s -C "$work/kernel/linux" O="$kernel_out" ARCH=arm64 \
        CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}" LOCALVERSION="-csot${CSOT_REFRESH}-sm8250" \
        -j"${JOBS:-$(nproc)}" INSTALL_MOD_PATH="$module_root" INSTALL_MOD_STRIP=1 modules_install
    rm -f "$module_root/lib/modules/$krel/build" "$module_root/lib/modules/$krel/source"
    depmod -b "$module_root" "$krel"
    bash tools/build/build-openzfs.sh "$work/kernel/linux" "$kernel_out" "$module_root" "$work/openzfs"
    python3 -B tools/build/kernel-release.py pack "$kernel_out" "$module_root" "$work/evidence" \
        --profile "$profile" --source "$(< "$work/evidence/project.sha")"
fi
(
    cd "$work/evidence"
    # build.log is still streaming. It is retained alongside the manifest.
    find . -maxdepth 1 -type f ! -name build.log ! -name SHA256SUMS -print0 |
        LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
    sha256sum -c SHA256SUMS
)
