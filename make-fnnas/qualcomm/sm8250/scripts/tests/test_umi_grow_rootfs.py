# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the native root growth preflight without a writable block device."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


BOARD = Path(__file__).resolve().parents[4] / "fnnas-files/different-files/xiaomi-umi/rootfs"
loader = SourceFileLoader("umi_grow_rootfs", str(BOARD / "usr/local/libexec/umi-grow-rootfs"))
grow = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(grow)
UUID = "01234567-0123-4567-89ab-0123456789ab"
FULL = grow.ROOT_BYTES
SMALL = 8 * 1024**3


class RootGrowthTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.board = work / "compatible"
        self.board.write_bytes(b"xiaomi,umi\0qcom,sm8250\0")
        self.model = work / "model"
        self.device = work / "dev" / "sda34"
        self.sysfs = work / "sys" / "sda34"
        self.sysfs.mkdir(parents=True)
        queue = self.sysfs.parent / "sda/queue"
        queue.mkdir(parents=True)
        (queue / "logical_block_size").write_text("4096\n")
        for entry, value in {"partition": "34", "uevent": "PARTNAME=userdata", "start": grow.ROOT_START,
                             "size": FULL // 512, "dev": "8:34"}.items():
            (self.sysfs / entry).write_text(f"{value}\n")
        policy = work / "policy.json"
        policy.write_text(f'{{"root_uuid":"{UUID}"}}')
        self.enterContext(patch.multiple(grow, ROOT_DEVICE=self.device, ROOT_SYSFS=self.sysfs,
                                         POLICY=policy, COMPATIBLE=self.board, MODEL=self.model))
        real_stat = Path.stat
        self.enterContext(patch.object(Path, "stat", lambda path, **kwargs: (
            SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=0) if path == self.device else real_stat(path, **kwargs))))
        self.enterContext(patch.object(grow.os, "major", lambda _: 8, create=True))
        self.enterContext(patch.object(grow.os, "minor", lambda _: 34, create=True))
        self.output = self.enterContext(patch.object(grow, "output", side_effect=self.command))
        self.mounted_uuid = UUID
        self.mount_options = "rw,noatime,subvolid=5,subvol=/"
        self.devices = 1
        self.size = SMALL
        self.resize_updates_size = True

    def command(self, binary, *args):
        if binary == "blockdev":
            return str(FULL)
        if binary == "findmnt":
            return f"{self.device} btrfs / {self.mounted_uuid} {self.mount_options}"
        if (binary, *args) == ("btrfs", "filesystem", "show", "--raw", "/"):
            return (f"Label: none  uuid: {UUID}\n\tTotal devices {self.devices} FS bytes used 123\n"
                    f"\tdevid    1 size {self.size} used 456 path {self.device}\n")
        if (binary, *args) == ("btrfs", "filesystem", "resize", "max", "/"):
            if self.resize_updates_size:
                self.size = FULL
            return "Resize device id 1 for / to max"
        raise AssertionError(f"unexpected command: {(binary, *args)}")

    def assert_no_resize(self):
        self.assertFalse(any(call.args[:3] == ("btrfs", "filesystem", "resize") for call in self.output.call_args_list))

    def test_expand_once_and_recheck_size(self):
        grow.grow()
        self.assertEqual(self.size, FULL)
        self.output.assert_any_call("btrfs", "filesystem", "resize", "max", "/")
        self.output.reset_mock()
        grow.grow()
        self.assert_no_resize()

    def test_other_board_or_original_userdata_boundary_is_skipped(self):
        self.board.write_bytes(b"xiaomi,other\0qcom,sm8250\0")
        grow.grow()
        self.output.assert_not_called()
        self.board.write_bytes(b"xiaomi,umi\0qcom,sm8250\0")
        (self.sysfs / "size").write_text(str(226 * 1024**3 // 512))
        grow.grow()
        self.output.assert_not_called()

    def test_stock_dtbo_model_with_replaced_compatible(self):
        self.board.write_bytes(b"qcom,kona\0")
        self.model.write_bytes(grow.STOCK_DTBO_MODEL + b"\0")
        grow.grow()
        self.assertEqual(self.size, FULL)

    def test_mismatched_mount_and_multiple_members_are_rejected(self):
        self.mounted_uuid = "another-uuid"
        with self.assertRaisesRegex(ValueError, "does not match the writable"):
            grow.grow()
        self.mounted_uuid = UUID
        self.mount_options = "ro,noatime"
        with self.assertRaisesRegex(ValueError, "does not match the writable"):
            grow.grow()
        self.mount_options = "rw,noatime"
        self.devices = 2
        with self.assertRaisesRegex(ValueError, "sole Btrfs member"):
            grow.grow()
        self.assert_no_resize()

    def test_successful_command_with_unchanged_size_is_rejected(self):
        self.resize_updates_size = False
        with self.assertRaisesRegex(ValueError, "size after resize"):
            grow.grow()
