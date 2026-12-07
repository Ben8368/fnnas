#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect and verify evidence for a supervised Umi native fnOS OTA."""
import argparse
import hashlib
import json
import os
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import subprocess
import sys


BOARD = "xiaomi-umi"
MIB = 1024 * 1024
BUILD = Path("/etc/umi-build")
KERNEL_RECORDS = ("kernel-local-build.json", "kernel-candidate.json", "kernel-promotion.json")
RESIZE_GUARD = Path("/etc/systemd/system/resize-rootfs.service.d/90-umi-layout.conf")
ROOTFS_POLICY = "/etc/umi-build/rootfs-policy.json"
RESIZE_CONDITION = f"ConditionPathExists=!{ROOTFS_POLICY}"
PROTECTED = (
    BUILD, RESIZE_GUARD, Path("/etc/fstab"),
    Path("/etc/udev/rules.d/90-umi-ufs-protect.rules"),
    Path("/usr/local/libexec/umi-grow-rootfs"),
    Path("/usr/lib/systemd/system/umi-grow-rootfs.service"),
    Path("/etc/systemd/system/multi-user.target.wants/umi-grow-rootfs.service"),
    Path("/usr/local/libexec/umi-reconcile-module-loads"),
    Path("/usr/local/sbin/umi-ota"),
)
OBSERVED = (Path("/boot"), Path("/etc/modules"), Path("/etc/modules-load.d"),
            Path("/etc/apt/preferences.d"), Path("/etc/kernel"),
            Path("/etc/initramfs/post-update.d"), Path("/usr/lib/firmware"))
PARTITION_SIZES = {"boot": 128 * MIB, "dtbo": 32 * MIB}
HASH = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MODULE = re.compile(r"\.ko(?:\.(?:xz|gz|zst))?$")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8", env=dict(os.environ, LC_ALL="C"))


def read_json(path):
    return json.loads(path.read_bytes())


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def file_inventory(path, result, *, missing_ok=False):
    try:
        meta = path.lstat()
    except FileNotFoundError:
        if not missing_ok:
            raise
        result[str(path)] = None
        return
    entry = {"mode": stat.S_IMODE(meta.st_mode), "uid": meta.st_uid, "gid": meta.st_gid}
    if stat.S_ISDIR(meta.st_mode):
        entry["directory"] = True
        for child in sorted(path.iterdir()):
            file_inventory(child, result)
    elif stat.S_ISREG(meta.st_mode):
        entry["sha256"] = sha256(path)
    elif stat.S_ISLNK(meta.st_mode):
        entry["symlink"] = os.readlink(path)
    else:
        raise ValueError(f"Unexpected file type: {path}")
    result[str(path)] = entry


def bundle_inventory(directory):
    # Include byte identities of all supplied material, including the original
    # vendor manifest, LiveUpdate and any scripts, without executing or unpacking it.
    root = directory.resolve(strict=True)
    inventory = {}
    for current, dirs, files in os.walk(root, onerror=fail_walk):
        for name in sorted(dirs + files):
            path = Path(current) / name
            meta = path.lstat()
            if stat.S_ISDIR(meta.st_mode):
                continue
            require(stat.S_ISREG(meta.st_mode) and meta.st_size > 0, f"Invalid OTA input: {path}")
            inventory[path.relative_to(root).as_posix()] = {"bytes": meta.st_size, "sha256": sha256(path)}
    require(bool(inventory), "No original OTA files supplied")
    return inventory


def fail_walk(error):
    raise error


def partition_layout(rows, root_source):
    by_label = {}
    for row in rows:
        label = row.get("partlabel")
        if label in {"boot_a", "boot_b", "dtbo_a", "dtbo_b"}:
            raise ValueError(f"Unexpected A/B partition: {label}")
        if label in (*PARTITION_SIZES, "userdata"):
            require(label not in by_label, f"Ambiguous GPT partition: {label}")
            require(row["type"] == "part" and row.get("partuuid") and row.get("pkname"),
                    f"Missing GPT identity: {label}")
            by_label[label] = row
    require(set(by_label) == {*PARTITION_SIZES, "userdata"}, "Missing Umi GPT partitions")
    require(by_label["userdata"]["path"] == root_source, "Root is not on the Umi userdata partition")
    require(len({row["partuuid"] for row in by_label.values()}) == len(by_label), "Duplicate GPT partition UUID")
    for label, size in PARTITION_SIZES.items():
        require(by_label[label]["size"] == size, f"Unexpected {label} partition size")
    return by_label


