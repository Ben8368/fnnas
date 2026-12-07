#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 SOURCE_DIR" >&2
  exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python3 - "$script_dir/source-lock.json" "$1" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

lock_path = Path(sys.argv[1])
source = Path(sys.argv[2]).resolve()
lock = json.loads(lock_path.read_text(encoding="utf-8"))

def git(path: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(path), *args], text=True, stderr=subprocess.STDOUT
    ).strip()

actual = git(source, "rev-parse", "HEAD")
if actual != lock["commit"]:
    raise SystemExit(f"source commit mismatch: expected {lock['commit']}, got {actual}")

for submodule, expected in lock["submodules"].items():
    path = source / submodule
    entry = git(source, "ls-tree", "HEAD", "--", submodule)
    fields = entry.split(maxsplit=3)
    if len(fields) != 4 or fields[0] != "160000" or fields[2] != expected:
        found = fields[2] if len(fields) > 2 else "missing"
        raise SystemExit(f"submodule gitlink mismatch: {submodule}: expected {expected}, got {found}")
    marker = path / ".git"
    if not marker.exists():
        raise SystemExit(f"submodule is uninitialized: {submodule}; use fetch-source.sh")
    actual = git(path, "rev-parse", "HEAD")
    if actual != expected:
        raise SystemExit(f"checked out submodule mismatch: {submodule}: expected {expected}, got {actual}")
    print(f"OK submodule pin {submodule} {expected}")

for submodule, expected in lock.get("nested_submodules", {}).items():
    path = source / submodule
    relative = path.relative_to(source / "Mu_Basecore").as_posix()
    entry = git(source / "Mu_Basecore", "ls-tree", "HEAD", "--", relative)
    fields = entry.split(maxsplit=3)
    if len(fields) != 4 or fields[0] != "160000" or fields[2] != expected:
        found = fields[2] if len(fields) > 2 else "missing"
        raise SystemExit(f"nested submodule gitlink mismatch: {submodule}: expected {expected}, got {found}")
    marker = path / ".git"
    if not marker.exists():
        raise SystemExit(f"nested submodule is uninitialized: {submodule}; use fetch-source.sh")
    actual = git(path, "rev-parse", "HEAD")
    if actual != expected:
        raise SystemExit(f"checked out nested submodule mismatch: {submodule}: expected {expected}, got {actual}")
    print(f"OK nested submodule pin {submodule} {expected}")

print(f"OK source {lock['commit']}")
PY
