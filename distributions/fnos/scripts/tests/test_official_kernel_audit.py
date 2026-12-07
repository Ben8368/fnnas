# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[4] / 'tools/verify/official-kernel-audit.py'
RELEASE = '6.18.18.c1276-trim'


class KernelAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), '--release', RELEASE, *args],
                              text=True, capture_output=True)

    def test_transaction_is_not_package_evidence(self):
        log = self.root / 'ota.log'
        log.write_text(f"trim-update: 'linux-image-{RELEASE}' update successfully.\n")
        proc = self.run_tool('--ota-log', log)
        self.assertEqual(proc.returncode, 2)
        report = json.loads(proc.stdout)
        self.assertEqual(report['ota_transaction']['reported_success'], [f'linux-image-{RELEASE}'])
        self.assertEqual(len(report['missing']), 3)

    def deb(self, prefix, files, arch='arm64'):
        name = prefix + RELEASE
        tree = self.root / name
        (tree / 'DEBIAN').mkdir(parents=True, exist_ok=True)
        (tree / 'DEBIAN/control').write_text(
            f'Package: {name}\nVersion: 1\nArchitecture: {arch}\nMaintainer: Fixture <test@example.com>\nDescription: fixture\n')
        for path, text in files.items():
            path = tree / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        path = self.root / (name + '.deb')
        subprocess.run(['dpkg-deb', '--build', str(tree), str(path)], check=True, capture_output=True)
        return path

    @unittest.skipUnless(shutil.which('dpkg-deb'), 'needs dpkg-deb')
    def test_package_inventory_and_inconsistent_headers(self):
        config = ('CONFIG_ARM64=y\nCONFIG_MODULES=y\nCONFIG_MODVERSIONS=y\n'
                  'CONFIG_MODULE_SIG=y\nCONFIG_MODULE_SIG_FORCE=y\n')
        image = self.deb('linux-image-', {'boot/config-' + RELEASE: config})
        modules = self.deb('linux-modules-trim-', {f'usr/lib/modules/{RELEASE}/kernel/example.ko.xz': 'fixture'})
        base = f'usr/src/linux-headers-{RELEASE}/'
        files = {base + 'Makefile': '# fixture', base + 'include/config/kernel.release': RELEASE,
                 base + 'Module.symvers': '0x12345678\tfixture\tvmlinux\tEXPORT_SYMBOL\t\n'}
        headers = self.deb('linux-headers-', files)
        proc = self.run_tool(image, modules, headers)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report['packages']['headers']['symbol_crc_rows'], 1)
        self.assertEqual(report['packages']['image']['config']['MODULE_SIG_FORCE'], 'y')
        self.assertEqual(report['packages']['modules']['module_file_count'], 1)
        files[base + 'include/config/kernel.release'] = 'wrong-abi'
        files[base + 'Module.symvers'] = ''
        self.deb('linux-headers-', files)
        proc = self.run_tool(image, modules, headers)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(len(json.loads(proc.stdout)['missing']), 2)

    @unittest.skipUnless(shutil.which('dpkg-deb'), 'needs dpkg-deb')
    def test_wrong_arch_and_duplicate_inputs(self):
        path = self.deb('linux-image-', {}, 'amd64')
        self.assertEqual(self.run_tool(path).returncode, 1)
        path = self.deb('linux-image-', {})
        self.assertEqual(self.run_tool(path, path).returncode, 1)


if __name__ == '__main__':
    unittest.main()
