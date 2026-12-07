# SPDX-License-Identifier: GPL-2.0-only
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("umi_ota", Path(__file__).parents[1] / "umi-ota.py")
ota = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ota)


class UmiOtaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.boot = self.root / "boot-old.img"
        self.boot.write_bytes(b"actual boot partition")
        partition_sizes = patch.dict(ota.PARTITION_SIZES, boot=self.boot.stat().st_size)
        partition_sizes.start()
        self.addCleanup(partition_sizes.stop)
        self.inputs = self.root / "vendor"
        self.inputs.mkdir()
        (self.inputs / "manifest").write_bytes(b"vendor manifest")
        (self.inputs / "image.deb").write_bytes(b"vendor kernel")
        self.before = {
            "schema": 1, "board": "xiaomi-umi", "fnos_version": "1.1.31",
            "kernel": {"release": "6.18.66-csot90-sm8250", "profile": "csot-90",
                       "package_sha256": "a" * 64, "files_sha256": "b" * 64},
            "boot_id": "00000000-0000-0000-0000-000000000001",
            "root_uuid": "00000000-0000-0000-0000-000000000002", "root_partuuid": "00000000-0000-0000-0000-000000000004",
            "devices": {"boot": {"sha256": ota.sha256(self.boot), "bytes": self.boot.stat().st_size,
                                 "partuuid": "00000000-0000-0000-0000-000000000005"},
                        "dtbo": {"sha256": "d" * 64, "bytes": 32 * ota.MIB,
                                 "partuuid": "00000000-0000-0000-0000-000000000006"}},
            "gpt": {"disk": {"id": "disk"}}, "protected": {"/etc/fstab": "old"},
            "resize_safe": True, "dpkg_audit": "", "packages": ["trim 1.1.31"], "observed": {},
        }
        self.after = copy.deepcopy(self.before)
        self.after.update(fnos_version="1.2.1202", boot_id="00000000-0000-0000-0000-000000000003",
                          packages=["trim 1.2.1202", "linux-image-c1276"], observed={"/boot/vmlinuz-c1276": "new"})
        self.record = {"schema": 1, "board": "xiaomi-umi", "source_version": "1.1.31", "target_version": "1.2.1202",
                       "channel": "test", "status": "supported", "mode": "retain-umi-kernel",
                       "kernel": copy.deepcopy(self.before["kernel"]), "dtbo_sha256": "d" * 64,
                       "ota_files": ota.bundle_inventory(self.inputs), "evidence_sha256": "e" * 64}

    def compare(self):
        return ota.compare(self.before, self.after, "1.1.31", "1.2.1202")

    def preflight(self):
        return ota.preflight(self.before, ota.bundle_inventory(self.inputs), self.record, "test", "1.2.1202", self.boot)

    def test_vendor_deb_and_boot_file_can_change_without_activating_kernel(self):
        result = self.compare()
        self.assertTrue(result["retain_kernel_checks_passed"])
        self.assertEqual(result["observed_changes"], ["/boot/vmlinuz-c1276"])
        self.assertIn("linux-image-c1276", result["packages_added_or_changed"])

    def test_each_board_drift_fails_comparison(self):
        devices = copy.deepcopy(self.after["devices"])
        devices["boot"]["sha256"] = "f" * 64
        for key, value in {"devices": devices, "kernel": {**self.after["kernel"], "files_sha256": "f" * 64},
                           "root_uuid": self.after["boot_id"], "root_partuuid": self.after["boot_id"],
                           "gpt": {"changed": {}}, "protected": {"/etc/fstab": "new"},
                           "resize_safe": False, "dpkg_audit": "pending triggers",
                           "boot_id": self.before["boot_id"], "fnos_version": "1.2.1203"}.items():
            with self.subTest(key=key), patch.dict(self.after, {key: value}):
                self.assertFalse(self.compare()["retain_kernel_checks_passed"])
        with patch.dict(self.after, {"devices": {}}), self.assertRaisesRegex(ValueError, "partition evidence"):
            self.compare()
        self.before["fnos_version"] = "1.1.32"
        self.assertFalse(self.compare()["retain_kernel_checks_passed"])

    def test_timeline_preserves_updater_self_update_before_hooks(self):
        timeline = ota.updater_timeline([
            "[ 836.585456] umi trim[4298]: trim-update[4298]: updating 'LiveUpdate'...\n",
            "[ 836.587255] umi trim-update[4298]: updating 'LiveUpdate'...\n",
            "[ 838.860280] umi trim-update[4298]: 'LiveUpdate' update successfully.\n",
            "[ 840.564989] umi trim-update[4332]: execute script 'preupdate'...\n",
            "[1102.081185] umi trim-update[4332]: updating 'linux-image-6.18.18.c1276-trim'...\n",
        ])
        self.assertEqual([(e["event"], e["item"], e["line"]) for e in timeline], [
            ("update", "LiveUpdate", 1), ("success", "LiveUpdate", 3), ("hook", "preupdate", 4),
            ("update", "linux-image-6.18.18.c1276-trim", 5),
        ])

    def test_preflight_accepts_exact_observed_bytes_after_approval_only(self):
        self.assertTrue(self.preflight()["eligible_for_supervised_replay"])
        for key, value in {"status": "observed", "target_version": "1.2.1203", "source_version": "1.1.32",
                           "mode": "replace-boot", "channel": "stable", "kernel": {},
                           "dtbo_sha256": "b" * 64, "evidence_sha256": "", "ota_files": {}}.items():
            with self.subTest(key=key), patch.dict(self.record, {key: value}), self.assertRaises(ValueError):
                self.preflight()
        (self.inputs / "image.deb").write_bytes(b"same name, new bytes")
        with self.assertRaisesRegex(ValueError, "input bytes"):
            self.preflight()

    def test_preflight_requires_provenance_and_verified_backup(self):
        with patch.dict(self.before["kernel"], {"files_sha256": "f" * 64}), self.assertRaisesRegex(ValueError, "DTBO"):
            self.preflight()
        self.boot.write_bytes(b"damaged boot")
        with self.assertRaisesRegex(ValueError, "Boot backup"):
            self.preflight()

    def test_vendor_input_symlink_is_refused(self):
        try:
            (self.inputs / "alias").symlink_to(self.boot)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaisesRegex(ValueError, "Invalid OTA input"):
            ota.bundle_inventory(self.inputs)

    def test_unique_single_boot_and_userdata(self):
        labels = {**ota.PARTITION_SIZES, "userdata": 64 * 1024 * ota.MIB}
        rows = [{"path": f"/dev/sda{i}", "partlabel": label, "partuuid": f"uuid{i}", "size": size,
                 "type": "part", "pkname": "/dev/sda"} for i, (label, size) in enumerate(labels.items(), 1)]
        self.assertEqual(set(ota.partition_layout(rows, "/dev/sda3")), set(labels))
        for extra in ({**rows[0], "path": "/dev/sdb1"}, {"partlabel": "boot_b"}):
            with self.assertRaises(ValueError):
                ota.partition_layout(rows + [extra], "/dev/sda3")
        with self.assertRaisesRegex(ValueError, "Root is not"):
            ota.partition_layout(rows, "/dev/sdb1")
        with self.assertRaisesRegex(ValueError, "partition size"):
            ota.partition_layout([{**rows[0], "size": 1}, *rows[1:]], "/dev/sda3")

    def test_no_partition_reads_on_regular_file(self):
        with self.assertRaisesRegex(ValueError, "block device"):
            ota.partition_digest({"path": str(self.boot)}, self.root / "backup")
        self.assertFalse((self.root / "backup").exists())

    def test_resize_guard_checks_effective_unit_state(self):
        guard = self.root / "guard.conf"
        guard.write_text(f"[Unit]\n{ota.RESIZE_CONDITION}\n", encoding="utf-8")
        show = "LoadState=loaded\nActiveState=inactive\nNeedDaemonReload=no\n"
        condition = ["ConditionPathExists", False, True, "/etc/umi-build/rootfs-policy.json", -1]
        with patch.object(ota, "RESIZE_GUARD", guard):
            for effective, accepted in [(condition, True), (condition[:2] + [False] + condition[3:], False)]:
                with patch.object(ota, "run", side_effect=[show, '{"data":["/unit"]}', json.dumps({"data": [effective]})]):
                    self.assertEqual(ota.resize_is_protected(), accepted)
            with patch.object(ota, "run", return_value=show.replace("Reload=no", "Reload=yes")):
                self.assertFalse(ota.resize_is_protected())
            with patch.object(ota, "run", return_value=show.replace("State=loaded", "State=masked")):
                self.assertTrue(ota.resize_is_protected())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL required")
    def test_detached_signature_rejects_tampered_record(self):
        private, public, signature, record = (self.root / name for name in ("key", "pub", "sig", "record.json"))
        record.write_text(json.dumps(self.record), encoding="utf-8")
        commands = [
            ["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", private],
            ["openssl", "pkey", "-in", private, "-pubout", "-out", public],
            ["openssl", "dgst", "-sha256", "-sign", private, "-out", signature, record],
        ]
        for command in commands:
            subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(ota.verify_record(record, signature, public), self.record)
        record.write_bytes(record.read_bytes() + b"\n")
        with self.assertRaises(subprocess.CalledProcessError):
            ota.verify_record(record, signature, public)
