#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

readonly repo_url="https://github.com/reAAAq/uefi-umi.git"
readonly commit="48bc41218c480519bfd299c22205f44e418df9d0"

if [[ $# -ne 1 ]]; then
  echo "usage: $0 TARGET_DIR" >&2
  exit 2
fi

target=$1
if [[ -e "$target" ]]; then
  echo "refusing to overwrite existing path: $target" >&2
  exit 1
fi

git clone --no-checkout "$repo_url" "$target"
git -C "$target" checkout --detach "$commit"
git -C "$target" submodule update --init --recursive

actual=$(git -C "$target" rev-parse HEAD)
if [[ "$actual" != "$commit" ]]; then
  echo "source revision mismatch: expected $commit, got $actual" >&2
  exit 1
fi

"$(dirname "$0")/verify-source.sh" "$target"
printf 'Fetched %s at %s. Preserve its LICENSE and per-file notices.\n' "$repo_url" "$actual"
