#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run as root in an isolated ARM64 guest on a fresh Btrfs trimacl mount."""

import argparse
import ctypes
import errno
import os
import tempfile
import traceback
from pathlib import Path

FACCESSAT, FACCESSAT2 = 48, 439  # Linux ARM64
TRIM_ACCESS, TRIM_GET_PERM = -0x5452, -0x544B
AT_FDCWD, MAY_READ = -100, 4
CURRENT_USER = 1 << 7
OWNER, OTHER = 12341, 12342

libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long


class Access(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("flags", ctypes.c_uint32),
                ("uid", ctypes.c_uint32), ("ngroups", ctypes.c_uint32),
                ("groups", ctypes.POINTER(ctypes.c_uint32))]


def call(nr, dfd, data, mode):
    ctypes.set_errno(0)
    result = libc.syscall(ctypes.c_long(nr), ctypes.c_int(dfd), data,
                          ctypes.c_int(mode), ctypes.c_int(0))
    return -ctypes.get_errno() if result == -1 else result


def expect(label, got, wanted):
    if got != wanted:
        raise RuntimeError(f"{label}: got {got}, expected {wanted}")
    print(f"{label}={got}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("volume", type=Path)
    parser.add_argument("--baseline", action="store_true", help="expect legacy selector to return EBADF")
    args = parser.parse_args()
    if os.uname().machine != "aarch64" or os.geteuid() != 0:
        parser.error("this probe requires a root ARM64 test guest")

    with tempfile.TemporaryDirectory(prefix="umi-trim-access-", dir=args.volume) as path:
        directory = Path(path)
        directory.chmod(0o755)
        fixture = directory / "owner-only"
        fixture.touch(mode=0o600)
        os.chown(fixture, OWNER, OWNER)
        fixture.chmod(0o600)
        name = os.fsencode(fixture)

        def check(label, uid, wanted, *, flags=0, mode=MAY_READ, ngroups=1):
            groups = (ctypes.c_uint32 * 1)(uid)
            request = Access(name, flags, uid, ngroups, groups)
            ref = ctypes.byref(request)
            expect(f"{label}/faccessat2", call(FACCESSAT2, TRIM_ACCESS, ref, mode), wanted)
            legacy = -errno.EBADF if args.baseline and mode == MAY_READ else wanted
            expect(f"{label}/faccessat", call(FACCESSAT, TRIM_ACCESS, ref, mode), legacy)

        expect("ordinary/absolute", call(FACCESSAT, AT_FDCWD, name, MAY_READ), 0)
        expect("ordinary/bad-fd", call(FACCESSAT, -1, b"relative", MAY_READ), -errno.EBADF)
        expect("ordinary/other-private-selector", call(FACCESSAT, TRIM_GET_PERM, b"relative", MAY_READ), -errno.EBADF)
        check("root-query-owner", OWNER, 0)
        check("root-query-other", OTHER, -errno.EACCES)
        check("invalid-mode", OWNER, -errno.EINVAL, mode=0x40000000)
        check("invalid-group-count", OWNER, -errno.EINVAL, ngroups=0)
        # Volume-root policy may deny ordinary traversal independently of ACLs
        # on the file. Test caller credentials using a plain tmpfs fixture.
        with tempfile.TemporaryDirectory(prefix="umi-trim-cred-", dir="/tmp") as tmp:
            credential_dir = Path(tmp)
            credential_dir.chmod(0o755)
            credential_file = credential_dir / "owner-only"
            credential_file.touch(mode=0o600)
            os.chown(credential_file, OWNER, OWNER)
            credential_file.chmod(0o600)
            name = os.fsencode(credential_file)
            for uid, wanted in [(OWNER, 0), (OTHER, -errno.EACCES)]:
                pid = os.fork()
                if pid == 0:
                    status = 1
                    try:
                        os.setgroups([])
                        os.setgid(uid)
                        os.setuid(uid)
                        expect(f"uid-{uid}/ordinary", call(FACCESSAT, AT_FDCWD, name, MAY_READ), wanted)
                        check(f"uid-{uid}/current-user", uid, wanted, flags=CURRENT_USER)
                        check(f"uid-{uid}/cannot-impersonate", OWNER, -errno.EPERM)
                        status = 0
                    except Exception:
                        traceback.print_exc()
                    finally:
                        os._exit(status)
                _, status = os.waitpid(pid, 0)
                if status != 0:
                    raise RuntimeError(f"unexpected results after dropping credentials to {uid}")
    print("UMI_LEGACY_TRIM_ACCESS_BASELINE" if args.baseline else "UMI_LEGACY_TRIM_ACCESS_PASS")


if __name__ == "__main__":
    main()
