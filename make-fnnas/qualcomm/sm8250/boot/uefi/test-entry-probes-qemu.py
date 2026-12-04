#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Smoke test the decompressed entry code, not ABL, EDK2 or Umi hardware."""

import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess
import tempfile


def run(image: Path, seconds: int) -> None:
    data = image.read_bytes()
    size, = struct.unpack_from("<I", data, 8)
    page, version = struct.unpack_from("<II", data, 36)
    if data[:8] != b"ANDROID!" or (page, version) != (4096, 2):
        raise ValueError(f"not a v2/4096 probe image: {image}")
    with tempfile.TemporaryDirectory() as temp:
        payload = Path(temp) / "payload.bin"
        payload.write_bytes(gzip.decompress(data[page:page + size]))
        cmd = ["qemu-system-aarch64", "-M", "virt,virtualization=on", "-cpu", "cortex-a57",
               "-accel", "tcg", "-nodefaults", "-display", "none", "-no-reboot", "-S",
               "-qmp", "stdio", "-device", f"loader,file={payload},addr=0x40200000,cpu-num=0,force-raw=on"]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            try:
                proc.stdin.write('{"execute":"qmp_capabilities"}\n{"execute":"cont"}\n')
                proc.stdin.flush()
                proc.wait(timeout=seconds + 10)
                lines = proc.stdout.read().splitlines()
            finally:
                if proc.poll() is None:
                    proc.kill()
    events = [json.loads(line) for line in lines]
    print(f"{image.name}:\n" + "\n".join(lines), flush=True)
    times = {}
    for event in events:
        if "event" in event:
            ts = event["timestamp"]
            times[event["event"]] = ts["seconds"] + ts["microseconds"] / 1e6
    if proc.returncode or not any(e.get("event") == "SHUTDOWN" and
                                  e.get("data", {}).get("reason") == "guest-reset" for e in events):
        raise ValueError("guest reset not observed")
    elapsed = times["SHUTDOWN"] - times["RESUME"]
    if not seconds - 0.3 <= elapsed <= seconds + 2:
        raise ValueError(f"unexpected reset after {elapsed:.3f}s (expected {seconds}s)")
    print(f"PASS: guest-reset after {elapsed:.3f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe_dir", type=Path)
    args = parser.parse_args()
    for delay in (3, 9):
        run(args.probe_dir / f"Mu-umiLinux-reset-{delay}s-v2-4096-abl-addresses.img", delay)