def partition_digest(row, backup=None):
    path = Path(row["path"])
    require(path.parent == Path("/dev") and stat.S_ISBLK(path.lstat().st_mode),
            f"Unexpected block device path: {path}")
    # A device removal or short read must never produce a successful capture.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        meta = os.fstat(stream.fileno())
        major_minor = f"{os.major(meta.st_rdev)}:{os.minor(meta.st_rdev)}"
        require(stat.S_ISBLK(meta.st_mode) and major_minor == row["maj:min"], f"Block device changed: {path}")
        digest = hashlib.sha256()
        created = False
        try:
            with ExitStack() as files:
                output = None
                if backup is not None:
                    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    created = True
                    output = files.enter_context(os.fdopen(fd, "wb"))
                size = 0
                while chunk := stream.read(MIB):
                    size += len(chunk)
                    require(size <= row["size"], f"Partition grew during capture: {path}")
                    digest.update(chunk)
                    if output is not None:
                        output.write(chunk)
                require(size == row["size"], f"Incomplete {row['partlabel']} partition read")
                if output is not None:
                    output.flush()
                    os.fsync(output.fileno())
                    require(sha256(backup) == digest.hexdigest(), "Boot backup readback failed")
        except BaseException:
            if created:
                backup.unlink()
            raise
    return {"partuuid": row["partuuid"], "bytes": size, "sha256": digest.hexdigest()}


def kernel_identity(release):
    records = [BUILD / name for name in KERNEL_RECORDS if (BUILD / name).is_file()]
    if not records:
        # Previously built release images kept provenance beside rootfs.img.
        return {"release": release, "package_sha256": None, "profile": None,
                "source_commit": None, "linux_commit": None}
    require(len(records) == 1, "Conflicting kernel provenance records")
    data = read_json(records[0])
    profile = data["profile"]
    rates = {"release": "60", "csot-60": "60", "csot-90": "90"}
    if records[0].name == "kernel-local-build.json":
        rates.update(dict.fromkeys(("csot-90-touch", "csot-90-audio", "csot-90-touch-audio",
                                    "csot-90-touch-audio-lte"), "90"))
    require(profile in rates and HASH.fullmatch(data["package_sha256"])
            and all(COMMIT.fullmatch(data[key]) for key in ("source_commit", "linux_commit"))
            and release == f"{data['version']}-csot{rates[profile]}-sm8250",
            "Running kernel and package provenance do not match")
    return {"release": release, **{key: data[key] for key in ("package_sha256", "profile", "source_commit", "linux_commit")}}


