#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add the matching LinuxMemoryMapDiag application to the tested Umi RAM FAT."""
import argparse
import gzip
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile


FULL_SHA = '4158ffe0278cc79648b55ebdd349fd850dcb25420cd4c08b1067ff7a69786699'
FD_SHA = '09877e0ba7084f4594211e981104964401520ad81c15e303674ff2290d0e950d'


def package(source_image, build_dir, output):
    image = bytearray(source_image.read_bytes())
    if hashlib.sha256(image).hexdigest() != FULL_SHA:
        raise ValueError('expected the physically observed full UEFI wrapper with the Linux DTB')
    kernel_size, = struct.unpack_from('<I', image, 8)
    fat_size, = struct.unpack_from('<I', image, 16)
    dtb_size, = struct.unpack_from('<I', image, 1648)
    kernel = image[4096:4096 + kernel_size]
    start = 4096 + (kernel_size + 4095) // 4096 * 4096
    end = start + fat_size
    fd = (build_dir / 'FV/SILICIUM_UEFI.fd').read_bytes()
    if hashlib.sha256(fd).hexdigest() != FD_SHA or not gzip.decompress(kernel).endswith(fd):
        raise ValueError('build tree FD differs from the booted firmware')
    app = build_dir / 'AARCH64/LinuxMemoryMapDiag.efi'
    data = app.read_bytes()
    pe, = struct.unpack_from('<I', data, 60)
    if (data[:2] != b'MZ' or data[pe:pe + 4] != b'PE\0\0' or
            struct.unpack_from('<H', data, pe + 4)[0] != 0xaa64 or
            struct.unpack_from('<H', data, pe + 24 + 68)[0] != 10):
        raise ValueError('diagnostic is not an AArch64 EFI application')
    with tempfile.TemporaryDirectory() as temp:
        fat = Path(temp) / 'ram-fat.img'
        fat.write_bytes(image[start:end])
        for directory in ('::/EFI', '::/EFI/BOOT'):
            subprocess.run(['mmd', '-i', fat, directory], check=True)
        dest = '::/EFI/BOOT/BOOTAA64.EFI'
        subprocess.run(['mcopy', '-m', '-i', fat, app, dest], check=True)
        subprocess.run(['fsck.fat', '-n', fat], check=True)
        if subprocess.check_output(['mtype', '-i', fat, dest]) != data:
            raise ValueError('EFI file readback differs from the compiled application')
        ramdisk = fat.read_bytes()
        if len(ramdisk) != fat_size:
            raise ValueError('FAT size changed')
    image[start:end] = ramdisk
    digest = hashlib.sha1()
    for part in (kernel, ramdisk, b'', b'', image[end:end + dtb_size]):
        digest.update(part)
        digest.update(struct.pack('<I', len(part)))
    image[576:608] = digest.digest().ljust(32, b'\0')
    with output.open('xb') as stream:
        stream.write(image)
    print(f'BOOTAA64.EFI sha256={hashlib.sha256(data).hexdigest()}')
    print(f'{output.name} sha256={hashlib.sha256(image).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source_image', 'build_dir', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        package(args.source_image, args.build_dir, args.output)
    except (ValueError, OSError, struct.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{exc}\n')
