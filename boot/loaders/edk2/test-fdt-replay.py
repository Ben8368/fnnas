#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual RAM reader filter and host decoder, independent of hardware."""
import io
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
import zlib

HERE = Path(__file__).resolve().parent
recover = runpy.run_path(str(HERE / 'verify-fdt-replay.py'))['recover']
ID = b'00112233aabbccdd'
BODY = b'UFD|Umi FDT handoff audit: INCOMPLETE\n' + b'UFD|RAM example\n' * 27
FRAME = b'UFD1 BEGIN %s %d %08x\n' % (ID, len(BODY), zlib.crc32(BODY)) + BODY + b'UFD1 END ' + ID + b'\n'


class Replay(unittest.TestCase):
    def test_capture(self):
        for bad in (FRAME[:-2], FRAME.replace(b'RAM', b'BAD', 1), FRAME.replace(ID, b'0'*16),
                    FRAME.replace(b'UFD|RAM example\n', b'', 1)):
            with self.assertRaises(ValueError):
                recover(io.BytesIO(bad), ID)
            data = recover(io.BytesIO(bad + b'\n' + FRAME.replace(b'\n', b'\r\n')), ID)
            self.assertEqual(data, BODY.replace(b'UFD|', b''))

    def test_filter(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / 'filter'
            subprocess.run(['cc', '-Wall', '-Werror', HERE / 'filter-fdt-pstore.c', '-o', exe], check=True)
            for ring, expected in ((b'private\n' + FRAME + b'private\0\n', FRAME), (FRAME, FRAME),
                                   (FRAME + FRAME[:-2], None), (b'x' * (2 * 1024**2 + 1), None),
                                   (FRAME.replace(b'UFD|RAM', b'private'), None)):
                proc = subprocess.run([exe], input=ring, capture_output=True)
                self.assertEqual((proc.returncode == 0, proc.stdout), (expected is not None, expected or b''))


if __name__ == '__main__':
    unittest.main()
