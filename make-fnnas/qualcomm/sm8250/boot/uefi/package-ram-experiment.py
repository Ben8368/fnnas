#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Package and audit temporary Umi UEFI boot images from one firmware build."""

import argparse
from dataclasses import dataclass
import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib


FD_BASE = 0x9FC00000
FD_SIZE = 0x300000
KERNEL_OFFSET = 0x8000
RAMDISK_OFFSET = 0x1000000
TAGS_OFFSET = 0x100
DTB_OFFSET = 0x1F00000
UPSTREAM_BASE = 0x10000000


@dataclass(frozen=True)
class Layout:
    name: str
    version: int
    page: int
    base: int

    @property
    def filename(self) -> str:
        return f"Mu-umiLinux-{self.name}.img"


LAYOUTS = (
    Layout("v1-2048", 1, 2048, UPSTREAM_BASE),
    Layout("v2-2048", 2, 2048, UPSTREAM_BASE),
    Layout("v2-4096-upstream-addresses", 2, 4096, UPSTREAM_BASE),
    Layout("v2-4096-abl-addresses", 2, 4096, 0),
)


# This experiment is paired with the specific wrapper acknowledged by Umi ABL.
ABL_CONTROL = next(layout for layout in LAYOUTS if layout.name == "v2-4096-abl-addresses")
CONTROL_SHA256 = "0f2032a10e131650c15e32a26c9d276dd66d7ba2f0c06260083f46806d103d76"


def check_inputs(shim: bytes, fd: bytes, dtb: bytes, ramdisk: bytes) -> None:
    if len(shim) < 64 or len(shim) % 16 or len(fd) != FD_SIZE:
        raise ValueError("expected a 16-byte-aligned BootShim and a 3 MiB Umi FD")
    if shim[56:60] != b"ARM\x64" or struct.unpack_from("<QQ", shim, 8) != (FD_BASE, len(shim) + len(fd)):
        raise ValueError("BootShim ARM64 header does not describe the Umi FD payload")
    lock = json.loads(Path(__file__).with_name("source-lock.json").read_text(encoding="utf-8"))
    if hashlib.sha256(dtb).hexdigest() != lock["device_dtb_sha256"]:
        raise ValueError("expected the pinned Umi CSOT DTB")
    if (len(ramdisk) != 8 * 1024 * 1024 or ramdisk[54:62] != b"FAT16   "
            or ramdisk[510:512] != b"\x55\xaa"):
        raise ValueError("expected the 8 MiB FAT16 diagnostic ramdisk")


