#!/usr/bin/env bash
# Apply the selected board's versioned file layers to a Linux staging tree.
set -euo pipefail
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo 'Usage: ./distributions/fnos/fnos.sh overlay ROOTFS_STAGING'
    exit 0
fi
if (($# != 1 && $# != 3)); then
    echo "Usage: $0 ROOTFS_STAGING [--board xiaomi-umi]" >&2
    exit 2
fi
if (($# == 3)) && [[ $2 != --board || $3 != xiaomi-umi ]]; then
    echo 'Supported board: xiaomi-umi' >&2
    exit 2
fi
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)
source=$repo/devices/xiaomi/umi/rootfs-overlay
root=$(realpath -e -- "$1")
if [[ ($root == "$repo/"* && $root != "$repo/out/"*) || ! -d $root || $root == / || $repo == "$root" || $repo == "$root/"* ]]; then
    echo 'Choose a separate RootFS staging directory outside the source checkout.' >&2
    exit 2
fi
# Git records modes and symlinks. Ignore checkout-specific ACLs and xattrs.
rsync -aH --chmod=Du=rwx,Dgo=rx,Fgo-w --chown=0:0 -- "$source/" "$root/"
