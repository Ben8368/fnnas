# Xiaomi Umi UEFI (experimental)

This directory builds Linux-only diagnostic UEFI firmware for Xiaomi Mi 10 (Umi). Its Android Boot wrappers are for temporary Fastboot tests. The supported fnOS installation continues to use the separate ABL Android Boot v2 workflow.

## Locked source

`source-lock.json` fixes `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` and every checked-out submodule. Run `./fetch-source.sh /path/to/uefi-umi` to clone that exact tree. The source retains its BSD-2-Clause-Patent license and copyright notices; it is fetched as a dependency rather than copied into this repository.

## Linux-only port boundary

The referenced upstream Umi profile is paired with UniXNU and includes `UniXNUPkg` and `DarwinBootPkg`. This project must not build, bundle, or redistribute XNU, IPSW, Apple-only binaries, or Darwin boot components. The upstream Umi package also describes a read-only RAM FAT payload; that is useful for early diagnostics but does not provide persistent UFS storage, GPT discovery, or a tested Linux EFI handoff. Do not reuse its Darwin memory labels or assumptions as a Linux memory map.

The build entry point prepares the `umiLinux` profile. It filters DarwinBoot and UniXNU references from DSC, FDF and APRIORI, retains the upstream Umi GOP, key and RAM payload drivers, and includes a Linux memory-map diagnostic app. It reuses a generated profile only when the inputs and every generated file still match its manifest. Fetch a fresh clone for a changed or older overlay.

## Build and audit locally

Use Linux x86_64 or aarch64 with Python 3.11 or later. On Ubuntu 24.04 or WSL2, place the disposable UEFI clone on the Linux filesystem. Run the following from the FnNAS checkout.

```sh
uefi_tools="$PWD/make-fnnas/qualcomm/sm8250/boot/uefi"
source_dir="$HOME/uefi-umi-source"
sudo apt-get update
sudo apt-get install -y dosfstools mtools
"$uefi_tools/fetch-source.sh" "$source_dir"
(cd "$source_dir" && ./setup_env.sh -p apt)
export PATH="$HOME/.local/bin:$PATH"
"$uefi_tools/build-linux-ram-experiment.sh" "$source_dir" "$HOME/umi-uefi-attempt-01"
python3 "$uefi_tools/package-ram-experiment.py" "$HOME/umi-uefi-attempt-01" --verify-only
(cd "$HOME/umi-uefi-attempt-01" && sha256sum -c SHA256SUMS)
```

The output directory must be new. If omitted, the script creates a fresh `umiLinux-run.*` directory under the UEFI source clone. Each build retains the compiler log, packaging audit, source and patch digests, overlay manifest, FD, BootShim, DTB, FAT image and `SHA256SUMS`. The payload contains firmware only, so Linux kernel SHA, kernel package, fnOS and OTA results belong to later tests.

## Wrapper comparison

All four images contain byte-identical BootShim, firmware, CSOT DTB and 8 MiB FAT16 ramdisk inputs. The FAT volume label is `UMIDIAG` and `README.TXT` provides a file to look for from the EFI Shell once the RAM disk is mapped. The wrapper audit verifies page alignment, header load addresses, the Android image ID and the exact section bytes, including the decompressed BootShim and firmware.

| Image suffix | Page size | Kernel / ramdisk / DTB header address | DTB placement |
| --- | ---: | --- | --- |
| `v1-2048` | 2048 | `0x10008000` / `0x11000000` / absent | After the gzip stream, inside the kernel section |
| `v2-2048` | 2048 | `0x10008000` / `0x11000000` / `0x11f00000` | Separate section |
| `v2-4096-upstream-addresses` | 4096 | `0x10008000` / `0x11000000` / `0x11f00000` | Separate section |
| `v2-4096-abl-addresses` | 4096 | `0x00008000` / `0x01000000` / `0x01f00000` | Separate section |

Compare the two 4096 v2 images to isolate the header address base, and the two v2 images with upstream addresses to isolate page size. The two 2048 images isolate the v1/v2 wrapper and its DTB placement. The ABL addresses come from the existing qualified Linux wrapper. These are header fields. The firmware's actual entry DTB and initrd locations are established by ABL on the device. The v1 image follows the upstream wrapper shape using the FnNAS Linux-only firmware and CSOT DTB. [Pinned upstream Umi experiment log](https://github.com/reAAAq/uefi-umi/blob/48bc41218c480519bfd299c22205f44e418df9d0/Platforms/Xiaomi/umiPkg/README.md)

## Device evidence

The [2026-12-04 Umi comparison](../../docs/xiaomi-umi/evidence/uefi-wrapper-20261204/README.md) records the device results and the SHA-256 of each tested image. UEFI takeover remains unconfirmed.

On a Umi already in bootloader Fastboot, record `fastboot getvar product`, `unlocked` and `is-userspace` before each temporary test. Use `fastboot boot <image>` for one image at a time. Record the image SHA-256, whether Fastboot disconnects, the screen state, key response and which progress markers survive in pstore after a warm reboot. Read `/sys/fs/pstore/` from the recovered system with an account that can access it. A Fastboot `OKAY` records the command acknowledgement. Confirm takeover using on-device output.

| Last observed evidence | Next stage to inspect |
| --- | --- |
| ABL Fastboot still answering, with no new UEFI trace | Wrapper and ABL handoff, and whether pstore retained the attempt |
| `UMI0` | BootShim FD copy |
| `UMI1` | Jump to the FD and SEC |
| SEC or PEI | MMU, HOB and DXE transition |
| DXE with a black screen | GOP, console and display |
| Menu or EFI Shell | Keys, `UMIDIAG` volume and the EFI memory-map diagnostic |

The inherited memory descriptors are specific to the upstream test setup. Compare the actual Umi memory size, FDT/SMEM ranges, reserved memory and EFI memory map before testing Linux EFI Stub and `ExitBootServices`.

## Acceptance gates

| Area | State |
| --- | --- |
| Source/submodule pinning and license provenance | Pinned; fetch helper added |
| Linux-only DSC/FDF and Umi overlay | Generated from pinned source; explicit required nested submodule pins added; UEFI build succeeded |
| Archived experimental wrappers | The older v1 and v2 artifacts both used 2048-byte pages and a five-byte placeholder ramdisk |
| Fastboot RAM boot | The archived v2 transfer returned OKAY and ABL Fastboot still answered after 15 seconds. The archived v1 attempt reported a black screen. UEFI takeover remains unconfirmed |
| GOP and physical-key inventory | Existing upstream drivers included by profile generator; not qualified in a Linux-only build |
| Memory map | Diagnostic app and upstream descriptor map included; Linux handoff map not audited |
| EFI diagnostic app | Compiled into the experimental FV; not yet run on device |
| Linux EFI Stub, DTB, initramfs, ExitBootServices | Not tested |
| UFS DXE / block I/O / ESP / GRUB | Not implemented |
| Persistent install and OTA kernel selection | Not implemented |

The official ARM ISO inspection is recorded in [the ISO audit](../../docs/xiaomi-umi/uefi/official-arm-iso-audit.md). It has an ARM64 EFI installer, but no Xiaomi Umi DTB and is not Umi boot evidence.