def kernel_files_digest(protected, release, firmware_names):
    # Use the running module bytes/vermagic and the board firmware bytes.
    # The supporting metadata includes paths that can vary by installation.
    payload = {name: [entry["sha256"], entry["vermagic"]] for name, entry in protected.items()
               if name.startswith(f"/usr/lib/modules/{release}/") and MODULE.search(name)}
    for name in firmware_names:
        path = "/usr/lib/firmware/" + name
        payload[path] = protected[path]["sha256"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def on_umi():
    tree = Path("/sys/firmware/devicetree/base")
    return (b"xiaomi,umi" in (tree / "compatible").read_bytes().split(b"\0")
            or (tree / "model").read_bytes().rstrip(b"\0") == b"Qualcomm Technologies, Inc. xiaomi umi")


def resize_is_protected():
    require(RESIZE_CONDITION in RESIZE_GUARD.read_text().splitlines(), "Missing Umi resize guard")
    unit = "resize-rootfs.service"
    service = "org.freedesktop.systemd1"
    show = run("systemctl", "show", "-p", "LoadState", "-p", "ActiveState", "-p", "NeedDaemonReload", unit)
    properties = dict(line.split("=", 1) for line in show.splitlines() if "=" in line)
    if properties.get("ActiveState") != "inactive" or properties.get("NeedDaemonReload") != "no":
        return False
    if properties.get("LoadState") == "masked":
        return True
    if properties.get("LoadState") != "loaded":
        return False
    unit_path = json.loads(run("busctl", "--json=short", "call", service, "/org/freedesktop/systemd1",
                               service + ".Manager", "GetUnit", "s", unit))["data"][0]
    conditions = json.loads(run("busctl", "--json=short", "get-property", service, unit_path,
                                service + ".Unit", "Conditions"))["data"]
    required = ["ConditionPathExists", False, True, ROOTFS_POLICY]
    return any(condition[:4] == required for condition in conditions)


def snapshot(backup):
    require(os.geteuid() == 0 and on_umi(), "Run snapshot as root on Xiaomi Umi")
    policy = read_json(BUILD / "rootfs-policy.json")
    mount = json.loads(run("findmnt", "--json", "--nofsroot", "-o", "SOURCE,FSTYPE,UUID,OPTIONS", "--mountpoint", "/"))["filesystems"]
    require(len(mount) == 1, "Expected one root mount")
    root = mount[0]
    require(root["fstype"] == "btrfs" and UUID.fullmatch(root["uuid"] or "")
            and root["uuid"] == policy["root_uuid"] and "subvolid=5" in root["options"].split(","),
            "Root mount does not match the native Umi Btrfs policy")
    rows = json.loads(run("lsblk", "--json", "--list", "--paths", "--bytes", "-o",
                         "PATH,TYPE,SIZE,PARTLABEL,PARTUUID,PKNAME,MAJ:MIN"))["blockdevices"]
    partitions = partition_layout(rows, root["source"])
    tables = {}
    for disk in sorted({row["pkname"] for row in partitions.values()}):
        table = json.loads(run("sfdisk", "--json", "--", disk))["partitiontable"]
        require(table["label"] == "gpt" and table.get("id"), f"Missing GPT on {disk}")
        table.pop("device", None)
        for part in table["partitions"]:
            part.pop("node", None)
        table["partitions"].sort(key=lambda part: part["start"])
        require(table["id"] not in tables, "Duplicate GPT disk UUID")
        tables[table["id"]] = table
    trim = run("dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "trim").split()
    require(len(trim) == 2 and trim[0] == "installed", "Expected installed fnOS trim package")
    release = platform.release()
    identity = kernel_identity(release)
    require(re.fullmatch(r"6\.18\.[0-9]+-csot(?:60|90)-sm8250", release), "Expected a Umi Linux release")
    protected, observed = {}, {}
    modules = Path("/usr/lib/modules") / release
    require(modules.is_dir() and not modules.is_symlink(), "Missing native Umi module directory")
    for path in PROTECTED + (modules,):
        file_inventory(path, protected, missing_ok=path == Path("/usr/local/sbin/umi-ota"))
    module_paths = [name for name in protected if MODULE.search(name)]
    require(module_paths, "No running-kernel modules found")
    for name in module_paths:
        require("sha256" in protected[name], f"Expected regular kernel module: {name}")
        vermagic = run("modinfo", "-F", "vermagic", name).strip()
        require(vermagic.split()[:1] == [release], f"Wrong vermagic: {name}")
        protected[name]["vermagic"] = vermagic
    firmware = read_json(BUILD / "firmware.json")["files"]
    require(bool(firmware), "Empty Umi firmware manifest")
    for name, expected in firmware.items():
        relative = PurePosixPath(name)
        require(not relative.is_absolute() and relative.parts and ".." not in relative.parts, f"Invalid firmware path: {name}")
        path = Path("/usr/lib/firmware") / relative
        file_inventory(path, protected)
        require(protected[str(path)].get("sha256") == expected, f"Umi firmware changed: {name}")
    identity["files_sha256"] = kernel_files_digest(protected, release, firmware)
    if identity["profile"] in {"csot-90-audio", "csot-90-touch-audio", "csot-90-touch-audio-lte"}:
        file_inventory(Path("/usr/share/alsa/ucm2/conf.d/sm8250/Xiaomi Mi 10.conf"), protected)
        file_inventory(Path("/usr/share/alsa/ucm2/Xiaomi/umi/HiFi.conf"), protected)
    if identity["profile"] == "csot-90-touch-audio-lte":
        modem = read_json(BUILD / "modem.json")
        require(bool(modem), "Empty Umi modem runtime manifest")
        for name, expected in modem.items():
            relative = PurePosixPath(name)
            require(relative.parts[:1] == ("usr",) and ".." not in relative.parts,
                    f"Invalid Umi modem runtime path: {name}")
            path = Path("/") / relative
            file_inventory(path, protected)
            require(protected[str(path)].get("sha256") == expected, f"Umi modem runtime changed: {name}")
    for path in OBSERVED:
        file_inventory(path, observed, missing_ok=True)
    resize_safe = resize_is_protected()
    devices = {"dtbo": partition_digest(partitions["dtbo"]), "boot": partition_digest(partitions["boot"], backup)}
    return {"schema": 1, "board": BOARD, "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "fnos_version": trim[1], "kernel": identity, "root_uuid": root["uuid"],
            "root_partuuid": partitions["userdata"]["partuuid"], "gpt": tables, "devices": devices,
            "protected": protected, "observed": observed, "resize_safe": resize_safe,
            "dpkg_audit": run("dpkg", "--audit").strip(),
            "packages": run("dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${binary:Package}\t${Version}\n").splitlines()}


def updater_timeline(lines):
    events = []
    for number, line in enumerate(lines, 1):
        match = re.search(r"\[\s*(\d+\.\d+)\].*?trim-update\[(\d+)\]:\s*(.*)", line)
        if not match:
            continue
        timestamp, pid, message = match.groups()
        update = re.fullmatch(r"updating '([\w.+-]+)'[.]+", message)
        success = re.fullmatch(r"'([\w.+-]+)' update successfully[.]?", message)
        hook = re.fullmatch(r"execute script '(preupdate|postupdate)'[.]+", message)
        if update:
            kind, item = "update", update[1]
        elif success:
            kind, item = "success", success[1]
        elif hook:
            kind, item = "hook", hook[1]
        else:
            continue
        event = {"monotonic_seconds": timestamp, "pid": int(pid), "event": kind, "item": item}
        # The same message can reach the journal through both stdout and syslog.
        if events and all(events[-1][key] == event[key] for key in ("pid", "event", "item")):
            continue
        events.append({**event, "line": number})
    require(events, "No recognized trim-update events in the supplied journal")
    return events


def differences(before, after):
    return sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key) or
                  (key in before) != (key in after))


