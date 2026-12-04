#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create an isolated Linux-only Umi DSC/FDF overlay in a pinned source clone."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess


FORBIDDEN = re.compile(r"UniXNU|DarwinBoot", re.IGNORECASE)
EXCLUDED = (
    "Application/UmiMemoryDiag",
    "Application/UmiPayloadCheck",
    "Application/UmiPayload64Check",
    "Drivers/UmiTouchDxe",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(source: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(source), *args], text=True).strip()


def filtered(source: Path, target: Path, replacements: dict[str, str]) -> list[str]:
    removed = []
    output = []
    for line in source.read_text(encoding="utf-8").splitlines(keepends=True):
        if FORBIDDEN.search(line) or any(excluded in line for excluded in EXCLUDED):
            removed.append(line.strip())
            continue
        for old, new in replacements.items():
            line = line.replace(old, new)
        output.append(line)
    target.write_text("".join(output), encoding="utf-8", newline="")
    return removed


def profile_hashes(source: Path, target: Path, config: Path, dtb: Path) -> dict[str, str]:
    paths = [config, dtb, *sorted(target.rglob("*"))]
    return {
        path.relative_to(source).as_posix(): sha256(path)
        for path in paths
        if path.is_file() and path != target / "overlay-manifest.json"
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="clean clone fetched with fetch-source.sh")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    lock_path = Path(__file__).with_name("source-lock.json")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    device_dtb_sha256 = lock["device_dtb_sha256"]
    actual = git(source, "rev-parse", "HEAD")
    if actual != lock["commit"]:
        raise SystemExit(f"source revision mismatch: expected {lock['commit']}, got {actual}")
    for submodule, expected in lock["submodules"].items():
        entry = git(source, "ls-tree", "HEAD", "--", submodule).split(maxsplit=3)
        if len(entry) != 4 or entry[0] != "160000" or entry[2] != expected:
            found = entry[2] if len(entry) > 2 else "missing"
            raise SystemExit(f"submodule pin mismatch for {submodule}: expected {expected}, got {found}")
        marker = source / submodule / ".git"
        if marker.exists() and git(source / submodule, "rev-parse", "HEAD") != expected:
            raise SystemExit(f"initialized submodule does not match lock: {submodule}")
    for submodule, expected in lock.get("nested_submodules", {}).items():
        nested_path = Path(submodule).relative_to("Mu_Basecore").as_posix()
        entry = git(source / "Mu_Basecore", "ls-tree", "HEAD", "--", nested_path).split(maxsplit=3)
        if len(entry) != 4 or entry[0] != "160000" or entry[2] != expected:
            found = entry[2] if len(entry) > 2 else "missing"
            raise SystemExit(f"nested submodule pin mismatch for {submodule}: expected {expected}, got {found}")
        marker = source / submodule / ".git"
        if marker.exists() and git(source / submodule, "rev-parse", "HEAD") != expected:
            raise SystemExit(f"initialized nested submodule does not match lock: {submodule}")
    package = source / "Platforms/Xiaomi/umiPkg"
    target = source / "Platforms/Xiaomi/umiLinuxPkg"
    config = source / "Resources/Configs/umi.toml"
    linux_config = config.with_name("umiLinux.toml")
    device_dtb = source / "Resources/DTBs/umiLinux.dtb"
    manifest_path = target / "overlay-manifest.json"
    local_diag = Path(__file__).parent / "overlay/LinuxMemoryMapDiag"
    device_dtb_source = Path(__file__).parent.parent / "abl-android-v2/baseline/armbian-baseline-umi-csot.dtb"
    if not device_dtb_source.is_file() or sha256(device_dtb_source) != device_dtb_sha256:
        raise SystemExit(f"missing or mismatched pinned Umi device DTB: {device_dtb_source}")
    inputs = {
        "generator": sha256(Path(__file__)),
        "source_lock": sha256(lock_path),
        "device_dtb": device_dtb_sha256,
        **{path.name: sha256(path) for path in sorted(local_diag.iterdir())},
    }
    if any(path.exists() or path.is_symlink() for path in (target, linux_config, device_dtb)):
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (manifest.get("schema"), manifest.get("source_commit"), manifest.get("inputs_sha256")) == (
                2, actual, inputs
            ) and manifest.get("files_sha256") == profile_hashes(source, target, linux_config, device_dtb):
                print(f"Verified existing Linux-only diagnostic profile in {target}")
                return 0
        raise SystemExit("existing Umi Linux overlay is incomplete, changed or outdated; fetch a fresh source clone")
    if not package.is_dir() or not config.is_file():
        raise SystemExit("missing pinned upstream Umi package or config")

    shutil.copytree(package, target)
    (target / "README.md").unlink(missing_ok=True)
    for relative in EXCLUDED:
        shutil.rmtree(target / relative, ignore_errors=True)

    replacements = {"umiPkg/": "umiLinuxPkg/"}
    for path in target.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".dsc", ".fdf", ".dec", ".inf"}:
            text = path.read_text(encoding="utf-8")
            for old, new in replacements.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8", newline="")

    # The upstream Umi package is a firmware source package, but it does not
    # provide the DeviceBuild.py entry point required by build_uefi.py. Reuse
    # the pinned upstream Xiaomi builder skeleton and bind it to the isolated
    # Linux profile. Preserve its SPDX and copyright header verbatim.
    device_build = source / "Platforms/Xiaomi/aliothPkg/DeviceBuild.py"
    linux_device_build = target / "DeviceBuild.py"
    if not device_build.is_file():
        raise SystemExit(f"missing pinned Xiaomi DeviceBuild.py template: {device_build}")
    build_text = device_build.read_text(encoding="utf-8")
    for old, new in (
        ("aliothPkg", "umiLinuxPkg"),
        ("alioth.dsc", "umiLinux.dsc"),
        ("alioth", "umiLinux"),
    ):
        build_text = build_text.replace(old, new)
    build_text, non_recursive_count = re.subn(
        r"(RequiredSubmodule\s*\([^,]+,\s*)True(\s*\))",
        r"\1False\2",
        build_text,
    )
    if non_recursive_count != len(lock["submodules"]):
        raise SystemExit(
            "unexpected number of required Xiaomi submodule entries: "
            f"expected {len(lock['submodules'])}, got {non_recursive_count}"
        )
    linux_device_build.write_text(build_text, encoding="utf-8", newline="")

    dsc = target / "umi.dsc"
    linux_dsc = target / "umiLinux.dsc"
    removed_dsc = filtered(
        dsc,
        linux_dsc,
        {
            "PLATFORM_NAME                  = umi": "PLATFORM_NAME                  = umiLinux",
            "0AA866E8-88D2-4CCD-910E-E43689D65E5B": "57441474-AE6D-4E04-916C-A3096DA13528",
            "OUTPUT_DIRECTORY               = Build/umiPkg": "OUTPUT_DIRECTORY               = Build/umiLinuxPkg",
            "FLASH_DEFINITION               = umiLinuxPkg/umi.fdf": "FLASH_DEFINITION               = umiLinuxPkg/umiLinux.fdf",
        },
    )
    # The copied DSC's include and platform names are rewritten after filtering.
    dsc_text = linux_dsc.read_text(encoding="utf-8").replace(
        "FLASH_DEFINITION               = umi.fdf",
        "FLASH_DEFINITION               = umiLinux.fdf",
    )
    linux_dsc.write_text(dsc_text, encoding="utf-8", newline="")

    fdf = target / "umi.fdf"
    linux_fdf = target / "umiLinux.fdf"
    removed_fdf = filtered(
        fdf,
        linux_fdf,
        {
            "Include/APRIORI.inc": "Include/APRIORI-LINUX.inc",
            "Include/DXE.inc": "Include/DXE-LINUX.inc",
        },
    )
    apriori = target / "Include/APRIORI.inc"
    linux_apriori = target / "Include/APRIORI-LINUX.inc"
    removed_apriori = filtered(apriori, linux_apriori, replacements)
    apriori_order = target / "Include/APRIORI-order.json"
    order_data = json.loads(apriori_order.read_text(encoding="utf-8"))
    order_data["inserted_source_modules"] = [
        item for item in order_data.get("inserted_source_modules", []) if not FORBIDDEN.search(item)
    ]
    apriori_order.write_text(json.dumps(order_data, indent=2) + "\n", encoding="utf-8")
    dxe = target / "Include/DXE.inc"
    linux_dxe = target / "Include/DXE-LINUX.inc"
    removed_dxe = filtered(dxe, linux_dxe, replacements)
    apriori.unlink()
    dxe.unlink()
    with linux_dxe.open("a", encoding="utf-8", newline="") as stream:
        stream.write("  INF umiLinuxPkg/Application/LinuxMemoryMapDiag/LinuxMemoryMapDiag.inf\n")
    with linux_dsc.open("a", encoding="utf-8", newline="") as stream:
        stream.write("\n[Components]\n  umiLinuxPkg/Application/LinuxMemoryMapDiag/LinuxMemoryMapDiag.inf\n")

    # Give the generated copy its own filenames and package paths.
    (target / "umi.dec").replace(target / "umiLinux.dec")
    (target / "umi.dsc").unlink()
    (target / "umi.fdf").unlink()
    linux_dec = target / "umiLinux.dec"
    dec_text = linux_dec.read_text(encoding="utf-8").replace("PACKAGE_NAME = umiPkg", "PACKAGE_NAME = umiLinuxPkg")
    linux_dec.write_text(dec_text, encoding="utf-8", newline="")
    for old, new in (("umiPkg/", "umiLinuxPkg/"), ("umi.dec", "umiLinux.dec")):
        for path in target.rglob("*.inf"):
            data = path.read_text(encoding="utf-8")
            path.write_text(data.replace(old, new), encoding="utf-8", newline="")
        data = linux_dsc.read_text(encoding="utf-8")
        linux_dsc.write_text(data.replace(old, new), encoding="utf-8", newline="")

    # Do not carry Darwin-specific memory labels/comments into the Linux profile.
    memory_map = target / "Library/MemoryMapLib/MemoryMapLib.c"
    memory = memory_map.read_text(encoding="utf-8")
    for old, new in (
        ("Darwin High RAM", "Linux High RAM (experimental)"),
        ("Darwin RAM", "Linux Low RAM (experimental)"),
        ("Darwin", "Linux"),
        ("XNU", "Linux"),
    ):
        memory = memory.replace(old, new)
    memory_map.write_text(memory, encoding="utf-8", newline="")

    config_text = config.read_text(encoding="utf-8")
    # Compile once using the upstream builder's raw BootShim + FD output.
    # Android wrappers are assembled separately with explicit layout options.
    config_prefix, separator, _ = config_text.partition("[boot_image_kernel]\n")
    if not separator:
        raise SystemExit("missing pinned upstream Umi boot image config")
    linux_config.write_text(config_prefix + '[payload]\ntype = "raw"\n', encoding="utf-8", newline="")

    shutil.copy2(device_dtb_source, device_dtb)

    diag_dir = target / "Application/LinuxMemoryMapDiag"
    diag_dir.mkdir(parents=True)
    for file in local_diag.iterdir():
        shutil.copy2(file, diag_dir / file.name)

    manifests = [
        linux_dsc,
        linux_fdf,
        linux_apriori,
        linux_dxe,
        linux_device_build,
        linux_config,
        apriori_order,
        memory_map,
        device_dtb,
        *diag_dir.iterdir(),
    ]
    for path in manifests:
        if path.suffix.lower() in {".dsc", ".fdf", ".inc", ".inf"} and FORBIDDEN.search(path.read_text(encoding="utf-8")):
            raise SystemExit(f"forbidden boot component remains in {path.relative_to(source)}")
        if path.suffix.lower() in {".dsc", ".fdf", ".inc", ".inf"} and any(
            excluded in path.read_text(encoding="utf-8") for excluded in EXCLUDED
        ):
            raise SystemExit(f"excluded component reference remains in {path.relative_to(source)}")
    for path in target.rglob("*"):
        if path.is_file() and FORBIDDEN.search(path.read_text(encoding="utf-8", errors="ignore")):
            raise SystemExit(f"forbidden boot component string remains in {path.relative_to(source)}")
    manifest = {
        "schema": 2,
        "source_commit": actual,
        "submodules": lock["submodules"],
        "nested_submodules": lock.get("nested_submodules", {}),
        "profile": "umiLinux",
        "scope": "Umi diagnostic UEFI BootShim and FD",
        "device_dtb_source": str(device_dtb_source),
        "device_dtb_sha256": device_dtb_sha256,
        "removed_manifest_entries": {
            "dsc": removed_dsc,
            "fdf": removed_fdf,
            "apriori": removed_apriori,
            "dxe": removed_dxe,
        },
        "inputs_sha256": inputs,
        "files_sha256": profile_hashes(source, target, linux_config, device_dtb),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared Linux-only diagnostic profile in {target}")
    print("Static manifest check passed; firmware build and device boot are not implied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
