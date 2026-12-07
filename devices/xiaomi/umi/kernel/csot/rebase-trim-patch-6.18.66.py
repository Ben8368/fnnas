# SPDX-License-Identifier: GPL-2.0-only
"""Rebase reviewed trim patch contexts onto the exact Linux 6.18.66 tree."""
from pathlib import Path
import sys


def rebase_trimacl(patch):
    hunk_start = patch.index(b"@@ -1660,6 +1695,12 @@ struct super_block {\n")
    hunk_end = patch.index(b"\n@@ ", hunk_start)
    hunk = patch[hunk_start:hunk_end]
    before = b" } __randomize_layout;\n \n static inline struct user_namespace *i_user_ns(const struct inode *inode)"
    after = b" \n #ifdef CONFIG_CGROUP_WRITEBACK\n \t/*"
    if not hunk.endswith(before):
        raise ValueError("Unexpected trimacl super_block hunk context")
    return patch[:hunk_end - len(before)] + after + patch[hunk_end:]



def rebase_btrfs(patch):
    start = patch.index(b"diff --git a/fs/btrfs/zoned.c b/fs/btrfs/zoned.c\n")
    end = patch.index(b"diff --git a/fs/btrfs/zoned.h b/fs/btrfs/zoned.h\n", start)
    zoned = patch[start:end]
    hunk = zoned.index(b"@@ -3170,22 +3177,12 @@")
    next_hunk = zoned.index(b"@@ -3199,3 +3196,58 @@", hunk)
    # Retain the stable metadata write-pointer reset. The trim patch only
    # needs to add diagnostics to the assertion at this site.
    reset = zoned[hunk:next_hunk].splitlines(keepends=True)
    removed = [line for line in reset if line.startswith(b"-")]
    if len(removed) != 12 or removed[-1] != b"-\t\tASSERT(reclaimed == bg->zone_capacity);\n":
        raise ValueError("Unexpected btrfs zone reset hunk")
    reset = [b" " + line[1:] if line in removed[:-1] else line for line in reset]
    reset[0] = reset[0].replace(b"+3177,12", b"+3177,23")
    # 6.18.66 retries failed resets and returns their error. Append the new
    # statistics printer after that function, preserving retry and error handling.
    tail = zoned[next_hunk:]
    marker = b" \n \treturn 0;\n }\n+\n+void btrfs_show_zoned_stats("
    if tail.count(marker) != 1:
        raise ValueError("Unexpected btrfs stats context")
    tail = tail.replace(b"+3196,58", b"+3207,58", 1)
    tail = tail.replace(marker, marker.replace(b"return 0;", b"return ret;"), 1)
    return patch[:start] + zoned[:hunk] + b"".join(reset) + tail + patch[end:]


if __name__ == "__main__":
    kind, source, target = sys.argv[1:]
    rebase = {"trimacl": rebase_trimacl, "btrfs": rebase_btrfs}[kind]
    Path(target).write_bytes(rebase(Path(source).read_bytes()))