def validate_snapshot(state):
    require(state["schema"] == 1 and state["board"] == BOARD, "Wrong snapshot schema or board")
    require(all(UUID.fullmatch(state[key]) for key in ("boot_id", "root_uuid", "root_partuuid"))
            and state["gpt"] and state["protected"] and HASH.fullmatch(state["kernel"]["files_sha256"]),
            "Incomplete Umi snapshot")
    for label, size in PARTITION_SIZES.items():
        part = state["devices"].get(label, {})
        require(part.get("bytes") == size and HASH.fullmatch(part.get("sha256", ""))
                and UUID.fullmatch(part.get("partuuid", "")), f"Incomplete {label} partition evidence")


def compare(before, after, source, target):
    for state in (before, after):
        validate_snapshot(state)
    checks = {key: before[key] == after[key] for key in ("kernel", "root_uuid", "root_partuuid", "gpt", "devices")}
    checks.update(rebooted=before["boot_id"] != after["boot_id"],
                  fnos_version=before["fnos_version"] == source and after["fnos_version"] == target and source != target,
                  resize_guard=before["resize_safe"] is True and after["resize_safe"] is True,
                  dpkg_clean=before["dpkg_audit"] == after["dpkg_audit"] == "")
    protected = differences(before["protected"], after["protected"])
    checks["protected_files"] = not protected
    return {"retain_kernel_checks_passed": all(checks.values()), "checks": checks, "protected_changes": protected,
            "observed_changes": differences(before["observed"], after["observed"]),
            "packages_added_or_changed": sorted(set(after["packages"]) - set(before["packages"])),
            "packages_removed_or_changed": sorted(set(before["packages"]) - set(after["packages"]))}


