#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Configure a pinned, extracted fnOS staging tree and check a built image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tarfile
import tempfile

from base_image import digest, mounted, open_disk, inventory


QCA6390_FIRMWARE = {"qca/htbtfw20.tlv", "qca/htnv20.bin"}
UMI_ADSP_PREFIX = "qcom/sm8250/xiaomi/umi/adsp"
UMI_ADSP = UMI_ADSP_PREFIX + ".mdt"
AUDIO_UCM_FILES = {
    "card.conf": "usr/share/alsa/ucm2/conf.d/sm8250/Xiaomi Mi 10.conf",
    "HiFi.conf": "usr/share/alsa/ucm2/Xiaomi/umi/HiFi.conf",
}
VENUS_FIRMWARE = "qcom/sm8250/xiaomi/elish/venus.mbn"
REQUIRED_FIRMWARE = QCA6390_FIRMWARE | {
    "qcom/sm8250/a650_zap.mbn", "qcom/a650_gmu.bin", "qcom/a650_sqe.fw", VENUS_FIRMWARE,
}
FSTAB = "UUID={uuid} / btrfs defaults,noatime,compress=zstd:1,subvolid=5 0 1\ntmpfs /tmp tmpfs defaults,nosuid 0 0\n"
UPDATE_MASKS = ("apt-daily.timer", "apt-daily-upgrade.timer", "apt-daily-upgrade.service", "resize-rootfs.service")
USB_ACM_UNIT = "umi-usb-acm.service"
USB_ACM_RULE = "etc/udev/rules.d/86-umi-usb-acm.rules"
ROOT_GROW_UNIT = "umi-grow-rootfs.service"
DONOR_RESIZE_GUARD = "etc/systemd/system/resize-rootfs.service.d/90-umi-layout.conf"
NATIVE_WANTS = "etc/systemd/system/multi-user.target.wants"
USB_GETTY_MASK = "etc/systemd/system/serial-getty@ttyGS0.service"
DONOR_GETTY = "serial-getty@ttyAMA0.service"
DONOR_GETTY_WANT = Path(f"etc/systemd/system/getty.target.wants/{DONOR_GETTY}")
WSD_UNIT = "etc/systemd/system/wsdd2.service"
WSD_DAEMON = "usr/sbin/wsdd2"
WSD_DROPIN = Path(f"{WSD_UNIT}.d/90-umi-donor-path.conf")
WSD_CONFIG = "[Service]\nExecStart=\nExecStart=/usr/sbin/wsdd2 -4\n"
LEGACY_USB_GETTY_RULE = "etc/udev/rules.d/99-umi-serial.rules"
CONSOLE_FILES = {
    f"usr/lib/systemd/system/{USB_ACM_UNIT}": 0o644,
    USB_ACM_RULE: 0o644,
    "usr/local/sbin/umi-usb-acm": 0o755,
    "usr/local/sbin/umi-usb-network": 0o755,
    "usr/local/sbin/umi-usb-bootlog": 0o755,
    "usr/lib/systemd/system/umi-usb-network.service": 0o644,
    "usr/lib/systemd/system/umi-usb-bootlog.service": 0o644,
    "etc/NetworkManager/conf.d/90-umi-usb-setup.conf": 0o644,
    "etc/NetworkManager/system-connections/umi-usb-setup.nmconnection": 0o600,
    "etc/udev/rules.d/80-umi-csot-backlight.rules": 0o644,
    "etc/systemd/network/10-umi-usb-setup.link": 0o644,
    "usr/local/sbin/umi-serial-console": 0o755,
    "usr/local/sbin/umi-power": 0o755,
    "etc/systemd/system/serial-getty@ttyGS0.service.d/50-umi-console.conf": 0o644,
    "etc/systemd/journald.conf.d/90-umi-boot-log.conf": 0o644,
    "etc/systemd/pstore.conf.d/90-umi-boot-log.conf": 0o644,
}
NATIVE_SUPPORT_FILES = {
    DONOR_RESIZE_GUARD: 0o644,
    "usr/local/libexec/umi-reconcile-module-loads": 0o755,
    f"usr/lib/systemd/system/{ROOT_GROW_UNIT}": 0o644,
    "usr/local/libexec/umi-grow-rootfs": 0o755,
    "etc/udev/rules.d/85-umi-bluetooth-address.rules": 0o644,
    "usr/local/libexec/umi-bluetooth-address": 0o755,
    "usr/lib/systemd/system/umi-bluetooth-address@.service": 0o644,
    "etc/udev/rules.d/90-umi-ufs-protect.rules": 0o644,
    "usr/local/libexec/umi-share-tls": 0o755,
    "usr/lib/systemd/system/umi-share-tls.service": 0o644,
}
PSTORE_LINK = Path("etc/systemd/system/sysinit.target.wants/systemd-pstore.service")
PSTORE_UNIT = "/lib/systemd/system/systemd-pstore.service"
DONOR_HOOKS = ("etc/kernel/postinst.d/10-sync-dtb", "etc/kernel/postinst.d/15-update-ukernel-ver",
               "etc/kernel/postinst.d/zz-update-grub", "etc/initramfs/post-update.d/99-uboot",
               "etc/initramfs/post-update.d/zz-update-uinitrd")
OTA_TOOL = "usr/local/sbin/umi-ota"
STAGING_MODES = {"/": 0o755, "/etc": 0o755, "/usr": 0o755, "/root": 0o700}

BLUETOOTH_ADDRESS_FILE = "etc/umi-bluetooth-address"
BLUEZ_VERSION = "5.66-1+deb12u2"
BLUEZ_DEB = f"bluez_{BLUEZ_VERSION}_arm64.deb"
BLUEZ_SHA256 = "e99de09d48321f36f87d9e0017c57b57c6e38203b17b28640094a18c1d98905d"
BLUEZ_URL = f"https://deb.debian.org/debian/pool/main/b/bluez/{BLUEZ_DEB}"
BLUEZ_FILES = ("usr/bin/btmgmt", "usr/bin/bluetoothctl", "usr/libexec/bluetooth/bluetoothd",
               "usr/share/doc/bluez/copyright", "usr/share/dbus-1/system-services/org.bluez.service")

