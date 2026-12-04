#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Recover a complete Umi UEFI audit from a raw ACM capture (or a pstore console)."""
import argparse
import re
import sys
import zlib
from pathlib import Path

BEGIN = re.compile(rb'UFD1 BEGIN ([0-9A-Fa-f]{16}) ([0-9]{1,5}) ([0-9A-Fa-f]{8})')


def recover(lines, wanted):
    """Ignore unrelated boots, partial frames and duplicates; never join across a new BEGIN."""
    active = None
    body = bytearray()
    for raw in lines:
        if not raw.endswith(b'\n'):
            break
        line = raw[:-1].removesuffix(b'\r')  # USB tty may translate LF to CRLF
        m = BEGIN.fullmatch(line)
        if m:
            active = None
            if m[1].lower() == wanted and 0 < int(m[2]) <= 65536:
                active = int(m[2]), int(m[3], 16)
                body.clear()
        elif active is not None:
            if line.startswith(b'UFD|') and len(body) + len(line) + 1 <= active[0]:
                body.extend(line + b'\n')
            elif line.lower() == b'ufd1 end ' + wanted:
                if len(body) == active[0] and zlib.crc32(body) == active[1]:
                    text = b''.join(x[4:] for x in body.splitlines(keepends=True))
                    if re.search(rb'^Umi FDT handoff audit: (PASS|INCOMPLETE)$', text, re.M):
                        return text
                active = None
            else:
                active = None
    raise ValueError('no complete frame with the requested screen ID, byte length and CRC32')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path)
    p.add_argument('id', help='16 hex digits shown by this UEFI run')
    p.add_argument('output', type=Path, help='new plain-text report')
    args = p.parse_args()
    if not re.fullmatch('[0-9A-Fa-f]{16}', args.id):
        p.error('expected 16 hex digits')
    try:
        with args.raw.open('rb') as stream:
            text = recover(stream, args.id.lower().encode())
        with args.output.open('xb') as out:
            out.write(text)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
    print(f'Complete USB/pstore frame {args.id}; {args.output}')
