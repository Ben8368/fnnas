# Xiaomi Umi UEFI (experimental)

This directory pins the Umi UEFI source used for a Linux-only port. It does not change the current ABL Android Boot v2 default, build a flashable image, or enable persistent UFS boot. Fastboot RAM boot is the first intended device test.

## Locked source

`source-lock.json` fixes `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` and every checked-out submodule. Run `./fetch-source.sh /path/to/uefi-umi` to clone that exact tree. The source retains its BSD-2-Clause-Patent license and copyright notices; it is fetched as a dependency rather than copied into this repository.

## Linux-only port boundary

The referenced upstream Umi profile is paired with UniXNU and includes `UniXNUPkg` and `DarwinBootPkg`. This project must not build, bundle, or redistribute XNU, IPSW, Apple-only binaries, or Darwin boot components. The upstream Umi package also describes a read-only RAM FAT payload; that is useful for early diagnostics but does not provide persistent UFS storage, GPT discovery, or a tested Linux EFI handoff. Do not reuse its Darwin memory labels or assumptions as a Linux memory map.

The next code change must create a separately named `umiLinux` profile/overlay and prove from the generated DSC/FDF and firmware volume manifest that no Darwin/UniXNU component is present. Its initial device scope is a Fastboot-loaded Android Boot v2 wrapper that enters UEFI, displays inherited GOP, exposes diagnostics and the observed memory map, and returns through the existing recovery path. It must not write any device partition.

## Acceptance gates

| Area | State |
| --- | --- |
| Source/submodule pinning and license provenance | Pinned; fetch helper added |
| Linux-only DSC/FDF and Umi overlay | Not implemented; no UEFI image is claimed |
| BootShim Android Boot v2 packaging | Research only; RAM boot gate remains open |
| GOP and physical-key inventory | Present in upstream source; not qualified in a Linux-only build |
| Memory map | Upstream diagnostic code exists; Linux handoff map not audited |
| EFI Shell/diagnostic app | Upstream diagnostics exist; no approved Linux profile artifact |
| Linux EFI Stub, DTB, initramfs, ExitBootServices | Not tested |
| UFS DXE / block I/O / ESP / GRUB | Not implemented |
| Persistent install and OTA kernel selection | Not implemented |

The official ARM ISO inspection is recorded in [the ISO audit](../../docs/xiaomi-umi/uefi/official-arm-iso-audit.md). It has an ARM64 EFI installer, but no Xiaomi Umi DTB and is not Umi boot evidence.