RAID_GLIBC_VERSION = "2.41-12+deb13u5"
RAID_GLIBC_DEB = f"libc6_{RAID_GLIBC_VERSION}_arm64.deb"
RAID_GLIBC_DEB_SHA256 = "0966fc3da1a26cc57647c68b5736f791b6e7eb498173a7993f63b6c89b4ed4f5"
RAID_GLIBC_URL = f"https://deb.debian.org/debian/pool/main/g/glibc/{RAID_GLIBC_DEB}"
RAID_GLIBC_DIR = "usr/lib/umi-raid456-glibc"
RAID_GLIBC_FILES = {
    "usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1": (
        RAID_GLIBC_DIR + "/ld-linux-aarch64.so.1", 0o755,
        "8839358cf3489b3399256c8ad6daff5147e61023cc3dd584966dfb3eb1928035"),
    "usr/lib/aarch64-linux-gnu/libc.so.6": (
        RAID_GLIBC_DIR + "/libc.so.6", 0o644,
        "8ca3645e66bacafe8f1f0d3a1919ec2b1f3931ec99015beec432a88ec5a4704e"),
    "usr/share/doc/libc6/copyright": (
        "usr/share/doc/umi-raid456-glibc/copyright", 0o644,
        "f5788886720a2605a946e81d571e6c8162b09f58d2e2ceb8d36e5768fccd850d"),
}

# These are Umi adaptations of the pinned donor. Keep its enablement and
# adjust only the hardware or runtime prerequisite that was found missing.
DONOR_MODULE_REQUESTS = {
    "etc/modules": ("msr",),
    "etc/modules-load.d/trim-fullconenat-nft.conf": ("nft_fullcone",),
    "etc/modules-load.d/trim-rk_vcodec.conf": ("rga3", "rknpu", "rk_vcodec"),
    "etc/modules-load.d/trim-zfs.conf": ("zfs",),
}
SHARE_TLS = "umi-share-tls.service"
SHARE_TLS_REQUIRED = f"[Unit]\nRequires={SHARE_TLS}\nAfter={SHARE_TLS}\n"
RPC_BROKER_READY = ("Wants=rpc_broker.service\nAfter=rpc_broker.service\n[Service]\n"
                    "ExecStartPre=/usr/bin/timeout 15 /bin/sh -c "
                    "'until [ -S /run/trim_app_cgi/rpcbroker ]; do sleep 0.2; done'\n")
NATIVE_SERVICE_POLICY = {
    "etc/systemd/system/trim_init.service": (
        "/usr/trim/bin/triminit", "[Unit]\nWants=postgresql@15-main.service\nAfter=postgresql@15-main.service\n"),
    # Type=simple does not wait for the socket. These clients exit if their
    # initial connection races rpc_broker at startup.
    "etc/systemd/system/webdav.service": ("/usr/trim/bin/webdav", SHARE_TLS_REQUIRED + RPC_BROKER_READY),
    "etc/systemd/system/multiple-downloads.service": (
        "/usr/trim/bin/multiple-downloads", "[Unit]\n" + RPC_BROKER_READY),
    "etc/systemd/system/trim_tfa.service": ("/usr/trim/bin/trim_tfa", "[Unit]\n" + RPC_BROKER_READY),
    # With no running containers the vendor invokes `docker stop` without
    # arguments, making an otherwise healthy Docker shutdown fail.
    "etc/systemd/system/docker.service": (
        "/usr/bin/dockerd --log-level=error --tls=false -H unix:///var/run/docker.sock",
        "[Service]\nExecStop=\n"
        "ExecStop=/bin/sh -ec 'ids=$$(/usr/bin/docker ps --quiet); "
        "[ -z \"$$ids\" ] || exec /usr/bin/docker stop --time 3 $$ids'\n"),
    # Keep the daemon as the main PID so that Type=notify can accept READY=1.
    "etc/systemd/system/nmbd.service": (
        "/usr/sbin/nmbd -D $NMBDOPTIONS", "[Service]\nExecStart=\n"
        "ExecStart=/usr/sbin/nmbd --foreground --no-process-group $NMBDOPTIONS\n"),
    "etc/systemd/system/smbftpd.service": (
        "/usr/trim/bin/smbftpd -D", SHARE_TLS_REQUIRED + "[Service]\nType=forking\nPIDFile=/run/smbftpd.pid\n"),
    "etc/systemd/system/share_service.service": (
        "/usr/trim/bin/share_service", f"[Unit]\nWants={SHARE_TLS}\nAfter={SHARE_TLS}\n"),
    "etc/systemd/system/led-set.service": (
        "/usr/trim/bin/system_setled.sh", "[Unit]\nConditionPathExists=/boot/board.json\n"),
    "etc/systemd/system/set_gpio-init.service": (
        "/usr/trim/bin/system_setgpio.sh", "[Unit]\nConditionPathExists=/boot/board.json\n"),
    "usr/lib/systemd/system/nut-server.service": (
        "/sbin/upsd -F", "[Service]\n"
        "ExecCondition=/bin/sh -c 'case \"$${MODE:-none}\" in standalone|netserver) exit 0;; *) exit 1;; esac'\n"
        "ExecCondition=/usr/bin/grep -Eq '^[[:space:]]*[[][^]]+[]]' /etc/nut/ups.conf\n"),
    "usr/lib/systemd/system/nut-monitor.service": (
        "/sbin/upsmon -F", "[Service]\n"
        "ExecCondition=/bin/sh -c 'case \"$${MODE:-none}\" in standalone|netserver|netclient) exit 0;; *) exit 1;; esac'\n"
        "ExecCondition=/usr/bin/grep -Eiq '^[[:space:]]*MONITOR[[:space:]]+' /etc/nut/upsmon.conf\n"),
    # The donor starts this tracker with nfs-server but leaves it running
    # after rpc.nfsd closes the pipe. Propagate stop/restart and bound the
    # transient burst between the server stopping and the tracker exiting.
    "usr/lib/systemd/system/nfsdcld.service": (
        "/usr/sbin/nfsdcld", "[Unit]\nPartOf=nfs-server.service\n"
        "[Service]\nLogRateLimitIntervalSec=15s\nLogRateLimitBurst=200\n"),
    # No supported SMART devices is normal on the internal UFS. Leave the
    # scan and actionable errors enabled, including those on external disks.
    "usr/lib/systemd/system/smartmontools.service": (
        "/usr/sbin/smartd -n $smartd_opts", "[Service]\nType=exec\nExecStart=\nExecStart=/usr/sbin/smartd -n -q errors,nodev0 $smartd_opts\n"),
    "etc/systemd/system/trim_trashbind.service": (
        "/usr/trim/bin/trashbind", "[Unit]\nConditionPathIsMountPoint=/fs\n"),
    # Do not substitute another libupnp SONAME or the system libc. The
    # loader checks the real ABI before these optional vendor programs run.
    "etc/systemd/system/upnp.service": (
        "/usr/trim/bin/upnp_service", "[Service]\nExecCondition=/lib/ld-linux-aarch64.so.1 --list /usr/trim/bin/upnp_service\n"),
    # The pinned donor's RAID456 helper imports __isoc23_strtoul@GLIBC_2.38.
    # Use the matching isolated loader only for this process.
    "etc/systemd/system/trim_raid_check.service": (
        "/usr/trim/bin/check_raid456_resync_status",
        "[Unit]\nConditionPathExistsGlob=/sys/block/md*/md/level\n"
        "[Service]\nExecCondition=/bin/sh -c 'grep -qsEx \"raid[456]\" /sys/block/md*/md/level'\n"
        "ExecStart=\n"
        f"ExecStart=/{RAID_GLIBC_DIR}/ld-linux-aarch64.so.1 --inhibit-cache "
        f"--library-path /{RAID_GLIBC_DIR} /usr/trim/bin/check_raid456_resync_status\n"),
}
EXIM_TMPFILES = "etc/tmpfiles.d/90-umi-exim.conf"
# Debian exim4-base.postinst creates this directory; the donor archive omits it.
EXIM_LOG_POLICY = "d /var/log/exim4 2750 Debian-exim adm -\n"


