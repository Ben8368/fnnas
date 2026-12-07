#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Isolate the Android v2 DTB on a pinned Umi RAM reset probe, without recompressing it."""
import argparse
from hashlib import sha1, sha256
from pathlib import Path
import struct

PROBES = {
    '760f99f744c3a8b777e92cdfb1ecc54995de3690525072c70575ff487e6eb5a1',  # 3 s, upstream offset
    'b840cdd64800d1c65dcc1d31813c5d6fccfa0a5855b21fda3d8fe9b959449122',  # 9 s, upstream offset
}
FIRMWARE = '0f2032a10e131650c15e32a26c9d276dd66d7ba2f0c06260083f46806d103d76'
LINUX_CONTROL = '85bbbf827291d5917326ecf43f9b8dea5a8594a5ce3b2ef43c23844bc96b10c9'


def sections(image):
    def u32(off):
        return struct.unpack_from('<I', image, off)[0]
    page = u32(36)
    if image[:8] != b'ANDROID!' or (page, u32(40), u32(1632), u32(24)) != (4096, 2, 0, 0):
        raise ValueError('expected simple Android v2/4096 image')
    pos = page
    parts = []
    for size in (u32(8), u32(16), u32(1648)):
        end = pos + size
        padded = (end + page - 1) // page * page
        if padded > len(image) or any(image[end:padded]):
            raise ValueError('truncated section or nonzero padding')
        parts.append(image[pos:end]); pos = padded
    if len(image) != pos:
        raise ValueError('unexpected tail')
    return parts


def with_control_dtb(probe, linux, firmware=False):
    if sha256(probe).hexdigest() not in ({FIRMWARE} if firmware else PROBES) or sha256(linux).hexdigest() != LINUX_CONTROL:
        raise ValueError('unexpected source image for the chosen mode or unverified Linux RAM control')
    kernel, ramdisk, old = sections(probe)
    dtb = sections(linux)[2]
    pos = len(probe) - ((len(old) + 4095) // 4096 * 4096)
    result = bytearray(probe[:pos])
    struct.pack_into('<I', result, 1648, len(dtb))
    digest = sha1()
    for section in (kernel, ramdisk, b'', b'', dtb):
        digest.update(section); digest.update(struct.pack('<I', len(section)))
    result[576:608] = digest.digest().ljust(32, b'\0')
    result.extend(dtb); result.extend(bytes(-len(dtb) % 4096))
    if sections(result) != [kernel, ramdisk, dtb]:
        raise ValueError('section comparison failed')
    print(f'kernel.gz unchanged {sha256(kernel).hexdigest()}; RAM FAT unchanged {sha256(ramdisk).hexdigest()}')
    print(f'DTB {sha256(old).hexdigest()} -> {sha256(dtb).hexdigest()} at byte {pos}')
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('probe', 'linux_control', 'output'):
        ap.add_argument(name, type=Path)
    ap.add_argument('--firmware', action='store_true',
                    help='package the pinned full FD wrapper instead of a reset probe (not hardware qualification)')
    ap.add_argument('--verify-only', action='store_true')
    args = ap.parse_args()
    try:
        image = with_control_dtb(args.probe.read_bytes(), args.linux_control.read_bytes(), args.firmware)
        if args.verify_only:
            if image != args.output.read_bytes():
                raise ValueError('output differs from the verified single-variable image')
        else:
            with args.output.open('xb') as f:
                f.write(image)
        print(f'{args.output.name} sha256={sha256(image).hexdigest()}')
    except (ValueError, OSError) as e:
        ap.exit(1, f'{e}\n')


if __name__ == '__main__':
    main()
