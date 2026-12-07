#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run on the installed Umi through a trusted local administrator session.
# Only reads live state and writes the report to stdout. Keep the raw report private.
set -u
export LC_ALL=C SYSTEMD_PAGER=cat SYSTEMD_COLORS=0
boot=${1:-0}
if [[ ${1:-} == --help ]]; then
    echo 'Usage: sudo bash collect-boot-evidence.sh [0|-1|BOOT_ID]'
    exit 0
fi
if (( $# > 1 )) || [[ ! $boot =~ ^(0|-[1-9][0-9]*|[0-9a-fA-F]{32})$ ]]; then
    echo 'Specify 0 (this boot), a negative boot offset, or a 32-digit boot ID.' >&2
    exit 2
fi
if (( EUID != 0 )); then
    echo 'Use sudo from an authorized administrator session for complete kernel and system logs.' >&2
    exit 2
fi
failed=0
section() {
    local title=$1 status=0
    shift
    printf '\n===== %s =====\n' "$title"
    "$@" 2>&1 || status=$?
    if (( status )); then
        printf '[collection failed: exit %s]\n' "$status"
        failed=1
    fi
}
root_gpt() {
    local source parent
    source=$(findmnt -n --nofsroot -o SOURCE /) || return
    [[ -b $source ]] || { echo "Root source is not a block device: $source"; return 1; }
    parent=$(lsblk -dnpo PKNAME -- "$source") || return
    [[ -b $parent ]] || { echo "No single parent device for $source"; return 1; }
    sfdisk --json -- "$parent"
}
boot_partition_digest() {
    local partition=/dev/disk/by-partlabel/boot
    if [[ ! -b $partition || $(lsblk -dnro PARTLABEL -- "$partition") != boot ]]; then
        echo 'Umi boot partition not available by GPT label'
        return 1
    fi
    sha256sum -- "$partition"
}
printf 'Requested journal boot: %s; live-state sections describe the current boot.\n' "$boot"
section 'Device wall clock' date --iso-8601=seconds
section 'Current boot ID' cat /proc/sys/kernel/random/boot_id
section 'Uptime (seconds)' cat /proc/uptime
section 'Kernel release' uname -r
section 'Full Umi Boot partition digest (read-only)' boot_partition_digest
section 'Journal boot index' journalctl --list-boots --no-pager
section 'Kernel journal (selected boot, monotonic)' journalctl -b "$boot" -k --no-pager -o short-monotonic
section 'Kernel ring buffer (current)' dmesg --color=never
section 'System journal (selected boot, monotonic)' journalctl -b "$boot" --no-pager -o short-monotonic
section 'Journal warning or higher (selected boot)' journalctl -b "$boot" -p warning --no-pager -o short-monotonic
section 'Failed units (current)' systemctl --failed --full --no-pager
section 'Root growth and module load units (current)' systemctl --no-pager --full show \
    -p Id -p FragmentPath -p DropInPaths -p LoadState -p Result -p ConditionResult \
    resize-rootfs.service umi-grow-rootfs.service systemd-modules-load.service
section 'Docker activation and control process (current)' systemctl --no-pager --full show \
    -p Id -p FragmentPath -p DropInPaths -p ActiveState -p Result -p Listen \
    -p ExecStartPre -p ExecMainStatus -p NRestarts docker.service docker.socket
section 'Docker service journal (selected boot)' journalctl -b "$boot" --no-pager -o short-monotonic \
    -u docker.service -u docker.socket -u dockermgr.service -u containerd.service
section 'Kernel packages (installed or retained)' dpkg-query -W \
    -f='${db:Status-Abbrev} ${binary:Package} ${Version}\n' 'linux-image-*' 'linux-modules-*'
section 'Installed kernel module directories' ls -1 -- /lib/modules
section 'Journal disk usage' journalctl --disk-usage
section 'Journald configuration' systemd-analyze cat-config systemd/journald.conf
section 'Block devices (bytes) and SCSI addresses' lsblk --json --bytes -o NAME,KNAME,PATH,TYPE,SIZE,MODEL,HCTL,PARTLABEL,FSTYPE,MOUNTPOINTS
section 'Block device read-only state' lsblk --bytes -o NAME,SIZE,TYPE,RO,HCTL,PARTLABEL
section 'Root mount' findmnt -n --notruncate -o SOURCE,TARGET,FSTYPE,OPTIONS --target /
section 'Root filesystem capacity (bytes)' df -B1 -T -- /
section 'Btrfs capacity (bytes)' btrfs filesystem usage -b /
section 'Kernel registered filesystems' cat /proc/filesystems
section 'Btrfs device counters (not reset)' btrfs device stats /
section 'Root disk partition table (read-only)' root_gpt
section 'Process accounting (PID 1)' cat /proc/1/io
section 'Visible process sample' ps -p 1,$$ -o pid,comm
section 'Resource monitor services' systemctl --no-pager --full show -p Id,LoadState,ActiveState,SubState,Result,MainPID resmon_service.service sysinfo_service.service
section 'Native image firmware manifest' cat /etc/umi-build/firmware.json
section 'Adreno, video codec and Bluetooth firmware hashes' sha256sum -- \
    /lib/firmware/qcom/a650_gmu.bin /lib/firmware/qcom/a650_sqe.fw \
    /lib/firmware/qcom/sm8250/a650_zap.mbn /lib/firmware/qcom/sm8250/xiaomi/elish/venus.mbn \
    /lib/firmware/qca/htbtfw20.tlv /lib/firmware/qca/htnv20.bin
section 'DRM, V4L2 and Bluetooth device drivers' bash -c '
    shopt -s nullglob
    for d in /sys/class/drm/renderD* /sys/class/video4linux/video* /sys/class/bluetooth/hci*; do
        printf "%s driver=%s\n" "$d" "$(readlink -f "$d/device/driver")"
        if [[ -r $d/name ]]; then cat "$d/name"; fi
    done'
section 'File protocol units' systemctl --no-pager --full show -p Id,LoadState,ActiveState,Result,ConditionResult \
    umi-share-tls.service webdav.service smbftpd.service share_service.service
section 'ZFS installed module vermagic' modinfo -F vermagic zfs
section 'Clock status' timedatectl status
printf '\n===== COLLECTION END (status=%s) =====\n' "$failed"
exit "$failed"
