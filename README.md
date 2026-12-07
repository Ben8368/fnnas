# SM8250-UMI

Independent mobile Linux board support for the **Xiaomi Mi 10 (Umi)** and its **Qualcomm Snapdragon 865 (SM8250)**. This is a community project, not affiliated with or endorsed by Xiaomi, Qualcomm, or fnOS. [简体中文](README.zh-CN.md)

| Component | Status |
| --- | --- |
| Linux Stable 6.18.y + Xiaomi ABL Android Boot v2 | Existing Umi boot/install path; each new build requires its own validation |
| fnOS ARM64 | Native Btrfs assembly from a verified official archive; [documented device results](docs/xiaomi-umi/README.md) |
| EDK2 / Project Silicium | Experimental: on-device EFI diagnostics, GOP, memory map, and FDT/replay evidence; **no verified full Linux EFI Stub, ExitBootServices or fnOS boot** |
| U-Boot, FIT, extlinux, GRUB | Planned, not integrated or supported |
| Debian / Ubuntu | Possible future adapters; no supported image workflow (the historical community Debian port is external) |

## Build on a Linux host

**Release status:** Standalone ABL packaging, EDK2 builds and native fnOS image assembly have passed host-side checks. The new Linux 6.18.67 build stops at a pre-existing TDM patch conflict; see the [migration report](docs/architecture/migration-report.md).

```bash
./tools/device/info.sh
./tools/build/kernel.sh query auto
PACKAGE_UMI_KERNEL=true ./tools/build/ci-build.sh csot-90 /path/to/new-kernel-work
./tools/build/boot.sh --help
./tools/source/fetch.sh edk2 /path/to/new-edk2-clone
./tools/build/uefi.sh --help
./tools/build/image.sh native --help
```

Use a native Linux filesystem for build trees and follow the [kernel and fnOS build guide](docs/xiaomi-umi/build.md) and [EDK2 build guide](boot/loaders/edk2/README.md) for prerequisites. The ABL packer also works without a distribution rootfs. Builds are host-only. Read the [device acceptance policy](docs/device-acceptance.md) before any hardware operation.

[Repository layout](docs/architecture/repository-layout.md) · [Boot architecture](docs/architecture/boot-architecture.md) · [Source locks](docs/architecture/source-locks.md) · [Migration report](docs/architecture/migration-report.md) · [License and attribution](NOTICE.md)