def service_dropin(path):
    return f"etc/systemd/system/{Path(path).name}.d/90-umi-compat.conf"


def remove_donor_module_requests(root):
    for name, expected in DONOR_MODULE_REQUESTS.items():
        path = inside(root, name)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a donor module configuration file at {name}")
        lines = path.read_text().splitlines(keepends=True)
        active = tuple(line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#"))
        if active != expected:
            raise ValueError(f"Donor module configuration changed: {name}")
        # Preserve the donor's comments and the /etc/modules alias.
        replace_file(path, "".join(f"# Umi: {line}" if line.strip() in expected else line for line in lines))
        path.chmod(0o644)


def apply_native_service_policy(root):
    for path, (command, dropin) in NATIVE_SERVICE_POLICY.items():
        unit = inside(root, path)
        if (unit.is_symlink() or not unit.is_file() or
                [line for line in unit.read_text().splitlines() if line.startswith("ExecStart=")]
                != [f"ExecStart={command}"]):
            raise ValueError(f"Donor service changed; review before adapting {path}")
        if Path(path).name in {"nut-server.service", "nut-monitor.service"} and (
                "EnvironmentFile=-/etc/nut/nut.conf" not in unit.read_text().splitlines()):
            raise ValueError(f"Donor NUT environment changed: {path}")
        if unit.stat().st_mode & 0o111:
            # Replace, not chmod through a hardlinked sibling in the donor.
            replace_file(unit, unit.read_text())
            unit.chmod(0o644)
        target = inside(root, service_dropin(path))
        target.parent.mkdir(exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            stream.write(dropin)
        target.chmod(0o644)
    for path, name in (("etc/passwd", "Debian-exim"), ("etc/group", "adm")):
        if not any(line.partition(":")[0] == name for line in inside(root, path).read_text().splitlines()):
            raise ValueError(f"Donor account missing: {name}")
    tmpfiles = inside(root, EXIM_TMPFILES)
    tmpfiles.parent.mkdir(exist_ok=True)
    with tmpfiles.open("x", encoding="utf-8") as stream:
        stream.write(EXIM_LOG_POLICY)
    tmpfiles.chmod(0o644)


def inside(root, name):
    path = root / name
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"RootFS path escapes staging: {name}")
    return path


def replace_file(path, text):
    if path.exists() or path.is_symlink():
        path.unlink()  # Do not overwrite through a link or mutate a hardlinked sibling.
    path.write_text(text, encoding="utf-8")


def remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        raise ValueError(f"Unexpected special file: {path}")


def check_audio_firmware(archive, entries):
    header = entries.get(UMI_ADSP)
    if header is None or not 52 <= header.size <= 1024 * 1024:
        raise ValueError(f"Audio profile requires stock Umi firmware at {UMI_ADSP}")
    with archive.extractfile(header) as stream:
        image = stream.read()
    if image[:6] != b"\x7fELF\x01\x01":
        raise ValueError("Invalid Umi ADSP ELF32 metadata")
    table, = struct.unpack_from("<I", image, 28)
    entry_size, count = struct.unpack_from("<HH", image, 42)
    if table < 52 or entry_size != 32 or not 1 < count <= 100 or table + count * entry_size > len(image):
        raise ValueError("Invalid Umi ADSP segment table")
    segments = list(struct.iter_unpack("<8I", image[table:table + count * entry_size]))
    split = any(length and offset + length > len(image) for _, offset, _, _, length, _, _, _ in segments)
    loadable = 0
    for index, (kind, _, _, _, size, memory, flags, _) in enumerate(segments):
        if kind != 1 or (flags & (7 << 24)) == (2 << 24) or not size:
            continue
        loadable += 1
        if size > memory:
            raise ValueError(f"Invalid Umi ADSP segment size at index {index}")
        if split:
            path = f"{UMI_ADSP_PREFIX}.b{index:02}"
            if path not in entries or entries[path].size != size:
                raise ValueError(f"Missing or truncated Umi ADSP firmware segment {path}")
    if not loadable:
        raise ValueError("Umi ADSP metadata has no loadable firmware")


def install_audio_ucm(root):
    source = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/audio"
    for filename, target in AUDIO_UCM_FILES.items():
        path = inside(root, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, (source / filename).read_text())


UMI_MODEM_FW = "qcom/sdx55m"
UMI_MODEM_IMAGES = frozenset(f"{UMI_MODEM_FW}/{name}" for name in (
    "apps.mbn", "qdsp6sw.mbn", "sbl1.mbn", "aop.mbn", "tz.mbn", "acdb.mbn",
    "hyp.mbn", "mdmddr.mbn", "multi_image_qti.mbn", "multi_image.mbn",
    "xbl_cfg.elf", "apdp.mbn", "devcfg.mbn", "sec.elf",
))
UMI_MODEM_TFTP = f"{UMI_MODEM_FW}/tftp/modem_pr/"
UMI_MODEM_UNITS = ("umi-modem.service", "umi-modem-tftp.service", "umi-modem-data.service")
UMI_MODEM_LIBEXEC = "usr/libexec/umi-modem"
UMI_MODEM_EXES = ("mi10-mdm", "mi10-qmi", "tqftpserv", "umi-modem-start", "umi-modem-data", "umi-modem-data-up")
UMI_MODEM_LICENSES = {
    "qrtr/LICENSE": "usr/share/doc/umi-modem/qrtr-LICENSE",
    "tqftpserv/LICENSE": "usr/share/doc/umi-modem/tqftpserv-LICENSE",
}


def check_modem_firmware(names):
    missing = UMI_MODEM_IMAGES - names
    if missing or not all(any(name.startswith(UMI_MODEM_TFTP + subdir + "/") for name in names)
                          for subdir in ("so", "mcfg")):
        raise ValueError(f"Incomplete stock Umi SDX55M firmware or carrier configs: {sorted(missing)}")


def install_modem(root, binaries):
    source = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/modem"
    files = {}
    for filename in UMI_MODEM_EXES:
        files[f"{UMI_MODEM_LIBEXEC}/{filename}"] = (binaries if filename in UMI_MODEM_EXES[:3] else source, filename, 0o755)
    for filename in UMI_MODEM_UNITS:
        files[f"usr/lib/systemd/system/{filename}"] = (source, filename, 0o644)
    for name, dest in UMI_MODEM_LICENSES.items():
        files[dest] = (source, name, 0o644)
    hashes = {}
    for name, (directory, filename, mode) in sorted(files.items()):
        dest = inside(root, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"Unexpected existing Umi modem file: {name}")
        with dest.open("xb") as stream:
            stream.write((directory / filename).read_bytes())
        dest.chmod(mode)
        hashes[name] = digest(dest, "sha256")
    replace_file(inside(root, "etc/umi-build/modem.json"), json.dumps(hashes, indent=2) + "\n")


def install_firmware(root, filename, expected, audio=False, modem=False):
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or digest(filename, "sha256") != expected:
        raise ValueError("Firmware archive does not match the supplied SHA-256")
    with tarfile.open(filename, "r:*") as archive:
        entries = {}
        for member in archive.getmembers():
            path = Path(member.name)
            if member.isdir() and path.parts == ("qca",):
                continue
            if (path.is_absolute() or ".." in path.parts or not path.parts
                    or (path.parts[0] not in {"qcom", "ath11k"}
                        and path.as_posix() not in QCA6390_FIRMWARE)):
                raise ValueError(f"Unexpected firmware path: {member.name}")
            if member.isdir():
                continue
            if not member.isfile() or member.size == 0 or str(path) in entries:
                raise ValueError(f"Firmware inputs must be unique, nonempty regular files: {member.name}")
            entries[str(path)] = member
        if not REQUIRED_FIRMWARE <= entries.keys():
            raise ValueError(f"Firmware bundle missing {sorted(REQUIRED_FIRMWARE - entries.keys())}")
        if audio:
            check_audio_firmware(archive, entries)
        if modem:
            check_modem_firmware(entries.keys())
        manifest = {}
        firmware = inside(root, "usr/lib/firmware")
        for name, member in sorted(entries.items()):
            target = firmware / name
            if not target.parent.resolve().is_relative_to(firmware.resolve()):
                raise ValueError(f"Firmware path escapes staging: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink() or target.exists():
                target.unlink()
            with archive.extractfile(member) as payload, target.open("xb") as stream:
                shutil.copyfileobj(payload, stream)
            target.chmod(0o644)
            manifest[name] = digest(target, "sha256")
    stash = inside(root, "etc/umi-build")
    stash.mkdir(exist_ok=True)
    replace_file(stash / "firmware.json", json.dumps({"archive_sha256": expected, "files": manifest}, indent=2) + "\n")


def fix_donor_boot_services(root, system):
    want = inside(root, DONOR_GETTY_WANT.parent) / DONOR_GETTY_WANT.name
    if not want.is_symlink() or want.readlink() != Path("/lib/systemd/system/serial-getty@.service"):
        raise ValueError("Donor serial-getty enablement changed; review ttyAMA0 before porting")
    mask = system / DONOR_GETTY
    if mask.exists() or mask.is_symlink():
        raise ValueError("Unexpected donor ttyAMA0 override")
    unit = inside(root, WSD_UNIT)
    daemon = inside(root, WSD_DAEMON)
    if (not unit.is_file() or unit.is_symlink() or
            [line for line in unit.read_text().splitlines() if line.startswith("ExecStart=")]
            != ["ExecStart=/usr/trim/bin/wsdd2 -4"] or not daemon.is_file() or daemon.is_symlink()
            or not daemon.stat().st_mode & 0o111):
        raise ValueError("Donor wsdd2 service or installed executable changed; review before porting")
    dropin_dir = inside(root, WSD_DROPIN.parent)
    dropin_dir.mkdir(exist_ok=True)
    with (dropin_dir / WSD_DROPIN.name).open("x", encoding="utf-8") as stream:
        stream.write(WSD_CONFIG)
    (dropin_dir / WSD_DROPIN.name).chmod(0o644)
    want.unlink()
    mask.symlink_to("/dev/null")


def install_raid_glibc(root, archive):
    with tempfile.TemporaryDirectory(prefix="umi-raid-glibc-") as scratch:
        scratch = Path(scratch)
        if archive is None:
            archive = scratch / RAID_GLIBC_DEB
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", archive, RAID_GLIBC_URL], check=True)
        if digest(archive, "sha256") != RAID_GLIBC_DEB_SHA256:
            raise ValueError("Debian RAID456 runtime archive SHA-256 mismatch")
        extracted = scratch / "data"
        subprocess.run(["dpkg-deb", "--extract", archive, extracted], check=True)
        for member, (name, mode, sha256) in RAID_GLIBC_FILES.items():
            source = extracted / member
            if source.is_symlink() or not source.is_file() or digest(source, "sha256") != sha256:
                raise ValueError(f"Debian RAID456 runtime member mismatch: {member}")
            target = inside(root, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as payload, target.open("xb") as stream:
                shutil.copyfileobj(payload, stream)
            target.chmod(mode)


def install_bluez(root, archive):
    # Install through the donor's dpkg, so maintainer scripts, conffiles and
    # package metadata agree and the target's package manager can update it.
    # A native ARM64 host or registered qemu-aarch64 binfmt is required.
    tmpdir = inside(root, "tmp")
    no_start = inside(root, "usr/sbin") / "policy-rc.d"
    devnull = inside(root, "dev") / "null"
    if any(path.exists() or path.is_symlink() for path in (no_start, devnull)):
        raise ValueError("Unexpected daemon start policy or /dev/null in donor staging")
    with tempfile.TemporaryDirectory(prefix="umi-bluez-", dir=tmpdir) as tmp:
        deb = Path(tmp) / BLUEZ_DEB
        if archive is None:
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                            "--max-time", "120", "--output", deb, BLUEZ_URL], check=True)
        else:
            shutil.copyfile(archive, deb)
        if digest(deb, "sha256") != BLUEZ_SHA256:
            raise ValueError("Debian BlueZ ARM64 archive SHA-256 mismatch")
        try:
            os.mknod(devnull, stat.S_IFCHR | 0o666, os.makedev(1, 3))
            devnull.chmod(0o666)
            with no_start.open("x", encoding="ascii") as policy:
                policy.write("#!/bin/sh\nexit 101\n")
            no_start.chmod(0o755)
            command = ["chroot", root]
            subprocess.run([*command, "/usr/bin/dpkg", "-i", "/" + str(deb.relative_to(root))], check=True)
            status = subprocess.check_output([*command, "/usr/bin/dpkg-query", "-W",
                                              "-f=${Status}\t${Version}", "bluez"], text=True)
            if status != f"install ok installed\t{BLUEZ_VERSION}":
                raise ValueError("BlueZ installation was not fully configured")
        finally:
            no_start.unlink(missing_ok=True)
            devnull.unlink(missing_ok=True)
    return {"deb": BLUEZ_DEB, "sha256": BLUEZ_SHA256, "version": BLUEZ_VERSION,
            "source": f"https://sources.debian.org/src/bluez/{BLUEZ_VERSION}/",
            "files": {name: digest(inside(root, name), "sha256") for name in BLUEZ_FILES}}


def prepare(root, report, firmware, firmware_sha256, uuid, raid_glibc=None, bluez_deb=None, audio=False, modem_bin=None):
    address = inside(root, BLUETOOTH_ADDRESS_FILE)
    if address.is_symlink() or address.exists():
        raise ValueError("Device-specific Bluetooth address file is present in the staging image")
    layout = json.loads((report / "partitions.json").read_text())
    info = json.loads((report / "image-info.json").read_text())
    part = next(part for part in layout["partitions"] if part["number"] == info["root_partition"])
    if (info["expected_sha256_checked"] is not True or part["filesystem"] != "btrfs"
            or part["default_subvolume"] != 5 or part["subvolumes"] or info["root_subvolume"] != 5):
        raise ValueError("Donor Btrfs layout not reviewed; preserve or review subvolumes before porting")
    fstab = inside(root, "etc/fstab")
    original = fstab.read_text()
    mounts = [line.split() for line in original.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if [entry[:3] for entry in mounts] != [
        ["/dev/mmcblk0p2", "/", "btrfs"], ["/dev/mmcblk0p1", "/boot", "ext4"], ["tmpfs", "/tmp", "tmpfs"]
    ] or any(len(entry) != 6 or "subvol" in entry[3] for entry in mounts):
        raise ValueError("Donor fstab changed; review the layout rather than guessing")
    mode_changes = {}
    for relative, mode in STAGING_MODES.items():
        path = inside(root, relative.lstrip("/"))
        if path.is_dir() and not path.is_symlink():
            original_mode = stat.S_IMODE(path.stat().st_mode)
            if original_mode != mode:
                path.chmod(mode)
                mode_changes[relative] = [oct(original_mode), oct(mode)]
    replace_file(fstab, FSTAB.format(uuid=uuid))
    modules = inside(root, "lib/modules")
    for child in modules.iterdir():
        remove_path(child)
    for child in inside(root, "boot").iterdir():
        remove_path(child)
    for top in ("vmlinuz", "vmlinuz.old", "initrd.img", "initrd.img.old"):
        remove_path(root / top)
    disabled_hooks = []
    for name in DONOR_HOOKS:
        hook = inside(root, name)
        if hook.is_file() and not hook.is_symlink():
            hook.chmod(stat.S_IMODE(hook.stat().st_mode) & ~0o111)
            disabled_hooks.append(name)
        elif hook.exists() or hook.is_symlink():
            raise ValueError(f"Unexpected kernel hook type: {name}")
    for child in inside(root, "usr/src").glob("linux-headers-*"):
        remove_path(child)
    config = inside(root, "etc/initramfs-tools/update-initramfs.conf")
    if config.is_file():
        new, changed = re.subn(r"^update_initramfs=.*$", "update_initramfs=no", config.read_text(), flags=re.M)
        if changed != 1:
            raise ValueError("Donor update-initramfs policy changed")
        replace_file(config, new)
    system = inside(root, "etc/systemd/system")
    for unit in UPDATE_MASKS:
        path = system / unit
        if path.exists() or path.is_symlink():
            path.unlink()
        path.symlink_to("/dev/null")
    fix_donor_boot_services(root, system)
    apply_native_service_policy(root)
    remove_donor_module_requests(root)
    for name, mode in (CONSOLE_FILES | NATIVE_SUPPORT_FILES).items():
        path = inside(root, name)
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Umi board file is missing from the board overlay: {name}")
        path.chmod(mode)
    ota_tool = inside(root, Path(OTA_TOOL).parent) / "umi-ota"
    replace_file(ota_tool, Path(__file__).with_name("umi-ota.py").read_text(encoding="utf-8"))
    ota_tool.chmod(0o755)
    for name in ("usr/sbin/dnsmasq", "usr/sbin/NetworkManager", "usr/bin/nmcli"):
        dependency = inside(root, name)
        if not dependency.is_file() or not dependency.stat().st_mode & 0o111:
            raise ValueError(f"Missing native USB setup dependency: {name}")
    # The board overlay's enrolment getty is for the legacy Debian image only.
    # Drop its udev trigger and mask only this tty, not other consoles.
    rule = Path(LEGACY_USB_GETTY_RULE)
    (inside(root, rule.parent) / rule.name).unlink(missing_ok=True)
    getty_path = Path(USB_GETTY_MASK)
    getty = inside(root, getty_path.parent) / getty_path.name
    if getty.is_symlink() and getty.readlink() == Path("/dev/null"):
        pass
    elif getty.exists() or getty.is_symlink():
        raise ValueError("Unexpected pre-existing Umi USB getty instance")
    else:
        getty.symlink_to("/dev/null")
    pstore_link = inside(root, PSTORE_LINK.parent) / PSTORE_LINK.name
    if not pstore_link.is_symlink() or pstore_link.readlink() != Path(PSTORE_UNIT):
        raise ValueError("The pinned donor must enable systemd-pstore")
    wants = inside(root, NATIVE_WANTS)
    wants.mkdir(exist_ok=True)
    # The USB gadget is activated by udev when the controller enters device mode.
    for unit in (USB_ACM_UNIT, ROOT_GROW_UNIT):
        link = wants / unit
        if link.exists() or link.is_symlink():
            raise ValueError(f"Unexpected pre-existing Umi enablement: {unit}")
    (wants / ROOT_GROW_UNIT).symlink_to(f"/usr/lib/systemd/system/{ROOT_GROW_UNIT}")
    # Pin out donor kernel packages without rewriting dpkg's installed metadata.
    held = sorted({line.split("\t", 1)[0] for line in (report / "packages.txt").read_text().splitlines()
                   if line.startswith(("linux-image-", "linux-headers-", "linux-modules-"))})
    if not held:
        raise ValueError("No donor kernel packages found to hold")
    preferences = inside(root, "etc/apt/preferences.d")
    preferences.mkdir(exist_ok=True)
    replace_file(preferences / "99-umi-no-donor-kernel", f"Package: {' '.join(held)}\nPin: version *\nPin-Priority: -1\n")
    for name in ("usr/bin/openssl", "usr/bin/python3", "usr/bin/findmnt", "usr/bin/btrfs", "usr/sbin/blockdev"):
        path = inside(root, name)
        if not path.is_file() or not path.stat().st_mode & 0o111:
            raise ValueError(f"Missing executable Umi userspace dependency: {name}")
    install_firmware(root, firmware, firmware_sha256, audio, modem_bin is not None)
    if modem_bin is not None:
        install_modem(root, modem_bin)
    if audio:
        install_audio_ucm(root)
    install_raid_glibc(root, raid_glibc)
    bluez = install_bluez(root, bluez_deb)
    policy = {"root_uuid": uuid, "removed_donor_module_versions": info["rootfs"]["kernel_module_versions"],
              "original_fstab": original, "corrected_modes": mode_changes,
              "disabled_donor_module_requests": DONOR_MODULE_REQUESTS,
              "masked_units": (*UPDATE_MASKS, DONOR_GETTY), "disabled_donor_hooks": disabled_hooks,
              "donor_wsdd2_exec": f"/{WSD_DAEMON} -4", "apt_pinned_packages": held,
              "raid_glibc": {"deb": RAID_GLIBC_DEB, "sha256": RAID_GLIBC_DEB_SHA256,
                             "source": f"https://sources.debian.org/src/glibc/{RAID_GLIBC_VERSION}/"},
              "bluez": bluez,
              "ota": "native OTA kernel activation is unverified; review the Umi OTA acceptance record"}
    replace_file(inside(root, "etc/umi-build") / "rootfs-policy.json", json.dumps(policy, indent=2) + "\n")


def verify(image, kernel, uuid):
    release = (kernel / "include/config/kernel.release").read_text().strip()
    local_build = kernel / "local-build.json"
    profile = json.loads(local_build.read_text())["profile"] if local_build.is_file() else None
    modem = profile == "csot-90-touch-audio-lte"
    audio = modem or profile in {"csot-90-audio", "csot-90-touch-audio"}
    with tempfile.TemporaryDirectory(prefix="umi-module-audit-") as scratch:
        archive_path = Path(scratch) / "modules.tar"
        root = Path(scratch) / "modules"
        with open_disk(image) as (guest, _):
            disk, = guest.list_devices()
            part = {"filesystem": "btrfs", "device": disk}
            if guest.blkid(disk).get("UUID") != uuid:
                raise ValueError("RootFS filesystem UUID mismatch")
            with mounted(guest, part):
                if guest.btrfs_subvolume_get_default("/") != 5 or guest.btrfs_subvolume_list("/"):
                    raise ValueError("Unexpected target Btrfs subvolume layout")
                address = f"/{BLUETOOTH_ADDRESS_FILE}"
                if guest.is_symlink(address) or guest.exists(address):
                    raise ValueError("Device-specific Bluetooth address file is present in the output image")
                policy = json.loads(guest.cat("/etc/umi-build/rootfs-policy.json"))
                if policy.get("root_uuid") != uuid:
                    raise ValueError("RootFS policy UUID does not match the image")
                bluez = policy.get("bluez", {})
                hashes = bluez.get("files", {})
                if (bluez.get("sha256") != BLUEZ_SHA256 or bluez.get("version") != BLUEZ_VERSION
                        or hashes.keys() != set(BLUEZ_FILES) or any(
                            guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != sha
                            for name, sha in hashes.items())):
                    raise ValueError("BlueZ runtime or copyright bytes mismatch")
                if guest.readlink("/etc/systemd/system/bluetooth.target.wants/bluetooth.service") not in {
                    "/lib/systemd/system/bluetooth.service", "/usr/lib/systemd/system/bluetooth.service"
                }:
                    raise ValueError("BlueZ service not enabled")
                firmware = json.loads(guest.cat("/etc/umi-build/firmware.json"))["files"]
                if not REQUIRED_FIRMWARE <= firmware.keys():
                    raise ValueError("Incomplete on-image firmware manifest")
                if modem:
                    check_modem_firmware(firmware.keys())
                    hashes = json.loads(guest.cat("/etc/umi-build/modem.json"))
                    expected_paths = {f"{UMI_MODEM_LIBEXEC}/{name}" for name in UMI_MODEM_EXES} | {
                        f"usr/lib/systemd/system/{unit}" for unit in UMI_MODEM_UNITS
                    } | set(UMI_MODEM_LICENSES.values())
                    if hashes.keys() != expected_paths or any(
                            guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != sha
                            for name, sha in hashes.items()):
                        raise ValueError("Umi LTE runtime bytes mismatch")
                    print("Verified Umi LTE runtime configuration and binaries")
                if audio:
                    if UMI_ADSP not in firmware:
                        raise ValueError("Missing on-image stock Umi ADSP firmware")
                    ucm_dir = Path(__file__).resolve().parents[3] / "devices/xiaomi/umi/userspace/audio"
                    for filename, name in AUDIO_UCM_FILES.items():
                        expected = hashlib.sha256((ucm_dir / filename).read_text().encode("utf-8")).hexdigest()
                        if guest.is_symlink(f"/{name}") or guest.checksum("sha256", f"/{name}") != expected:
                            raise ValueError(f"On-image audio configuration mismatch: {name}")
                    print("Verified Umi ALSA UCM configuration")
                for name, sha256 in sorted(firmware.items()):
                    path = f"/usr/lib/firmware/{name}"
                    if guest.is_symlink(path) or guest.checksum("sha256", path) != sha256:
                        raise ValueError(f"On-image firmware bytes mismatch: {name}")
                    print(f"{sha256}  {path}")
                info, _, _, modules = inventory(guest)
                if (modules != [release] or guest.ls("/lib/modules") != [release] or guest.ls("/boot")
                        or info["fstab"] != FSTAB.format(uuid=uuid)):
                    raise ValueError("Wrong RootFS modules, fstab or stale boot files")
                for path in DONOR_MODULE_REQUESTS:
                    if any(line.strip() and not line.lstrip().startswith("#")
                           for line in guest.cat(f"/{path}").splitlines()):
                        raise ValueError(f"Unresolved donor module load requests: {path}")
                for path, mode in STAGING_MODES.items():
                    if (guest.statns(path)["st_mode"] & 0o7777) != mode:
                        raise ValueError(f"RootFS directory mode mismatch: {path}")
                for name in DONOR_HOOKS:
                    if guest.is_file(f"/{name}") and (guest.statns(f"/{name}")["st_mode"] & 0o111):
                        raise ValueError(f"Incompatible donor boot hook is still executable: {name}")
                for unit in (*UPDATE_MASKS, DONOR_GETTY):
                    if guest.readlink(f"/etc/systemd/system/{unit}") != "/dev/null":
                        raise ValueError(f"Update mask lost: {unit}")
                if "ConditionPathExists=!/etc/umi-build/rootfs-policy.json" not in guest.cat(
                        f"/{DONOR_RESIZE_GUARD}").splitlines():
                    raise ValueError("Umi resize policy is missing its native layout guard")
                usb_want = f"/{NATIVE_WANTS}/{USB_ACM_UNIT}"
                if guest.is_symlink(usb_want) or guest.exists(usb_want):
                    raise ValueError("Umi USB gadget must be started by the UDC event")
                if guest.readlink(f"/{NATIVE_WANTS}/{ROOT_GROW_UNIT}") != f"/usr/lib/systemd/system/{ROOT_GROW_UNIT}":
                    raise ValueError(f"Umi service is not enabled: {ROOT_GROW_UNIT}")
                if guest.readlink(f"/{PSTORE_LINK}") != PSTORE_UNIT or not guest.is_file(PSTORE_UNIT):
                    raise ValueError("systemd-pstore service is not enabled")
                if (guest.readlink(f"/{USB_GETTY_MASK}") != "/dev/null"
                        or guest.exists(f"/{LEGACY_USB_GETTY_RULE}")
                        or not guest.is_file("/usr/sbin/dnsmasq")
                        or not guest.statns("/usr/sbin/dnsmasq")["st_mode"] & 0o111):
                    raise ValueError("Umi read-only USB setup or DHCP dependency is missing")
                if (guest.is_symlink(f"/{DONOR_GETTY_WANT}") or guest.exists(f"/{DONOR_GETTY_WANT}")
                        or guest.cat(f"/{WSD_DROPIN}") != WSD_CONFIG or not guest.is_file(f"/{WSD_DAEMON}")
                        or not guest.statns(f"/{WSD_DAEMON}")["st_mode"] & 0o111):
                    raise ValueError("Donor getty or wsdd2 correction was not preserved")
                for path, (_, contents) in NATIVE_SERVICE_POLICY.items():
                    dropin = f"/{service_dropin(path)}"
                    if (guest.is_symlink(dropin) or guest.cat(dropin) != contents
                            or guest.statns(dropin)["st_mode"] & 0o7777 != 0o644
                            or guest.statns(f"/{path}")["st_mode"] & 0o111):
                        raise ValueError(f"Umi service compatibility policy missing: {path}")
                if (guest.is_symlink(f"/{EXIM_TMPFILES}") or guest.cat(f"/{EXIM_TMPFILES}") != EXIM_LOG_POLICY
                        or guest.statns(f"/{EXIM_TMPFILES}")["st_mode"] & 0o7777 != 0o644):
                    raise ValueError("Exim log directory policy was not preserved")
                for name, mode, sha256 in RAID_GLIBC_FILES.values():
                    path = f"/{name}"
                    if (guest.is_symlink(path) or not guest.is_file(path)
                            or guest.statns(path)["st_mode"] & 0o7777 != mode
                            or guest.checksum("sha256", path) != sha256):
                        raise ValueError(f"RAID456 compatibility runtime mismatch: {name}")
                for name, mode in (CONSOLE_FILES | NATIVE_SUPPORT_FILES | {OTA_TOOL: 0o755}).items():
                    if (guest.is_symlink(f"/{name}") or not guest.is_file(f"/{name}")
                            or (guest.statns(f"/{name}")["st_mode"] & 0o7777) != mode):
                        raise ValueError(f"Umi overlay file missing or wrong mode: {name}")
                policy = json.loads(guest.cat("/etc/umi-build/rootfs-policy.json"))
                if policy.get("root_uuid") != uuid:
                    raise ValueError("RootFS policy UUID does not match the image")
                firmware = json.loads(guest.cat("/etc/umi-build/firmware.json"))
                if not REQUIRED_FIRMWARE <= firmware["files"].keys() or any(
                    guest.checksum("sha256", f"/usr/lib/firmware/{name}") != sha
                    for name, sha in firmware["files"].items()
                ):
                    raise ValueError("RootFS firmware mismatch")
                guest.tar_out(f"/lib/modules/{release}", str(archive_path))
        with tarfile.open(archive_path) as archive:
            archive.extractall(root, filter="data")
        count = 0
        for file in root.rglob("*.ko*"):
            if not re.search(r"\.ko(?:\.(?:gz|xz|zst))?$", file.name):
                continue
            magic = subprocess.check_output(["modinfo", "-F", "vermagic", file], text=True).split()
            reference = kernel / "lib/modules" / release / file.relative_to(root)
            if not magic or magic[0] != release or digest(file, "sha256") != digest(reference, "sha256"):
                raise ValueError(f"Module vermagic or bytes mismatch: {file.name}")
            count += 1
        original = [file for file in (kernel / "lib/modules" / release).rglob("*.ko*")
                    if re.search(r"\.ko(?:\.(?:gz|xz|zst))?$", file.name)]
        if not count or count != len(original) or not (root / "modules.dep").is_file():
            raise ValueError("Incomplete RootFS module tree")
        print(f"Verified {count} on-image modules and vermagic for {release}; Btrfs UUID {uuid}, default id 5")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    stage = commands.add_parser("prepare")
    for name in ("root", "report", "firmware"):
        stage.add_argument(name, type=Path)
    stage.add_argument("firmware_sha256")
    stage.add_argument("uuid")
    stage.add_argument("--raid-glibc", type=Path, help="use a cached copy of the pinned Debian ARM64 archive")
    stage.add_argument("--bluez-deb", type=Path, help="use a cached copy of the pinned BlueZ ARM64 archive")
    stage.add_argument("--audio", action="store_true", help="install ALSA UCM for the local Umi audio profile")
    stage.add_argument("--modem-bin", type=Path, help="install the LTE userspace from a local ARM64 build")
    check = commands.add_parser("verify")
    check.add_argument("image", type=Path)
    check.add_argument("kernel", type=Path)
    check.add_argument("uuid")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", args.uuid):
        parser.error("expected a lowercase UUID")
    try:
        if args.command == "prepare":
            root = args.root.resolve(strict=True)
            if root == Path("/"):
                raise ValueError("use a dedicated staging directory")
            prepare(root, args.report, args.firmware, args.firmware_sha256, args.uuid,
                    args.raid_glibc, args.bluez_deb, args.audio, args.modem_bin)
        else:
            verify(args.image, args.kernel, args.uuid)
    except (OSError, KeyError, ValueError, RuntimeError, StopIteration, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"Native fnOS RootFS: {error}\n")
