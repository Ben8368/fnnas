#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Smoke-test the standalone application on QEMU virt (not Umi or ABL)."""
import argparse
import json
import os
from pathlib import Path
import re
import selectors
import socket
import subprocess
import tempfile
import time


QEMU = ['qemu-system-aarch64', '-M', 'virt,acpi=off', '-cpu', 'cortex-a57', '-m', '512M']


def call(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def prepare(app, work, extra_ranges=0):
    dtb, dts, fat = (work / name for name in ('virt.dtb', 'fixture.dts', 'diag.fat'))
    call(*QEMU, '-machine', f'dumpdtb={dtb}', '-nographic', '-nodefaults')
    tree = subprocess.check_output(['dtc', '-q', '-I', 'dtb', '-O', 'dts', dtb], text=True)
    fixture = '''
    reserved-memory {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        ipc@805d0000 { reg = <0 0x805d0000 0 0x20000>; no-map; };
        boot-info@80700000 { reg = <0 0x80700000 0 0x100000>; reusable; };
        disabled@80700000 { reg = <0 0x80700000 0 0x100000>; no-map; status = "disabled"; };
    };
'''
    extra = '\n'.join(
        f'        page-test@{0x81000000 + i * 4096:x} '
        f'{{ reg = <0 0x{0x81000000 + i * 4096:x} 0 0x1000>; }};'
        for i in range(extra_ranges)
    )
    if extra:
        fixture = fixture.replace('\n    };', '\n' + extra + '\n    };', 1)
    tree = tree.replace('/dts-v1/;', '/dts-v1/;\n/memreserve/ 0x80700000 0x100000;', 1)
    # Insert at the end so the existing root properties stay before subnodes.
    root_end = tree.rfind('};')
    dts.write_text(tree[:root_end] + fixture + tree[root_end:])
    call('dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', dtb, dts)
    with fat.open('wb') as stream:
        stream.truncate(16 * 1024 * 1024)
    call('mkfs.fat', '-F', '16', fat)
    call('mmd', '-i', fat, '::/EFI', '::/EFI/BOOT')
    call('mcopy', '-i', fat, app, '::/EFI/BOOT/BOOTAA64.EFI')
    return dtb, fat


def run(app, firmware, evidence, *, relay=False):
    with tempfile.TemporaryDirectory() as temp:
        dtb, fat = prepare(app, Path(temp))
        qemu = subprocess.Popen([
            *QEMU, '-bios', str(firmware), '-dtb', str(dtb), '-nographic', '-monitor', 'none',
            '-drive', f'if=none,file={fat},format=raw,readonly=on,id=diag',
            '-device', 'virtio-blk-device,drive=diag',
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = bytearray()
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(qemu.stdout, selectors.EVENT_READ)
                deadline = time.monotonic() + 60
                continued = False
                while time.monotonic() < deadline:
                    if not sel.select(1):
                        continue
                    data = os.read(qemu.stdout.fileno(), 4096)
                    if not data:
                        break
                    log.extend(data)
                    text = re.sub(rb'\x1b\[[0-9;?]*[A-Za-z]', b'', log)
                    if not continued and b'Press any key for ranges.' in text:
                        qemu.stdin.write(b' ')
                        qemu.stdin.flush()
                        continued = True
                    if b'End of read-only audit.' in text:
                        break
        finally:
            qemu.terminate()
            qemu.wait(timeout=10)
            evidence.write_bytes(log)

        text = re.sub(rb'\x1b\[[0-9;?]*[A-Za-z]', b'', log)
        for expected in (
            b'UMI_FDT_AUDIT v2', b'no entry-argument HOB', b'EFI FDT GUID entries=1',
            b'Comparison: unavailable', b'Umi FDT handoff audit: INCOMPLETE', b'IPC SHM=no-map BOOT INFO=none',
            b'NOMAP 00000000805D0000..00000000805F0000',
            b'REUSE 0000000080700000..0000000080800000', b'(stub removes)',
            b'End of read-only audit.',
        ):
            if expected.lower() not in text.lower():
                raise SystemExit(f'missing {expected!r}; see {evidence}')
        if relay:
            # virt has neither an ABL tree nor RAM at 0xb0000000. The range
            # listing and transcript must still finish without touching ramoops.
            if (b'USB replay NOT saved: T1-ABL-ranges M1-gap R0 L0' not in text or
                    b'EFI page=B0000000'.lower() not in text.lower() or b'USB replay ID ' in text):
                raise SystemExit(f'unexpected relay guard result; see {evidence}')
        if b'disabled@80700000' in text:
            raise SystemExit(f'disabled reservation was reported; see {evidence}')
    print('PASS: standalone EFI execution, missing ABL HOB, EFI FDT, reservation controls')


def qmp(stream, command, **arguments):
    stream.write(json.dumps({'execute': command, 'arguments': arguments}) + '\n')
    stream.flush()
    while line := stream.readline():
        reply = json.loads(line)
        if 'return' in reply:
            return reply['return']
        if 'error' in reply:
            raise RuntimeError(reply['error'])
    raise RuntimeError('QMP disconnected')


def capture_page(stream, screenshot, evidence, lines):
    # Locate white glyphs in the portrait scanout. Columns become text rows
    # and the bottom-left margin is the start of each line after rotation.
    deadline = time.monotonic() + 20
    previous = None
    while time.monotonic() < deadline:
        qmp(stream, 'screendump', filename=str(screenshot))
        encoded = screenshot.read_bytes()
        magic, size, maximum, pixels = encoded.split(b'\n', 3)
        if (magic, size, maximum) != (b'P6', b'1080 2340', b'255'):
            time.sleep(0.2)
            continue
        if len(pixels) != 1080 * 2340 * 3:
            raise RuntimeError('short QEMU screendump')
        if encoded != previous:
            previous = encoded
            time.sleep(0.2)
            continue
        # Rotate to the handset viewer's landscape orientation.
        rows = [b''.join(pixels[offset:offset + 3] for offset in
                         range((2339 * 1080 + x) * 3, x * 3 - 1, -1080 * 3))
                for x in range(1080)]
        painted = [y for y, row in enumerate(rows) if any(row)]
        strips = {(y - 56) // 56 for y in painted}
        if strips != set(range(lines)):
            continue
        if any(row[:96 * 3].strip(b'\0') or row[2208 * 3:].strip(b'\0') for row in rows):
            raise RuntimeError('pixels outside horizontal text margins')
        if any((y - 56) % 56 >= 48 for y in painted):
            raise RuntimeError('pixels outside text strips')
        evidence.write_bytes(b'P6\n2340 1080\n255\n' + b''.join(rows))
        evidence.with_name(evidence.stem + '-scanout.ppm').write_bytes(encoded)
        return rows[:112]
    raise RuntimeError(f'did not see a stable portrait scanout with {lines} text lines')


def run_landscape(app, firmware, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, (evidence / 'serial.log').open('wb') as serial:
        work = Path(temp)
        dtb, fat = prepare(app, work, extra_ranges=8)
        endpoint = work / 'qmp'
        with subprocess.Popen([
            *QEMU, '-bios', str(firmware), '-dtb', str(dtb), '-display', 'none',
            '-monitor', 'none', '-serial', 'stdio', '-qmp', f'unix:{endpoint},server=on,wait=off',
            '-device', 'virtio-gpu-pci,xres=1080,yres=2340',
            '-drive', f'if=none,file={fat},format=raw,readonly=on,id=diag',
            '-device', 'virtio-blk-device,drive=diag',
        ], stdin=subprocess.PIPE, stdout=serial, stderr=subprocess.STDOUT) as vm:
            try:
                deadline = time.monotonic() + 10
                while not endpoint.exists():
                    if vm.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError('QEMU QMP startup failed')
                    time.sleep(0.1)
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(5)
                    client.connect(str(endpoint))
                    with client.makefile('rw') as stream:
                        stream.readline()  # QMP greeting
                        qmp(stream, 'qmp_capabilities')
                        title = None
                        for name, count in (('summary', 13), ('ranges-1', 10), ('ranges-2', 6)):
                            header = capture_page(stream, work / 'current.ppm', evidence / f'{name}.ppm', count)
                            if title is not None and ((header == title) != (name == 'ranges-2')):
                                raise RuntimeError('range title did not change on entry or persist on pagination')
                            title = header
                            vm.stdin.write(b' ')
                            vm.stdin.flush()
            finally:
                vm.terminate()
                vm.wait(timeout=10)
    print('PASS: 1080x2340 GOP, inverse rotation to 2340x1080, bounds, and two cleared range pages')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('firmware', type=Path, help='QEMU virt AArch64 QEMU_EFI.fd')
    parser.add_argument('evidence', type=Path, help='serial log path or GOP capture directory')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--relay', action='store_true', help='assert independent refusal codes on virt')
    mode.add_argument('--landscape', action='store_true', help='exercise a 1080x2340 GOP and pagination')
    args = parser.parse_args()
    test = run_landscape if args.landscape else run
    test(args.app.resolve(strict=True), args.firmware.resolve(strict=True), args.evidence,
         **({"relay": True} if args.relay else {}))
