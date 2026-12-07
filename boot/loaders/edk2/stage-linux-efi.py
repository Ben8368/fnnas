#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Stage the physically tested Umi control on a host-only, non-autoboot RAM FAT."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('control', type=Path)
    parser.add_argument('output', type=Path, help='new directory; never an Android wrapper')
    args = parser.parse_args()
    control = args.control.read_bytes()
    tools = runpy.run_path(str(Path(__file__).with_name('package-dtb-control.py')))
    if sha256(control).hexdigest() != tools['LINUX_CONTROL']:
        parser.error('input is not the archived CSOT 90 Hz RAM control')
    kernel, initrd, dtb = tools['sections'](control)
    image = gzip.decompress(kernel)
    pe, = struct.unpack_from('<I', image, 60)
    if (image[:2] != b'MZ' or image[56:60] != b'ARMd' or image[pe:pe+4] != b'PE\0\0'
            or struct.unpack_from('<H', image, pe+4)[0] != 0xaa64
            or struct.unpack_from('<H', image, pe+24)[0] != 0x20b
            or struct.unpack_from('<H', image, pe+24+68)[0] != 10):
        parser.error('expected an ARM64 Image with an AArch64 PE32+ EFI application header')
    # An EFI launcher must supply rdinit=/umi-probe and an initrd load path.
    # The pre-ABL DTB is reference material, not the runtime DTB for Linux.
    files = {'LINUX.EFI': image, 'INITRD.GZ': initrd, 'BASE.DTB': dtb}
    args.output.mkdir()  # refuse an existing destination
    with tempfile.TemporaryDirectory(dir=args.output) as tmp:
        work = Path(tmp)
        fat = work / 'stage.fat'
        with fat.open('xb') as stream:
            stream.truncate(80 * 1024**2)
        subprocess.run(['mkfs.fat', '-F', '16', '-n', 'UMISTAGE', str(fat)], check=True)
        for name, data in files.items():
            file = work / name
            file.write_bytes(data)
            subprocess.run(['mcopy', '-i', str(fat), str(file), '::'+name], check=True)
            if subprocess.check_output(['mtype', '-i', str(fat), '::'+name]) != data:
                raise ValueError(f'FAT readback mismatch: {name}')
            print(name, len(data), sha256(data).hexdigest(), flush=True)
        subprocess.run(['fsck.fat', '-n', str(fat)], check=True)
        print('stage.fat', fat.stat().st_size, sha256(fat.read_bytes()).hexdigest(), flush=True)
        fat.rename(args.output / fat.name)


if __name__ == '__main__':
    main()
