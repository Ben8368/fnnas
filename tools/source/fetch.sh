#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
source "$repo/platforms/qualcomm/sm8250/kernel/source.sh"
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 {linux|edk2|boot-donor|fnos} NEW_PATH"
    exit 0
fi
[[ $# == 2 && ! -e $2 && ! -L $2 ]] || { echo 'Select a source and a new destination.' >&2; exit 2; }
case $1 in
    linux)
        resolved=$(resolve_umi_linux auto)
        read -r version commit <<< "$resolved"
        git clone --depth 1 --branch "v$version" -- "$umi_linux_repo" "$2"
        [[ $(git -C "$2" rev-parse HEAD) == "$commit" ]]
        printf '%s\n' "$resolved" ;;
    edk2) exec bash "$repo/boot/loaders/edk2/fetch-source.sh" "$2" ;;
    boot-donor)
        tmp=$(mktemp -- "$2.part.XXXXXX")
        trap 'rm -f -- "$tmp"' EXIT
        curl --fail --location --retry 4 --output "$tmp" "$umi_boot_donor_url"
        printf '%s  %s\n' "$umi_boot_donor_sha256" "$tmp" | sha256sum -c -
        ln -T -- "$tmp" "$2" ;;
    fnos) exec bash "$repo/distributions/fnos/fnos.sh" download "$2" ;;
    *) echo 'Unknown source; see --help.' >&2; exit 2 ;;
esac
