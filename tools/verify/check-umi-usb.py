#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Capture USB host/storage or gadget evidence on installed Umi fnOS."""
import argparse
import json
import os
from pathlib import Path
import re
import stat

SYS = Path('/sys')
PROC = Path('/proc')
CONTROLLER = 'a600000.usb'
SAMPLE_BYTES = 1024 * 1024


def text(path):
    return path.read_text().strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def current_role(path, allowed):
    value = text(path)
    # Type-C lists all supported roles, bracketing the active role on a DRP.
    active = re.findall(r'\[([^\[\]]+)\]', value)
    role = active[0] if len(active) == 1 else value
    require(role in allowed, f'{path.name} has no recognized active role ({value})')
    return role


def port_roles(sysfs):
    ports = [p for p in (sysfs / 'class/typec').glob('port*') if re.fullmatch(r'port\d+', p.name)]
    require(len(ports) == 1, 'Expected one Umi Type-C port')
    port = ports[0]
    require(port.with_name(port.name + '-partner').exists(), 'Type-C partner is absent')
    return (current_role(port / 'data_role', {'host', 'device'}),
            current_role(port / 'power_role', {'source', 'sink'}))


def usb_disk_driver(node):
    require(not (node / 'partition').exists(), 'Select the external whole disk, not a partition')
    require(any(parent.name == CONTROLLER for parent in node.parents),
            'Disk is outside the Umi USB controller')
    for parent in node.parents:
        if parent.name == CONTROLLER:
            break
        driver = parent / 'driver'
        if driver.is_symlink() and driver.resolve().name in {'usb-storage', 'uas'}:
            return driver.resolve().name
    raise ValueError('No USB mass storage or UAS driver in the disk ancestry')


def read_disk(disk, sysfs):
    target = disk.resolve(strict=True)
    require(target.is_relative_to('/dev'), 'Select a block device in /dev')
    expected = target.stat()
    require(stat.S_ISBLK(expected.st_mode), 'Select a block device in /dev')
    number = f'{os.major(expected.st_rdev)}:{os.minor(expected.st_rdev)}'
    block_link = sysfs / 'dev/block' / number
    node = block_link.resolve(strict=True)
    driver = usb_disk_driver(node)
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        actual = os.fstat(fd)
        require(stat.S_ISBLK(actual.st_mode) and actual.st_rdev == expected.st_rdev,
                'Block device changed while opening it')
        require(block_link.resolve(strict=True) == node and usb_disk_driver(node) == driver,
                'USB storage topology changed while opening the disk')
        remaining = SAMPLE_BYTES
        while remaining:
            chunk = os.read(fd, remaining)
            require(chunk, 'Short read from external USB disk')
            remaining -= len(chunk)
    finally:
        os.close(fd)
    return {'block_device': node.name, 'driver': driver, 'bytes_read': SAMPLE_BYTES}


def gadget_state(sysfs):
    gadget = sysfs / 'kernel/config/usb_gadget/umi-acm'
    require(text(gadget / 'UDC') == CONTROLLER, 'Native setup gadget is not bound to the Umi UDC')
    require(text(sysfs / 'class/udc' / CONTROLLER / 'state') == 'configured',
            'The USB peer has not configured the gadget')
    functions = gadget / 'configs/c.1'
    require(all((functions / name).is_symlink() and (functions / name).exists()
                for name in ('acm.usb0', 'ncm.usb0')), 'Both NCM and ACM must be configured')
    require((sysfs / 'class/tty/ttyGS0').exists(), 'ACM ttyGS0 is absent')
    require(text(sysfs / 'class/net/umiusb0/carrier') == '1', 'The NCM link has no carrier')
    return {'udc': CONTROLLER, 'ncm_carrier': True, 'acm_tty': 'ttyGS0'}


def collect(mode, disk, sysfs=SYS, proc=PROC):
    require(b'xiaomi,umi' in (proc / 'device-tree/compatible').read_bytes().split(b'\0'),
            'This check requires a Xiaomi Mi 10 Umi')
    kernel = text(proc / 'sys/kernel/osrelease')
    require(re.fullmatch(r'6\.18\.\d+-csot(?:60|90)-sm8250', kernel),
            'This check requires a native CSOT release kernel')
    boot_id = text(proc / 'sys/kernel/random/boot_id')
    roles = port_roles(sysfs)
    require(roles[0] == mode, f'Expected Type-C data role {mode}, observed {roles[0]}')
    evidence = read_disk(disk, sysfs) if mode == 'host' else gadget_state(sysfs)
    require(port_roles(sysfs) == roles, 'Type-C roles changed during the probe')
    return {'kernel': kernel, 'boot_id': boot_id,
            'data_role': roles[0], 'power_role': roles[1], **evidence}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    modes.add_parser('device', help='check the connected NCM and ACM gadget')
    host = modes.add_parser('host', help='read 1 MiB from a selected external whole disk')
    host.add_argument('disk', type=Path, help='external USB disk under /dev')
    args = parser.parse_args()
    if args.mode == 'host' and not args.disk.is_absolute():
        parser.error('provide an absolute /dev path')
    try:
        print(json.dumps(collect(args.mode, getattr(args, 'disk', None))))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'USB acceptance failed: {exc}\n')


if __name__ == '__main__':
    main()
