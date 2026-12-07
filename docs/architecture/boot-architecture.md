# Boot architecture

## Qualcomm SM8250 / Xiaomi Umi chain

The [board handoff metadata](../../boot/chains/qualcomm/sm8250/umi.yaml) describes the paths without making them interchangeable. The pre-existing vendor chain includes XBL and ABL. The maintained native path is **ABL → Android Boot v2 envelope → Linux + initramfs + Umi DTB**, subject to the stock DTBO handoff and the board's validated load layout. `tools/build/boot.sh` only packs; the fnOS adapter prepares its early userspace and UUID. The ROM/XBL/ABL are not built or flashed by this repository.

**Experimental alternate path:** ABL → diagnostic Android envelope → BootShim + EDK2 firmware volume → EFI RAM FAT application. The local `umiLinux` profile filters Darwin/UniXNU, retains GOP and publishes FDT diagnostics. Current physical records cover portions of this path, including [EFI applications and landscape UI](../xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md) and [warm-reset USB replay](../../boot/loaders/edk2/usb-replay.md). They do not prove a Linux EFI Stub boot, a successful `ExitBootServices()`, persistent UFS support, or fnOS boot over UEFI. QEMU and packaging checks are not hardware verification.

## Future handoffs (planned)

A native U-Boot port would belong in `boot/loaders/u-boot/`, with Umi files under `devices/xiaomi/umi/boot/u-boot/`. Before claiming support, document the XBL/ABL entry and actual load contract, entry address, DRAM state and reservations, UFS, USB, GPIO, clocks, power management, DTB/DTBO handoff and kernel boot evidence. Do not assume ABL runs an arbitrary U-Boot binary; running U-Boot as an EFI application would not prove native boot.

FIT is a payload container and extlinux is a boot configuration format; they are not firmware. EDK2 provides UEFI firmware, GRUB is a distinct EFI boot manager, and Linux EFI Stub is the kernel's EFI entry. An eventual EFI or FIT formatter can live in `boot/formats/` only when it has an implementation and a test. Distributions select a tested chain explicitly; they do not own firmware policy.
