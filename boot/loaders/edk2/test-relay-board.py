#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the production board predicate on DTBs (Linux, dtc + libfdt-dev and the pinned UEFI headers)."""
import argparse
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[2] / 'devices/xiaomi/umi/boot/edk2/overlay/LinuxFdtDiag'
CANONICAL = HERE.parents[2] / 'devices/xiaomi/umi/boot/abl/baseline/armbian-baseline-umi-csot.dtb'
VENDOR = {
    'compatible': b'qcom,kona-mtp\0qcom,kona\0qcom,mtp\0',
    'model': b'Qualcomm Technologies, Inc. xiaomi umi\0',
    'qcom,board-id': bytes.fromhex('0000002b 00000000'),
}

# Use real DT property lengths and the real RelayBoard.c, not a Python port.
HARNESS = r'''
#include "RelayBoard.h"
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>
#include <stdio.h>
#include <string.h>
#include <libfdt.h>
CONST VOID * EFIAPI FdtGetProp(CONST VOID *b, INT32 n, CONST CHAR8 *s, INT32 *l) {
  return fdt_getprop(b, n, s, l);
}
INTN EFIAPI CompareMem(CONST VOID *a, CONST VOID *b, UINTN n) { return memcmp(a, b, n); }
int main(int argc, char **argv) {
  static unsigned char blob[2*1024*1024];
  FILE *in = argc == 2 ? fopen(argv[1], "rb") : NULL;
  if (!in) return 2;
  size_t len = fread(blob, 1, sizeof blob, in);
  if (ferror(in) || !feof(in) || fdt_check_full(blob, len)) return 3;
  const CHAR16 *s = RelayBoardError(blob);
  if (!s) puts("ok"); else { for (; *s; ++s) putchar(*s); putchar('\n'); }
  return 0;
}
'''


def test(source, stock):
    inc = source / 'Mu_Basecore/MdePkg/Include'
    arch = {'x86_64': 'X64', 'aarch64': 'AArch64'}[platform.machine()]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        harness, exe, dt = (work / f for f in ('harness.c', 'matcher', 'test.dtb'))
        harness.write_text(HARNESS)
        subprocess.run(['cc', '-Wall', '-Werror', '-fshort-wchar', '-I', CODE, '-I', inc, '-I', inc / arch,
                        harness, CODE / 'RelayBoard.c', '-lfdt', '-o', exe], check=True)

        def put(name, value):
            subprocess.run(['fdtput', '-t', 'bx', dt, '/', name, *(f'{b:x}' for b in value)], check=True)

        def check(expected):
            actual = subprocess.check_output([exe, dt], text=True).strip()
            if actual != expected:
                raise ValueError(f'expected {expected}, got {actual}')

        shutil.copyfile(CANONICAL, dt)
        check('ok')
        for k, v in VENDOR.items():
            if stock:
                raw = subprocess.check_output(['fdtget', '-t', 'bx', stock, '/', k]).split()
                if bytes(int(b, 16) for b in raw) != v:
                    raise ValueError(f'stock DTBO root differs: {k}')
            put(k, v)
        check('ok')  # canonical MSM pair retained + stock #11 root metadata
        fields = {**VENDOR, 'qcom,msm-id': bytes.fromhex('00000164 00020001')}
        for k, valid in fields.items():
            expected = 'T2-' + k.removeprefix('qcom,')
            # Check each dimension in isolation, including two plausible but wrong cells.
            for wrong in (valid[:-1], valid + b'\0', bytes([valid[0] ^ 1]) + valid[1:],
                          valid[:-1] + bytes([valid[-1] ^ 1])):
                put(k, wrong)
                check(expected)
            subprocess.run(['fdtput', '-d', dt, '/', k], check=True)
            check(expected)
            put(k, valid)
        check('ok')
        print('PASS: canonical and ABL forms; each missing, truncated, extended and mismatched field refused')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('firmware_source', type=Path)
    ap.add_argument('--stock-root', type=Path, help='extracted Umi stock DTBO entry 11, not the table')
    ns = ap.parse_args()
    test(ns.firmware_source, ns.stock_root)
