#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate tracked project metadata; immutable vendor snapshots are checked on import."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
FILES = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"]).decode().split("\0")[:-1]
PROJECT = (".github/", "boot/", "devices/", "distributions/", "docs/", "platforms/", "tools/")
VENDOR = "platforms/qualcomm/sm8250/sources/"
errors = []


def expect(value, context):
    if not value:
        errors.append(context)


for name in FILES:
    if name.startswith(VENDOR) or (not name.startswith(PROJECT) and "/" in name):
        continue
    path = ROOT / name
    if not path.is_file():
        continue
    try:
        if path.suffix in {".yaml", ".yml"}:
            list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        elif path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        elif path.suffix == ".md":
            for link in re.findall(r"\]\(([^\s)]+)\)", path.read_text(encoding="utf-8")):
                url = urlsplit(link)
                if not url.scheme and not url.netloc and url.path and not url.path.startswith("/"):
                    expect((path.parent / unquote(url.path)).exists(), f"{name}: missing link {link}")
    except (ValueError, yaml.YAMLError) as error:
        errors.append(f"{name}: {error}")


def file(path):
    return ROOT / path


def digest(path):
    return hashlib.sha256(file(path).read_bytes()).hexdigest()


sha = r"[0-9a-f]{40}"
hash256 = r"[0-9a-f]{64}"
uefi = json.loads(file("boot/loaders/edk2/source-lock.json").read_text(encoding="utf-8"))
expect(all(re.fullmatch(sha, x) for x in [uefi["commit"], *uefi["submodules"].values(),
                                        *uefi["nested_submodules"].values()]), "invalid EDK2 source pin")
expect(bool(re.fullmatch(hash256, uefi["device_dtb_sha256"])), "invalid EDK2 donor DTB digest")
linux_lock = file("platforms/qualcomm/sm8250/kernel/source.sh").read_text(encoding="utf-8")
expect(re.search(rf"^umi_linux_locked_commit={sha}$", linux_lock, re.M), "invalid historical Linux commit")
expect(re.search(rf"^umi_boot_donor_sha256={hash256}$", linux_lock, re.M), "invalid historical ABL donor digest")
for path in (ROOT / "distributions/fnos/sources").glob("*.lock"):
    try:
        source = tomllib.loads(path.read_text(encoding="utf-8"))["source"]
        # Old, signed download pointers without a verified archived digest are reference-only.
        if path.name == "fnos-upstream.lock":
            expect(bool(re.fullmatch(hash256, source["sha256"])) and source["bytes"] > 0,
                   "the active fnOS archive requires an exact byte count and digest")
    except (ValueError, KeyError) as error:
        errors.append(f"{path.name}: {error}")

for line in file("LICENSES/retained.sha256").read_text(encoding="utf-8").splitlines():
    expected, path = line.split("  ", 1)
    expect(file(path).is_file() and digest(path) == expected, f"license text changed or missing: {path}")
for path in ("tools/build/boot.sh", "tools/build/image.sh", "tools/build/uefi.sh",
             "tools/source/fetch.sh", "tools/verify/image.sh", "tools/verify/check-repository.py"):
    expect("SPDX-License-Identifier: GPL-2.0-only" in file(path).read_text(encoding="utf-8"),
           f"missing new-entry SPDX: {path}")
if errors:
    raise SystemExit("\n".join(errors))
print("OK: repository metadata, source pins, notices and relative links")