def verify_image(image: bytes, layout: Layout, payload: bytes, dtb: bytes, ramdisk: bytes) -> str:
    if len(image) < layout.page or image[:8] != b"ANDROID!":
        raise ValueError("invalid or truncated Android boot header")
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size, second_addr, tags, page, version = (
        struct.unpack_from("<9I", image, 8)
    )
    recovery_size, recovery_offset, header_size = struct.unpack_from("<IQI", image, 1632)
    expected_header_size = {1: 1648, 2: 1660}[layout.version]
    if (version, page, header_size) != (layout.version, layout.page, expected_header_size):
        raise ValueError(f"unexpected header version, page or size: {version}, {page}, {header_size}")
    if second_size or second_addr or recovery_size or recovery_offset:
        raise ValueError("unexpected second stage or recovery DTBO")
    if (kernel_addr, ramdisk_addr, tags) != tuple(
        layout.base + offset for offset in (KERNEL_OFFSET, RAMDISK_OFFSET, TAGS_OFFSET)
    ):
        raise ValueError("unexpected kernel, ramdisk or tags load address")
    if not kernel_size or ramdisk_size != len(ramdisk):
        raise ValueError("unexpected kernel or ramdisk section size")
    if kernel_addr + kernel_size > ramdisk_addr or ramdisk_addr + ramdisk_size > layout.base + DTB_OFFSET:
        raise ValueError("overlapping boot header load ranges")
    if layout.version == 2:
        dtb_size, dtb_addr = struct.unpack_from("<IQ", image, 1648)
        if (dtb_size, dtb_addr) != (len(dtb), layout.base + DTB_OFFSET):
            raise ValueError("unexpected DTB section size or load address")

    def read_section(start: int, size: int) -> tuple[bytes, int]:
        end = start + size
        padded_end = end + (-end % page)
        if padded_end > len(image) or any(image[end:padded_end]):
            raise ValueError("truncated section or nonzero section padding")
        return image[start:end], padded_end

    _, kernel_start = read_section(0, header_size)
    kernel, ramdisk_start = read_section(kernel_start, kernel_size)
    actual_ramdisk, dtb_start = read_section(ramdisk_start, ramdisk_size)
    if actual_ramdisk != ramdisk:
        raise ValueError("ramdisk section differs from the FAT16 input")
    if layout.version == 1:
        if not kernel.endswith(dtb):
            raise ValueError("v1 DTB must follow the gzip stream inside the kernel section")
        gzip_stream = kernel[:-len(dtb)]
        end = dtb_start
        dtb_position = f"kernel suffix @{kernel_start + len(gzip_stream)}"
    else:
        actual_dtb, end = read_section(dtb_start, len(dtb))
        if actual_dtb != dtb:
            raise ValueError("v2 DTB section differs from the pinned input")
        gzip_stream = kernel
        dtb_position = f"separate section @{dtb_start}, header address=0x{dtb_addr:08x}"
    if end != len(image):
        raise ValueError("unexpected trailing image data")

    # A single gzip member must consume the whole compressed region.
    inflater = zlib.decompressobj(wbits=31)
    try:
        decoded = inflater.decompress(gzip_stream, len(payload) + 1)
    except zlib.error as error:
        raise ValueError(f"invalid BootShim/FD gzip stream: {error}") from error
    if not inflater.eof or inflater.unused_data or decoded != payload:
        raise ValueError("gzip stream differs from the built BootShim and FD")

    digest = hashlib.sha1()
    for part in (kernel, ramdisk, b"", b"") + ((dtb,) if layout.version == 2 else ()):
        digest.update(part)
        digest.update(struct.pack("<I", len(part)))
    if image[576:608] != digest.digest().ljust(32, b"\0"):
        raise ValueError("Android boot image ID mismatch")

    return (
        f"page={page}, kernel @{kernel_start}, ramdisk @{ramdisk_start}, DTB {dtb_position}; "
        f"header kernel=0x{kernel_addr:08x}, ramdisk=0x{ramdisk_addr:08x}, tags=0x{tags:08x}; "
        f"sha256={hashlib.sha256(image).hexdigest()}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, help="directory with BootShim.bin, SILICIUM_UEFI.fd, umiLinux.dtb and ram-fat.img")
    parser.add_argument("--entry-probe-dir", type=Path,
                        help="use the archived control as input; package/audit only the two reset probes here")
    parser.add_argument("--zero-offset-dir", type=Path,
                        help="with --entry-probe-dir, derive only the offset-zero 3s probe in this separate directory")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--mkbootimg", type=Path, help="pinned upstream Resources/Scripts/mkbootimg.py")
    action.add_argument("--verify-only", action="store_true", help="audit the selected existing images")
    args = parser.parse_args()
    if args.zero_offset_dir and not args.entry_probe_dir:
        parser.error("--zero-offset-dir requires --entry-probe-dir")
    artifacts = args.artifacts.resolve()
    try:
        shim, fd, dtb, ramdisk = (
            (artifacts / name).read_bytes()
            for name in ("BootShim.bin", "SILICIUM_UEFI.fd", "umiLinux.dtb", "ram-fat.img")
        )
        check_inputs(shim, fd, dtb, ramdisk)
        output = artifacts
        jobs = [(layout, shim + fd) for layout in LAYOUTS]
        if args.entry_probe_dir:
            output = args.entry_probe_dir.resolve()
            if output == artifacts:
                raise ValueError("probe output must be separate from control artifacts")
            control = (artifacts / ABL_CONTROL.filename).read_bytes()
            if hashlib.sha256(control).hexdigest() != CONTROL_SHA256:
                raise ValueError("control is not the archived ABL-acknowledged wrapper")
            print("control:", verify_image(control, ABL_CONTROL, shim + fd, dtb, ramdisk), flush=True)
            jobs = []
            probe_dir = output
            if args.zero_offset_dir:
                output = args.zero_offset_dir.resolve()
                if output in (artifacts, probe_dir):
                    raise ValueError("keep the offset experiment separate from both controls")
            for seconds in ((3,) if args.zero_offset_dir else (3, 9)):
                probe = (probe_dir / f"reset-{seconds}s.bin").read_bytes()
                if len(probe) != len(shim) or probe[:64] != shim[:64] or probe == shim:
                    raise ValueError("probe must replace the shim body but preserve its header and length")
                layout = Layout(f"reset-{seconds}s-{ABL_CONTROL.name}", ABL_CONTROL.version,
                                ABL_CONTROL.page, ABL_CONTROL.base)
                if args.zero_offset_dir:
                    original = (probe_dir / layout.filename).read_bytes()
                    if hashlib.sha256(original).hexdigest() != "760f99f744c3a8b777e92cdfb1ecc54995de3690525072c70575ff487e6eb5a1":
                        raise ValueError("not the physically tested 3s probe")
                    print("3s reference:", verify_image(original, layout, probe + fd, dtb, ramdisk), flush=True)
                    # The FD remains an inert payload. Change ONLY the Image header's
                    # relative load offset, never the normal shim's FD copy target.
                    probe = probe[:8] + bytes(8) + probe[16:]
                    layout = Layout("offset0-" + layout.name, layout.version, layout.page, layout.base)
                jobs.append((layout, probe + fd))
            if len(jobs) == 2 and jobs[0][1] == jobs[1][1]:
                raise ValueError("reset probes must not be identical")
        if args.verify_only:
            for layout, payload in jobs:
                report = verify_image((output / layout.filename).read_bytes(), layout, payload, dtb, ramdisk)
                print(f"{layout.filename}: {report}", flush=True)
            return
        if any((output / layout.filename).exists() or (output / layout.filename).is_symlink()
               for layout, _ in jobs):
            raise ValueError("refusing to overwrite existing images")
        with tempfile.TemporaryDirectory(dir=output) as temp:
            temp_dir = Path(temp)
            kernel = temp_dir / "kernel.gz"
            for layout, payload in jobs:
                compressed = gzip.compress(payload, mtime=0)
                kernel.write_bytes(compressed + (dtb if layout.version == 1 else b""))
                command = [
                    sys.executable, str(args.mkbootimg.resolve()),
                    "--kernel", str(kernel), "--ramdisk", str(artifacts / "ram-fat.img"),
                    "--header_version", str(layout.version), "--pagesize", str(layout.page),
                    "--base", hex(layout.base), "--kernel_offset", hex(KERNEL_OFFSET),
                    "--ramdisk_offset", hex(RAMDISK_OFFSET), "--tags_offset", hex(TAGS_OFFSET),
                    "-o", str(temp_dir / layout.filename),
                ]
                if layout.version == 2:
                    command.extend(("--dtb", str(artifacts / "umiLinux.dtb"), "--dtb_offset", hex(DTB_OFFSET)))
                subprocess.run(command, check=True)
                report = verify_image((temp_dir / layout.filename).read_bytes(), layout, payload, dtb, ramdisk)
                print(f"{layout.filename}: {report}", flush=True)
            for layout, _ in jobs:
                (temp_dir / layout.filename).rename(output / layout.filename)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
