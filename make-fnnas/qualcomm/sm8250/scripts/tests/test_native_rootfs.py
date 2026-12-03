"""Offline Umi staging policy tests (not a physical boot test)."""
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import sys
import tarfile
import runpy
import tempfile
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("native_rootfs", scripts / "native-rootfs.py")
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
overlay = scripts.parents[2] / "fnnas-files/different-files/xiaomi-umi/rootfs"
reconcile = runpy.run_path(str(overlay / "usr/local/libexec/umi-reconcile-module-loads"))


class NativeRootfsTests(unittest.TestCase):
    def test_prepare_rejects_device_bluetooth_address_file_or_dangling_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            address = root / native.BLUETOOTH_ADDRESS_FILE
            address.parent.mkdir()
            address.touch(mode=0o600)
            for link in (False, True):
                with self.subTest(link=link):
                    if link:
                        address.unlink()
                        address.symlink_to("missing")
                    with self.assertRaisesRegex(ValueError, "Bluetooth address file.*staging image"):
                        native.prepare(root, root, None, "", "")

    def test_bluez_archive_digest_fails_before_staging_or_running_package(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            root = work / "staging"
            for entry in ("tmp", "dev", "usr/sbin"):
                (root / entry).mkdir(parents=True, exist_ok=True)
            archive = work / "bad-bluez.deb"
            archive.write_bytes(b"not the pinned Debian package")
            with patch.object(native.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "BlueZ ARM64 archive SHA-256 mismatch"):
                    native.install_bluez(root, archive)
            run.assert_not_called()
            for entry in ("tmp", "dev", "usr/sbin"):
                self.assertEqual(list((root / entry).iterdir()), [])

    def test_prepare_preserves_vendor_userspace_and_drops_donor_mounts(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            root = work / "staging"
            for name in ("etc/systemd/system", "etc/initramfs-tools", "etc/apt", "usr/lib/systemd/system",
                         "usr/lib/modules/old",
                         "usr/trim", "usr/src/linux-headers-old", "boot/extlinux", "root", "etc/kernel/postinst.d"):
                (root / name).mkdir(parents=True)
            for name in (native.CONSOLE_FILES | native.NATIVE_SUPPORT_FILES):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((overlay / name).read_bytes())
            legacy_rule = root / native.LEGACY_USB_GETTY_RULE
            legacy_rule.parent.mkdir(parents=True, exist_ok=True)
            legacy_rule.write_bytes((overlay / native.LEGACY_USB_GETTY_RULE).read_bytes())
            for tool in ("usr/sbin/dnsmasq", "usr/sbin/NetworkManager", "usr/bin/nmcli"):
                executable = root / tool
                executable.parent.mkdir(parents=True, exist_ok=True)
                executable.touch(mode=0o755)
            donor_getty_want = root / native.DONOR_GETTY_WANT
            donor_getty_want.parent.mkdir(parents=True, exist_ok=True)
            donor_getty_want.symlink_to("/lib/systemd/system/serial-getty@.service")
            for path, (command, _) in native.NATIVE_SERVICE_POLICY.items():
                unit = root / path
                unit.write_text(f"[Service]\nExecStart={command}\nEnvironmentFile=-/etc/nut/nut.conf\n")
                unit.chmod(0o755)
            for name, modules in native.DONOR_MODULE_REQUESTS.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# donor\n" + "\n".join(modules) + "\n")
            zram = root / "etc/modules-load.d/20-zram-generator.conf"
            zram.write_text("zram\n")
            (root / "etc/modules-load.d/modules.conf").symlink_to("../modules")
            (root / "etc/passwd").write_text("Debian-exim:x:106:117::/var/spool/exim4:/usr/sbin/nologin\n")
            (root / "etc/group").write_text("adm:x:4:\n")
            wsdd2 = root / native.WSD_DAEMON
            wsdd2.touch(mode=0o755)
            (root / native.WSD_UNIT).write_text("[Service]\nExecStart=/usr/trim/bin/wsdd2 -4\n")
            pstore_link = root / native.PSTORE_LINK
            pstore_link.parent.mkdir()
            pstore_link.symlink_to("/lib/systemd/system/systemd-pstore.service")
            hook = root / "etc/kernel/postinst.d/10-sync-dtb"
            hook.touch(mode=0o755)
            (root / "root").chmod(0o777)
            (root / "lib").symlink_to("usr/lib", target_is_directory=True)
            (root / "etc/fstab").write_text("/dev/mmcblk0p2 / btrfs defaults 0 1\n"
                                          "/dev/mmcblk0p1 /boot ext4 defaults 0 2\n"
                                          "tmpfs /tmp tmpfs defaults,nosuid 0 0\n")
            (root / "etc/initramfs-tools/update-initramfs.conf").write_text("update_initramfs=yes\n")
            (work / "partitions.json").write_text(json.dumps({"partitions": [
                {"number": 2, "filesystem": "btrfs", "default_subvolume": 5, "subvolumes": []}]}))
            (work / "image-info.json").write_text(json.dumps({"root_partition": 2, "root_subvolume": 5,
                "expected_sha256_checked": True, "rootfs": {"kernel_module_versions": ["old"]}}))
            (work / "packages.txt").write_text("linux-image-old\t1\tarm64\ntrim\t1\tall\n")
            firmware = work / "firmware.tar"
            with tarfile.open(firmware, "w") as archive:
                for path in sorted(native.REQUIRED_FIRMWARE | native.QCA6390_FIRMWARE):
                    member = tarfile.TarInfo(path)
                    member.size = 3
                    archive.addfile(member, io.BytesIO(b"abc"))
            uuid = "00000000-0000-4000-8000-000000000000"
            for name in ("usr/bin/openssl", "usr/bin/python3", "usr/bin/findmnt", "usr/bin/btrfs", "usr/sbin/blockdev"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                path.chmod(0o755)
            with patch.object(native, "install_bluez", return_value={}), patch.object(native, "install_raid_glibc") as glibc:
                native.prepare(root, work, firmware, native.digest(firmware, "sha256"), uuid)
            glibc.assert_called_once_with(root, None)
            ota_tool = root / native.OTA_TOOL
            self.assertEqual(ota_tool.stat().st_mode & 0o777, 0o755)
            self.assertEqual(ota_tool.read_bytes(), (scripts / "umi-ota.py").read_bytes())
            self.assertEqual((root / "etc/fstab").read_text(), native.FSTAB.format(uuid=uuid))
            self.assertTrue((root / "usr/trim").is_dir())
            self.assertEqual(hook.stat().st_mode & 0o111, 0)
            self.assertEqual((root / "root").stat().st_mode & 0o777, 0o700)
            self.assertFalse(list((root / "usr/lib/modules").iterdir()))
            self.assertFalse(list((root / "boot").iterdir()))
            self.assertEqual((root / "etc/systemd/system/resize-rootfs.service").readlink(), Path("/dev/null"))
            self.assertIn("ConditionPathExists=!/etc/umi-build/rootfs-policy.json",
                          (root / native.DONOR_RESIZE_GUARD).read_text().splitlines())
            self.assertFalse((root / native.NATIVE_WANTS / native.USB_ACM_UNIT).is_symlink())
            self.assertTrue((root / native.USB_ACM_RULE).is_file())
            usb_unit = (root / "usr/lib/systemd/system/umi-usb-acm.service").read_text()
            self.assertIn("BindsTo=sys-class-udc-a600000.usb.device", usb_unit)
            self.assertIn("After=systemd-modules-load.service sys-kernel-config.mount "
                          "sys-class-udc-a600000.usb.device", usb_unit)
            usb_rule = (root / native.USB_ACM_RULE).read_text()
            self.assertIn('ENV{SYSTEMD_ALIAS}+="/sys/class/udc/a600000.usb"', usb_rule)
            self.assertIn('ENV{SYSTEMD_WANTS}+="umi-usb-acm.service"', usb_rule)
            self.assertEqual((root / native.NATIVE_WANTS / native.ROOT_GROW_UNIT).readlink(),
                             Path(f"/usr/lib/systemd/system/{native.ROOT_GROW_UNIT}"))
            self.assertEqual((root / native.USB_GETTY_MASK).readlink(), Path("/dev/null"))
            self.assertFalse(legacy_rule.exists())
            self.assertFalse(donor_getty_want.is_symlink())
            self.assertEqual((root / "etc/systemd/system" / native.DONOR_GETTY).readlink(), Path("/dev/null"))
            self.assertEqual((root / native.WSD_DROPIN).read_text(), native.WSD_CONFIG)
            for path, (command, dropin) in native.NATIVE_SERVICE_POLICY.items():
                unit = root / path
                self.assertIn(f"ExecStart={command}\n", unit.read_text())
                self.assertEqual(unit.stat().st_mode & 0o111, 0)
                self.assertEqual((root / native.service_dropin(path)).read_text(), dropin)
            ftp = root / native.service_dropin("etc/systemd/system/smbftpd.service")
            self.assertIn("[Service]\nType=forking\nPIDFile=/run/smbftpd.pid\n", ftp.read_text())
            nfs_tracker = root / native.service_dropin("usr/lib/systemd/system/nfsdcld.service")
            self.assertIn("[Unit]\nPartOf=nfs-server.service\n", nfs_tracker.read_text())
            self.assertIn("LogRateLimitBurst=200\n", nfs_tracker.read_text())
            self.assertEqual((root / native.EXIM_TMPFILES).read_text(), native.EXIM_LOG_POLICY)
            self.assertEqual(zram.read_text(), "zram\n")
            self.assertEqual((root / "etc/modules-load.d/modules.conf").readlink(), Path("../modules"))
            for name, modules in native.DONOR_MODULE_REQUESTS.items():
                self.assertEqual((root / name).read_text(), "# donor\n" + "".join(f"# Umi: {m}\n" for m in modules))
            self.assertIn("ExecStart=/usr/trim/bin/wsdd2 -4", (root / native.WSD_UNIT).read_text())
            self.assertFalse((root / "etc/systemd/system/serial-getty@.service").is_symlink())
            for name, mode in (native.CONSOLE_FILES | native.NATIVE_SUPPORT_FILES).items():
                self.assertEqual((root / name).stat().st_mode & 0o777, mode)
            self.assertEqual((root / "usr/local/sbin/umi-serial-console").stat().st_mode & 0o777, 0o755)
            self.assertEqual((root / "usr/local/sbin/umi-power").stat().st_mode & 0o777, 0o755)
            self.assertIn("Storage=persistent", (root / "etc/systemd/journald.conf.d/90-umi-boot-log.conf").read_text())
            self.assertEqual(pstore_link.readlink(), Path("/lib/systemd/system/systemd-pstore.service"))
            self.assertEqual((root / "etc/initramfs-tools/update-initramfs.conf").read_text(), "update_initramfs=no\n")
            self.assertTrue((root / "usr/lib/firmware/qcom/sm8250/a650_zap.mbn").is_file())

    @unittest.skipUnless(os.geteuid() == 0, "module policy checks root-owned files")
    def test_post_ota_reconciliation_preserves_unknown_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modules = root / "etc/modules"
            rockchip = root / "etc/modules-load.d/trim-rk_vcodec.conf"
            rockchip.parent.mkdir(parents=True)
            modules.write_bytes(b"# vendor\nmsr\n")
            rockchip.write_bytes(b"rga3\nrknpu\nrk_vcodec\nnew_driver\n")
            with self.assertRaisesRegex(ValueError, "requests changed"):
                reconcile["plan"](root, native.DONOR_MODULE_REQUESTS)
            self.assertEqual(modules.read_bytes(), b"# vendor\nmsr\n")
            rockchip.write_bytes(b"rga3\nrknpu\nrk_vcodec\n")
            changes = reconcile["plan"](root, native.DONOR_MODULE_REQUESTS)
            self.assertEqual(set(changes), {modules, rockchip})
            self.assertEqual(modules.read_bytes(), b"# vendor\nmsr\n")
            for path, change in changes.items():
                reconcile["replace"](path, *change)
            self.assertEqual(modules.read_bytes(), b"# vendor\n# Umi: msr\n")
            self.assertEqual(rockchip.read_bytes(), b"# Umi: rga3\n# Umi: rknpu\n# Umi: rk_vcodec\n")
            self.assertEqual(reconcile["plan"](root, native.DONOR_MODULE_REQUESTS), {})

    def test_qca6390_firmware_must_be_complete_and_cannot_include_other_chips(self):
        for paths, error in (
            (native.REQUIRED_FIRMWARE - {"qca/htnv20.bin"}, "Firmware bundle missing"),
            (native.REQUIRED_FIRMWARE - {native.VENUS_FIRMWARE}, "Firmware bundle missing"),
            (native.REQUIRED_FIRMWARE | {"qca/hpbtfw21.tlv"}, "Unexpected firmware path"),
        ):
            with self.subTest(paths=paths), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                firmware = root / "firmware.tar"
                with tarfile.open(firmware, "w") as archive:
                    for path in sorted(paths):
                        member = tarfile.TarInfo(path)
                        member.size = 3
                        archive.addfile(member, io.BytesIO(b"abc"))
                with self.assertRaisesRegex(ValueError, error):
                    native.install_firmware(root, firmware, native.digest(firmware, "sha256"))

    def test_audio_firmware_requires_stock_mdt_and_complete_split_segments(self):
        header = bytearray(52 + 2 * 32)
        header[:6] = b"\x7fELF\x01\x01"
        struct.pack_into("<I", header, 28, 52)
        struct.pack_into("<HH", header, 42, 32, 2)
        struct.pack_into("<8I", header, 52 + 32, 1, 4096, 0, 0, 8, 16, 0, 0)
        blob = {path: b"base" for path in native.REQUIRED_FIRMWARE}
        for mdt, segment, error in (
            (None, None, "requires stock Umi firmware"),
            (b"bad!" * 20, None, "Invalid Umi ADSP ELF32"),
            (header, None, "Missing or truncated"),
            (header, b"1234", "Missing or truncated"),
            (header, b"12345678", None),
        ):
            with self.subTest(error=error, segment=segment), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "etc").mkdir()
                archive_path = root / "firmware.tar"
                assets = dict(blob)
                if mdt:
                    assets[native.UMI_ADSP] = mdt
                if segment:
                    assets[native.UMI_ADSP_PREFIX + ".b01"] = segment
                with tarfile.open(archive_path, "w") as archive:
                    for path, data in assets.items():
                        member = tarfile.TarInfo(path)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
                sha256 = native.digest(archive_path, "sha256")
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        native.install_firmware(root, archive_path, sha256, audio=True)
                    self.assertFalse((root / "usr/lib/firmware").exists())
                else:
                    native.install_firmware(root, archive_path, sha256, audio=True)
                    self.assertEqual((root / "usr/lib/firmware" / native.UMI_ADSP).read_bytes(), header)

    def test_untrusted_firmware_member_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            firmware = root / "bad.tar"
            with tarfile.open(firmware, "w") as archive:
                member = tarfile.TarInfo("qcom/../../outside")
                member.size = 3
                archive.addfile(member, io.BytesIO(b"bad"))
            with self.assertRaisesRegex(ValueError, "Unexpected firmware path"):
                native.install_firmware(root, firmware, native.digest(firmware, "sha256"))
