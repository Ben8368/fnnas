#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Add the read-only pstore relay to the archived, USB-tested RAM control. No kernel build."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ABL = HERE.parents[2] / 'devices/xiaomi/umi/boot/abl/tools'


def build(control, output):
    data = control.read_bytes()
    if hashlib.sha256(data).hexdigest() != runpy.run_path(str(HERE / 'package-dtb-control.py'))['LINUX_CONTROL']:
        raise ValueError('expected the archived CSOT 90 Hz RAM control')
    tools = runpy.run_path(str(ABL / 'make-ram-probe.py'))
    entry, pack = tools['newc_entry'], tools['pack']
    h, k, initrd, dt = pack.split_boot(data)
    cmd = h[64:576].rstrip(b'\0')
    if cmd.split().count(b'rdinit=/umi-probe') != 1:
        raise ValueError('not the expected RAM PID 1')
    # Keep the original initrd, kernel, command line and DTB. Substitute only
    # this optional reader PID 1 in the last newc member; no rootfs is mounted.
    # This pinned control has multiple gzip/newc members. Recover the exact
    # final PID 1 (including the original kernel package identity), not HEAD's.
    archive = gzip.decompress(initrd)
    name = b'umi-probe\0'
    pos = archive.rfind(name)
    header = archive[pos - 110:pos]
    if not header.startswith(b'070701') or int(header[94:102], 16) != len(name):
        raise ValueError('missing archived PID 1 newc entry')
    start = (pos + len(name) + 3) & ~3
    script = archive[start:start + int(header[54:62], 16)]
    if hashlib.sha256(script).hexdigest() != '37020ce0b5d10cf5dcf7a3f056a1ce7affb2a5bc01f61ebadcee05a27df80804':
        raise ValueError('unexpected archived PID 1')
    marker = b'                cat "$report"'
    if script.count(marker) != 1:
        raise ValueError('unexpected ACM writer')
    script = script.replace(marker, marker + b'''\n                if [ -s /run/fdt.frame ]; then cat /run/fdt.frame; else printf 'UFD_READER: no retained frame yet\\n'; fi''')
    marker = b'\nsetup_acm &'
    if script.count(marker) != 1:
        raise ValueError('unexpected USB setup')
    script = script.replace(marker, b'''
(
    mkdir -p /sys/fs/pstore
    f=/sys/fs/pstore/console-ramoops-0
    pstore_mounted() {
        while read -r dev point fs opts rest; do
            if [ "$point" = /sys/fs/pstore ] && [ "$fs" = pstore ]; then return 0; fi
        done </proc/mounts
        return 1
    }
    last=
    for delay in 0 1 1 2 3 5 5; do
        sleep "$delay"
        if ! [ -r "$f" ]; then
            if ! pstore_mounted; then
                mount -t pstore -o ro pstore /sys/fs/pstore || :
            fi
        fi
        if ! pstore_mounted; then
            state=mount-unavailable
        elif ! [ -r "$f" ]; then
            state=console-unavailable
        elif [ ! -s "$f" ]; then
            state=console-empty
        elif /umi-filter <"$f" >/run/fdt.tmp; then
            if mv /run/fdt.tmp /run/fdt.frame; then
                log 'UEFI frame available for USB replay'
                break
            fi
            state=frame-publish-failed
        else
            case "$?" in
                2) state=console-without-BEGIN ;;
                3) state=incomplete-frame ;;
                *) state=filter-io-error ;;
            esac
        fi
        if [ "$last" != "$state" ]; then
            log "UEFI replay pstore=$state"
            last=$state
        fi
    done
) &
''' + marker)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'filter'
        subprocess.run(['aarch64-linux-gnu-gcc', '-Os', '-Wall', '-Wextra', '-Werror', '-static', '-s',
                        HERE / 'filter-fdt-pstore.c', '-o', binary], check=True)
        member = entry('umi-filter', 1, 0o100755, binary.read_bytes()) + entry('umi-probe', 2, 0o100755, script)
    member += entry('TRAILER!!!', 0, 0, b'')
    ram = initrd + gzip.compress(member, mtime=0)
    result = pack.pack_boot(h, k, ram, dt, cmd)
    if pack.split_boot(result)[1:] != (k, ram, dt) or gzip.decompress(ram[len(initrd):]) != member:
        raise ValueError('reader round trip failed')
    with output.open('xb') as f:
        f.write(result)
    print(f'{hashlib.sha256(result).hexdigest()}  {output}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('control', 'output'):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    build(args.control, args.output)
