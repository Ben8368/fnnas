# SPDX-License-Identifier: GPL-2.0-only
"""Test the USB acceptance predicates without using a physical disk."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'check_umi_usb', Path(__file__).resolve().parents[4] / 'tools/verify/check-umi-usb.py')
usb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usb)


class UmiUsbAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sys = self.root / 'sys'
        self.proc = self.root / 'proc'
        self.put(self.proc / 'device-tree/compatible', 'xiaomi,umi\0qcom,sm8250\0')
        self.put(self.proc / 'sys/kernel/osrelease', '6.18.66-csot90-sm8250\n')
        self.put(self.proc / 'sys/kernel/random/boot_id', 'test-boot-id\n')
        self.port = self.sys / 'class/typec/port0'
        self.put(self.port / 'data_role', 'host [device]\n')
        self.put(self.port / 'power_role', 'source [sink]\n')
        self.port.with_name('port0-partner').mkdir()
        self.gadget = self.sys / 'kernel/config/usb_gadget/umi-acm'
        self.put(self.gadget / 'UDC', usb.CONTROLLER)
        self.put(self.sys / 'class/udc' / usb.CONTROLLER / 'state', 'configured\n')
        self.put(self.sys / 'class/net/umiusb0/carrier', '1\n')
        (self.sys / 'class/tty/ttyGS0').mkdir(parents=True)
        (self.gadget / 'configs/c.1').mkdir(parents=True)
        for name in ('acm.usb0', 'ncm.usb0'):
            function = self.gadget / 'functions' / name
            function.mkdir(parents=True)
            (self.gadget / 'configs/c.1' / name).symlink_to(function)

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_device_mode_requires_ncm_and_acm(self):
        result = usb.collect('device', None, self.sys, self.proc)
        self.assertEqual(result['boot_id'], 'test-boot-id')
        self.assertEqual(result['power_role'], 'sink')
        self.assertTrue(result['ncm_carrier'])
        (self.gadget / 'configs/c.1/ncm.usb0').unlink()
        with self.assertRaisesRegex(ValueError, 'Both NCM and ACM'):
            usb.collect('device', None, self.sys, self.proc)

    def test_host_probe_checks_role_before_touching_disk(self):
        with patch.object(usb, 'read_disk') as read:
            with self.assertRaisesRegex(ValueError, 'Expected Type-C data role host'):
                usb.collect('host', Path('/dev/sdz'), self.sys, self.proc)
            read.assert_not_called()
            self.put(self.port / 'data_role', '[host] device\n')
            self.put(self.port / 'power_role', '[source] sink\n')
            read.return_value = {'driver': 'uas', 'bytes_read': usb.SAMPLE_BYTES}
            result = usb.collect('host', Path('/dev/sdz'), self.sys, self.proc)
            self.assertEqual(result['driver'], 'uas')
            self.assertEqual(result['power_role'], 'source')
            read.assert_called_once_with(Path('/dev/sdz'), self.sys)

    def test_mode_change_and_missing_typec_partner_fail(self):
        with patch.object(usb, 'port_roles', side_effect=[('device', 'sink'), ('host', 'source')]):
            with self.assertRaisesRegex(ValueError, 'Type-C roles changed'):
                usb.collect('device', None, self.sys, self.proc)
        self.port.with_name('port0-partner').rmdir()
        with self.assertRaisesRegex(ValueError, 'Type-C partner is absent'):
            usb.collect('device', None, self.sys, self.proc)

    def test_only_whole_usb_disk_under_primary_controller_allowed(self):
        for controller in (usb.CONTROLLER, 'other.usb'):
            interface = self.sys / 'devices' / controller / 'xhci' / 'usb1/1-1/1-1:1.0'
            disk = interface / 'host0/target0:0:0/0:0:0:0/block/sdz'
            disk.mkdir(parents=True)
            driver = self.sys / 'bus/usb/drivers/uas'
            driver.mkdir(parents=True, exist_ok=True)
            (interface / 'driver').symlink_to(driver)
            if controller == usb.CONTROLLER:
                self.assertEqual(usb.usb_disk_driver(disk), 'uas')
                partition = disk / 'sdz1'
                self.put(partition / 'partition', '1\n')
                with self.assertRaisesRegex(ValueError, 'not a partition'):
                    usb.usb_disk_driver(partition)
                (interface / 'driver').unlink()
                with self.assertRaisesRegex(ValueError, 'No USB mass storage'):
                    usb.usb_disk_driver(disk)
            else:
                with self.assertRaisesRegex(ValueError, 'outside the Umi USB controller'):
                    usb.usb_disk_driver(disk)


if __name__ == '__main__':
    unittest.main()