def preflight(state, inputs, record, channel, target, backup):
    validate_snapshot(state)
    require(record["schema"] == 1 and record["board"] == BOARD
            and record["status"] == "supported" and record["mode"] == "retain-umi-kernel",
            "No supported Umi OTA record")
    require(record["source_version"] == state["fnos_version"] and record["target_version"] == target
            and target != state["fnos_version"] and record["channel"] == channel,
            "fnOS source, target or channel mismatch")
    require(HASH.fullmatch(state["kernel"]["package_sha256"] or "") and state["kernel"] == record["kernel"]
            and state["devices"]["dtbo"]["sha256"] == record["dtbo_sha256"], "Umi kernel or DTBO mismatch")
    require(inputs and inputs == record["ota_files"], "Official OTA input bytes differ from the signed record")
    require(state["dpkg_audit"] == "" and state["resize_safe"] is True, "dpkg or vendor resize guard needs attention")
    require(HASH.fullmatch(record["evidence_sha256"]), "Missing acceptance evidence SHA-256")
    boot = state["devices"]["boot"]
    require(backup.is_file() and not backup.is_symlink() and backup.stat().st_size == boot["bytes"]
            and sha256(backup) == boot["sha256"], "Off-device Boot backup differs from the snapshot")
    return {"eligible_for_supervised_replay": True, "source": record["source_version"], "target": target}


def verify_record(record, signature, public_key):
    payload = record.read_bytes()
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", public_key, "-signature", signature],
                   input=payload, stdout=subprocess.DEVNULL, check=True)
    return json.loads(payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory", help="hash a directory of untouched vendor OTA files").add_argument("directory", type=Path)
    commands.add_parser("timeline", help="extract OTA milestones from a short-monotonic journal").add_argument("journal", type=Path)
    capture = commands.add_parser("snapshot", help="capture a live native Umi before or after OTA")
    capture.add_argument("--backup-boot", type=Path, help="also save the full current Boot partition to a new file")
    diff = commands.add_parser("compare", help="verify protected state after a retain-kernel OTA")
    for item in ("before", "after"):
        diff.add_argument(item, type=Path)
    diff.add_argument("--source", required=True)
    diff.add_argument("--target", required=True)
    check = commands.add_parser("preflight", help="match a supervised replay to an externally trusted signed record")
    for item in ("snapshot", "directory", "record", "signature", "public_key", "boot_backup"):
        check.add_argument(item, type=Path)
    check.add_argument("--channel", required=True)
    check.add_argument("--target", required=True)
    args = parser.parse_args(argv)
    try:
        status = 0
        if args.command == "inventory":
            result = bundle_inventory(args.directory)
        elif args.command == "timeline":
            with args.journal.open(encoding="utf-8", errors="replace") as log:
                result = updater_timeline(log)
        elif args.command == "snapshot":
            result = snapshot(args.backup_boot)
        elif args.command == "compare":
            result = compare(read_json(args.before), read_json(args.after), args.source, args.target)
            status = int(not result["retain_kernel_checks_passed"])
        else:
            record = verify_record(args.record, args.signature, args.public_key)
            result = preflight(read_json(args.snapshot), bundle_inventory(args.directory), record,
                               args.channel, args.target, args.boot_backup)
        print(json.dumps(result, sort_keys=True, indent=2))
        return status
    except (OSError, ValueError, TypeError, IndexError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Umi OTA: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
