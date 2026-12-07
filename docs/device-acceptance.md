# Device acceptance (manual only)

Build and audit before installing. A CI build, QEMU run, image manifest or Fastboot `OKAY` is not physical acceptance. CI never connects to a phone or writes its partitions.

1. Record the source SHA, Linux Stable SHA, profile and kernel package SHA-256. If sourced from CI, also record repository, branch, Run ID and Attempt.
2. Audit the archived fnOS donor and new Btrfs image before installation. Verify the original DTBO against the intended DTB; get explicit authorization for the exact phone and image pair before any device write. See the [native checklist](flash-acceptance.md).
3. Keep kernel, userspace, and OTA results separate. Retain the actual device log and digests. Do not treat a historic acceptance as acceptance of a newly built image.
4. Promote only with the local [release tool procedure](xiaomi-umi/release.md). Release CI only audits already-promoted metadata; it does not promote or flash.
