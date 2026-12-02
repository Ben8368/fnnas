# SPDX-License-Identifier: GPL-2.0-only
import os
import runpy
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch


BOARD = Path(__file__).resolve().parents[4] / "fnnas-files/different-files/xiaomi-umi/rootfs"
# scripts/tests -> scripts -> sm8250 -> qualcomm -> make-fnnas
SCRIPT = BOARD / "usr/local/libexec/umi-bluetooth-address"
module = runpy.run_path(str(SCRIPT))["provision"].__globals__
ADDRESS = "00:11:22:33:44:55"
CONFIG = "hci0:\tConfiguration options\n\tsupported options: public-address\n\tmissing options: public-address\n"
INFO = f"hci0:\tPrimary controller\n\taddr {ADDRESS} version 10 manufacturer 29 class 0x000000\n"


class BluetoothAddressTests(unittest.TestCase):
    def test_accepts_stock_dtbo_identity(self):
        with TemporaryDirectory() as temp:
            board = Path(temp)
            (board / "compatible").write_bytes(b"qcom,kona\0")
            self.assertFalse(module["is_umi"](board))
            (board / "model").write_bytes(b"Qualcomm Technologies, Inc. xiaomi umi\0")
            self.assertTrue(module["is_umi"](board))

    def test_only_accepts_public_eui48(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "address"
            path.write_text(ADDRESS.lower() + "\n", encoding="ascii")
            self.assertEqual(module["read_address"](path), ADDRESS)
            for invalid in ("00:00:00:00:00:00", "02:11:22:33:44:55", "01:11:22:33:44:55",
                            "00:11:22:33:44", ADDRESS + " # comment"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    path.write_text(invalid, encoding="ascii")
                    module["read_address"](path)

    def test_delayed_mgmt_setup_and_readback(self):
        mgmt = Mock(side_effect=["", "", "", CONFIG, "reply", "", INFO])
        with patch.dict(module, mgmt=mgmt), patch.object(module["time"], "sleep"):
            module["provision"]("0", ADDRESS)
        self.assertEqual([call.args for call in mgmt.call_args_list if call.args[1] == "public-addr"],
                         [("0", "public-addr", ADDRESS)])

    def test_configured_controller_is_never_modified(self):
        mgmt = Mock(return_value=INFO)
        with patch.dict(module, mgmt=mgmt):
            module["provision"]("0", ADDRESS)
            with self.assertRaisesRegex(ValueError, "different address"):
                module["provision"]("0", "00:AA:BB:CC:DD:EE")
        self.assertEqual([call.args for call in mgmt.call_args_list], [("0", "info")] * 2)

    def test_missing_set_reply_is_resolved_by_readback(self):
        mgmt = Mock(side_effect=[INFO.replace(ADDRESS, "00:00:00:00:00:00"), CONFIG, "", INFO])
        with patch.dict(module, mgmt=mgmt):
            module["provision"]("0", ADDRESS)
        self.assertEqual([call.args for call in mgmt.call_args_list if call.args[1] == "public-addr"],
                         [("0", "public-addr", ADDRESS)])

    def test_import_is_private_repeatable_and_does_not_replace_identity(self):
        with TemporaryDirectory() as temp:
            source, destination = Path(temp) / "verified", Path(temp) / "configured"
            source.write_text(ADDRESS.lower() + "\n", encoding="ascii")
            module["import_address"](source, destination)
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
            self.assertEqual(destination.read_text(encoding="ascii"), ADDRESS + "\n")
            if os.geteuid() == 0:
                module["import_address"](source, destination)
            source.write_text("00:AA:BB:CC:DD:EE\n", encoding="ascii")
            with self.assertRaisesRegex(ValueError, "Refusing to replace|root-owned"):
                module["import_address"](source, destination)
            self.assertEqual(destination.read_text(encoding="ascii"), ADDRESS + "\n")
            self.assertEqual(set(Path(temp).iterdir()), {source, destination})

    def test_import_refuses_symlink_inputs_and_destinations(self):
        with TemporaryDirectory() as temp:
            source, link = Path(temp) / "verified", Path(temp) / "link"
            source.write_text(ADDRESS, encoding="ascii")
            link.symlink_to(source)
            with self.assertRaises(OSError):
                module["read_address"](link)
            with self.assertRaises(OSError):
                module["import_address"](source, link)

    def test_rejects_other_missing_configuration(self):
        mgmt = Mock(side_effect=["", CONFIG.replace("missing options: public-address",
                                                     "missing options: external public-address")])
        with patch.dict(module, mgmt=mgmt), self.assertRaisesRegex(ValueError, "missing only"):
            module["provision"]("0", ADDRESS)

    def test_mgmt_success_does_not_substitute_for_controller_identity(self):
        mgmt = Mock(side_effect=["", CONFIG, "reply", *[INFO.replace(ADDRESS, "00:AA:BB:CC:DD:EE")] * 12])
        with patch.dict(module, mgmt=mgmt), patch.object(module["time"], "sleep"), \
                self.assertRaisesRegex(ValueError, "did not report"):
            module["provision"]("0", ADDRESS)
