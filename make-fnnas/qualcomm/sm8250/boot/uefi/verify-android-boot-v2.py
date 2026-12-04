#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the Umi experiment's Android Boot v2 kernel and separate DTB sections."""

import argparse
import gzip
from pathlib import Path
import struct


ANDROID_MAGIC = b"ANDROID!"
FDT_MAGIC = b"\xd0\x0d\xfe\xed"


def align(value: int, page_size: int) -> int:
    return (value + page_size - 1) // page_size * page_size


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("dtb", type=Path)
    args = parser.parse_args()

    image = args.image.read_bytes()
    dtb = args.dtb.read_bytes()
    if image[:8] != ANDROID_MAGIC:
        raise SystemExit("invalid Android boot magic")
    kernel_size = struct.unpack_from("<I", image, 8)[0]
    ramdisk_size = struct.unpack_from("<I", image, 16)[0]
    second_size = struct.unpack_from("<I", image, 24)[0]
    page_size = struct.unpack_from("<I", image, 36)[0]
    header_version = struct.unpack_from("<I", image, 40)[0]
    header_size = struct.unpack_from("<I", image, 1644)[0]
    dtb_size = struct.unpack_from("<I", image, 1648)[0]
    dtb_addr = struct.unpack_from("<Q", image, 1652)[0]

    if header_version != 2 or header_size != 1660:
        raise SystemExit(
            f"expected Android Boot v2 header (version=2,size=1660), got {header_version},{header_size}"
        )
    if page_size not in {2048, 4096, 8192, 16384}:
        raise SystemExit(f"invalid page size: {page_size}")
    if dtb_size != len(dtb) or dtb_size == 0:
        raise SystemExit(f"DTB size mismatch: image={dtb_size}, expected={len(dtb)}")
    if dtb[:4] != FDT_MAGIC:
        raise SystemExit("expected input DTB to start with FDT magic")

    kernel_offset = page_size
    ramdisk_offset = kernel_offset + align(kernel_size, page_size)
    second_offset = ramdisk_offset + align(ramdisk_size, page_size)
    dtb_offset = second_offset + align(second_size, page_size)
    recovery_dtbo_size = struct.unpack_from("<I", image, 1632)[0]
    if recovery_dtbo_size:
        dtb_offset += align(recovery_dtbo_size, page_size)
    if dtb_offset + dtb_size > len(image):
        raise SystemExit("DTB section extends beyond image end")
    if image[dtb_offset : dtb_offset + dtb_size] != dtb:
        raise SystemExit("v2 DTB section does not match pinned Umi DTB bytes")

    kernel = image[kernel_offset : kernel_offset + kernel_size]
    if not kernel.startswith(b"\x1f\x8b"):
        raise SystemExit("kernel section is not gzip-compressed BootShim/UEFI payload")
    payload = gzip.decompress(kernel)
    if len(payload) < 64 or payload[:4] == FDT_MAGIC:
        raise SystemExit("decompressed kernel payload is unexpectedly short or begins with DTB")
    text_offset, image_size = struct.unpack_from("<QQ", payload, 8)
    if payload[56:60] != b"ARM\x64" or text_offset != 0x9FC00000 or image_size != len(payload):
        raise SystemExit("decompressed payload lacks the expected ARM64 BootShim header")
    if dtb_offset < kernel_offset + kernel_size:
        raise SystemExit("DTB overlaps compressed kernel section")

    print(
        f"Android Boot v2 verified: page={page_size}, kernel={kernel_size}, "
        f"dtb={dtb_size}@0x{dtb_addr:x}, dtb_offset={dtb_offset}, image={len(image)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
