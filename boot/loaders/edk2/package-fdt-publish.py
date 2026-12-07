#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Refresh the FD and fallback app in the physically observed Umi landscape wrapper."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile


CONTROL_SHA = '6727cae1f9a4b6490cd01d41f96c9ca071d8adf3121e538d0c2ab6cdda8df532'


def package(control, build, output):
    tools = runpy.run_path(str(Path(__file__).with_name('package-ram-experiment.py')))
    layout = tools['ABL_CONTROL']
    page = layout.page
    old = control.read_bytes()
    if hashlib.sha256(old).hexdigest() != CONTROL_SHA:
        raise ValueError('expected the physically tested landscape wrapper')
    header = bytearray(old[:page])
    size, = struct.unpack_from('<I', header, 8)
    fat_size, = struct.unpack_from('<I', header, 16)
    dt_size, = struct.unpack_from('<I', header, 1648)
    fat_start = page + ((size + page - 1) // page) * page
    dt_start = fat_start + fat_size
    dtb = old[dt_start:dt_start + dt_size]
    fat = old[fat_start:dt_start]
    payload = gzip.decompress(old[page:page + size])
    tools['verify_image'](old, layout, payload, dtb, fat)
    fd = (build / 'FV/SILICIUM_UEFI.fd').read_bytes()
    if len(fd) != tools['FD_SIZE'] or fd == payload[-len(fd):]:
        raise ValueError('expected a replacement 3 MiB Umi FD')
    payload = payload[:-len(fd)] + fd
    kernel = gzip.compress(payload, mtime=0)
    app = build / 'AARCH64/LinuxFdtDiag.efi'
    dest = '::/EFI/BOOT/BOOTAA64.EFI'
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'diag.fat'
        path.write_bytes(fat)
        subprocess.run(['mcopy', '-o', '-m', '-i', path, app, dest], check=True)
        subprocess.run(['fsck.fat', '-n', path], check=True)
        if subprocess.check_output(['mtype', '-i', path, dest]) != app.read_bytes():
            raise ValueError('EFI diagnostic readback mismatch')
        fat = path.read_bytes()
    struct.pack_into('<I', header, 8, len(kernel))
    digest = hashlib.sha1()
    for section in (kernel, fat, b'', b'', dtb):
        digest.update(section)
        digest.update(struct.pack('<I', len(section)))
    header[576:608] = digest.digest().ljust(32, b'\0')
    image = header + kernel + bytes(-len(kernel) % page) + fat + old[dt_start:]
    print(tools['verify_image'](image, layout, payload, dtb, fat))
    with output.open('xb') as stream:
        stream.write(image)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('control', 'build', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    package(args.control, args.build, args.output)
