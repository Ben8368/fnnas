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
lock_file="$(dirname "$0")/source-lock.json"
mapfile -t top_level_submodules < <(python3 - "$lock_file" <<'PY'
import json
import sys

lock = json.load(open(sys.argv[1], encoding="utf-8"))
for path in lock["submodules"]:
    print(path)
PY
)
git -C "$target" submodule update --init -- "${top_level_submodules[@]}"
mapfile -t nested_submodules < <(python3 - "$lock_file" <<'PY'
import json
import sys

lock = json.load(open(sys.argv[1], encoding="utf-8"))
for path in lock.get("nested_submodules", {}):
    print(path.removeprefix("Mu_Basecore/"))
PY
)
git -C "$target/Mu_Basecore" submodule update --init -- "${nested_submodules[@]}"

actual=$(git -C "$target" rev-parse HEAD)
if [[ "$actual" != "$commit" ]]; then
  echo "source revision mismatch: expected $commit, got $actual" >&2
  exit 1
fi

"$(dirname "$0")/verify-source.sh" "$target"
printf 'Fetched %s at %s. Preserve its LICENSE and per-file notices.\n' "$repo_url" "$actual"
