#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package a diagnostic application on a pinned Umi RAM wrapper."""
import argparse
import gzip
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile


FULL_SHA = '4158ffe0278cc79648b55ebdd349fd850dcb25420cd4c08b1067ff7a69786699'
FD_SHA = '09877e0ba7084f4594211e981104964401520ad81c15e303674ff2290d0e950d'
RAMDIAG_SHA = 'dd4aebb145caf09a5d0a3fd921180d62763fc0c1f2466a31517bbc117934856d'
MAP_APP_SHA = '31f6616e6008cf593939fc5c2a013fbd1e20a607039358ae7ebd46fa777ba964'

PUBLISHED_SHA = 'b20ae5b992ccfe978bfc3c35cbb286867ecf991299ed62f81b112b095ad53760'


def package(source_image, build_dir, output, *, fdt_audit=False, relay=False):
    original = source_image.read_bytes()
    image = bytearray(original)
    expected = PUBLISHED_SHA if relay else RAMDIAG_SHA if fdt_audit else FULL_SHA
    if hashlib.sha256(image).hexdigest() != expected:
        raise ValueError(f'expected the physically observed wrapper sha256={expected}')
    kernel_size, = struct.unpack_from('<I', image, 8)
    fat_size, = struct.unpack_from('<I', image, 16)
    dtb_size, = struct.unpack_from('<I', image, 1648)
    kernel = image[4096:4096 + kernel_size]
    start = 4096 + (kernel_size + 4095) // 4096 * 4096
    end = start + fat_size
    if fdt_audit or relay:
        # Only use the separately built application. The booted shim/FD/DTB stay pinned.
        app = build_dir / 'AARCH64' / ('UmiFdtRelay.efi' if relay else 'LinuxFdtDiag.efi')
    else:
        fd = (build_dir / 'FV/SILICIUM_UEFI.fd').read_bytes()
        if hashlib.sha256(fd).hexdigest() != FD_SHA or not gzip.decompress(kernel).endswith(fd):
            raise ValueError('build tree FD differs from the booted firmware')
        app = build_dir / 'AARCH64/LinuxMemoryMapDiag.efi'
    data = app.read_bytes()
    pe, = struct.unpack_from('<I', data, 60)
    if (data[:2] != b'MZ' or data[pe:pe + 4] != b'PE\0\0' or
            struct.unpack_from('<H', data, pe + 24)[0] != 0x20b or
            struct.unpack_from('<H', data, pe + 4)[0] != 0xaa64 or
            struct.unpack_from('<H', data, pe + 24 + 68)[0] != 10):
        raise ValueError('diagnostic is not an AArch64 EFI application')
    with tempfile.TemporaryDirectory() as temp:
        fat = Path(temp) / 'ram-fat.img'
        fat.write_bytes(image[start:end])
        dest = '::/EFI/BOOT/BOOTAA64.EFI'
        readme = subprocess.check_output(['mtype', '-i', fat, '::/README.TXT'])
        if fdt_audit or relay:
            old = subprocess.check_output(['mtype', '-i', fat, dest])
            expected_app = 'f263938ad0dc6cd13b8e49f201b92e812707ce627f281cf33445a456331795ea' if relay else MAP_APP_SHA
            if hashlib.sha256(old).hexdigest() != expected_app or old == data:
                raise ValueError('expected to replace the pinned fallback application with a different app')
        else:
            for directory in ('::/EFI', '::/EFI/BOOT'):
                subprocess.run(['mmd', '-i', fat, directory], check=True)
        subprocess.run(['mcopy', '-o', '-m', '-i', fat, app, dest], check=True)
        subprocess.run(['fsck.fat', '-n', fat], check=True)
        if subprocess.check_output(['mtype', '-i', fat, dest]) != data:
            raise ValueError('EFI file readback differs from the compiled application')
        if subprocess.check_output(['mtype', '-i', fat, '::/README.TXT']) != readme:
            raise ValueError('README.TXT changed')
        ramdisk = fat.read_bytes()
        if len(ramdisk) != fat_size:
            raise ValueError('FAT size changed')
    image[start:end] = ramdisk
    digest = hashlib.sha1()
    for part in (kernel, ramdisk, b'', b'', image[end:end + dtb_size]):
        digest.update(part)
        digest.update(struct.pack('<I', len(part)))
    image[576:608] = digest.digest().ljust(32, b'\0')
    if (image[:576] != original[:576] or image[608:start] != original[608:start] or
            image[end:] != original[end:]):
        raise ValueError('unexpected change outside the Android image ID and RAM FAT')
    with output.open('xb') as stream:
        stream.write(image)
    print(f'base sha256={expected}; only Android image ID and RAM FAT can differ')
    print(f'BOOTAA64.EFI sha256={hashlib.sha256(data).hexdigest()}')
    print(f'{output.name} sha256={hashlib.sha256(image).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source_image', 'build_dir', 'output'):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--relay', action='store_true', help='install only the relay app on the audited publication wrapper')
    mode.add_argument('--fdt-audit', action='store_true',
                        help='replace the fallback app on the physically observed RAM diagnostic image')
    args = parser.parse_args()
    try:
        package(args.source_image, args.build_dir, args.output, fdt_audit=args.fdt_audit, relay=args.relay)
    except (ValueError, OSError, struct.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{exc}\n')
