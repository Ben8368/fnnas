# Xiaomi Umi UEFI (experimental)

This directory builds Linux-only diagnostic UEFI firmware for Xiaomi Mi 10 (Umi). Its Android Boot wrappers are for temporary Fastboot tests. The supported fnOS installation continues to use the separate ABL Android Boot v2 workflow.

For USB recovery of the FDT audit without photographing the pages, see [Umi USB replay](usb-replay.md).

## Locked source

`source-lock.json` fixes `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` and every checked-out submodule. Run `./fetch-source.sh /path/to/uefi-umi` to clone that exact tree. The source retains its BSD-2-Clause-Patent license and copyright notices; it is fetched as a dependency rather than copied into this repository.

## Linux-only port boundary

The referenced upstream Umi profile is paired with UniXNU and includes `UniXNUPkg` and `DarwinBootPkg`. This project must not build, bundle, or redistribute XNU, IPSW, Apple-only binaries, or Darwin boot components. The upstream Umi package also describes a read-only RAM FAT payload; that is useful for early diagnostics but does not provide persistent UFS storage, GPT discovery, or a tested Linux EFI handoff. Do not reuse its Darwin memory labels or assumptions as a Linux memory map.

The build entry point prepares the `umiLinux` profile. It filters DarwinBoot and UniXNU references from DSC, FDF and APRIORI, retains the upstream Umi GOP, key and RAM payload drivers, and builds the memory-map app and both read-only and relay variants of the FDT audit. Only the memory-map app is included in the FV; the FDT audit is a standalone RAM FAT app. It reuses a generated profile only when the inputs and every generated file still match its manifest. Fetch a fresh clone for a changed or older overlay.

## Build and audit locally

Use Linux x86_64 or aarch64 with Python 3.11 or later. On Ubuntu 24.04 or WSL2, place the disposable UEFI clone on the Linux filesystem. Run the following from the SM8250-UMI checkout.

```sh
uefi_tools="$PWD/boot/loaders/edk2"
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

## Headless entry probes (no EDK2 execution)

Use the **archived 2026-12-04 v2/4096 ABL control directory**, not a similar rebuild. This optional experiment extracts the probe and packer from pinned Git objects, patches a disposable copy, and checks `/psci/method` in the pinned DTB. It preserves the complete 64-byte ARM64 entry header, shim length, FD, FAT and DTB. Only the shim body changes in the decompressed payload. Neither probe touches the framebuffer, writes a ramoops marker, copies the FD, nor starts SEC. Each waits on the architectural timer and requests a PSCI reset through SMC; if reset returns it parks. The unusual upstream `text_offset` is deliberately unchanged, not validated as an ABL runtime address.

```sh
# Linux with clang, LLVM tools, patch, device-tree-compiler; QEMU test is optional.
control=/mnt/d/fnnas-evidence-archive/uefi-wrapper-build-20261204
probes="$HOME/umi-entry-probes-01"    # must not already exist
bash "$uefi_tools/build-entry-probes.sh" "$source_dir" "$control" "$probes"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" --verify-only
(cd "$probes" && sha256sum -c SHA256SUMS)
python3 "$uefi_tools/test-entry-probes-qemu.py" "$probes"
```

QEMU starts at the first instruction of the decompressed image, **after** the untested ABL handoff. See [host results and hashes](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md). For an authorized temporary hardware test, start with the 3 s image, on one identified, unlocked `product=umi`, `is-userspace=no` device. Capture timestamped USB disconnect/re-enumeration, physical restart and post-reboot system identity. Do not press keys or send a host reboot during the observation window. Verify recovery before independently testing the 9 s image. A reproducible ~6 s shift between the two is more informative than a single reboot; fixed-delay reboots, a black screen, `OKAY`, or a missing pstore marker alone are inconclusive. No flash, partition change or persistent installation is part of this test.

### Isolate the ARM64 entry offset

The same handset reached Linux diagnostic PID 1 with an archived RAM control whose Image header has `text_offset=0`. To compare against the previously tested 3 s entry probe without changing the FD destination, make a separate artifact. This mode checks the physical-reference image and its inputs, then changes only bytes 8–15 of the decompressed header. It is not a production firmware change.

```sh
mkdir "$HOME/umi-offset0"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" \
    --zero-offset-dir "$HOME/umi-offset0" --mkbootimg "$probes/mkbootimg.py"
python3 "$uefi_tools/package-ram-experiment.py" "$control" --entry-probe-dir "$probes" \
    --zero-offset-dir "$HOME/umi-offset0" --verify-only
```

Start each device run in a freshly entered bootloader, including the original 3 s control. Do not interpret repeated `fastboot boot` commands in a left-over session as independent trials. Keep RAM-probe PID 1, timed reset, and EDK2 handoff as separate evidence.

### Isolate the DTB used by ABL

`package-dtb-control.py PROBE LINUX_CONTROL NEW_IMAGE` replaces only the separate Android v2 DTB section and its dependent size, padding and image ID. Inputs must match the pinned 3 s/9 s reset probes and the previously booted CSOT Linux RAM image. The compressed kernel bytes (including shim and inert FD), header addresses and FAT are copied unchanged. Repeat with `--verify-only` to compare the complete output. This is a RAM diagnostic, not a change to the installed DTBO or a general firmware DTB substitution. Use the project's overlay preflight before a hardware test. Explicit `--firmware` accepts only the archived full-FD ABL-address wrapper instead of a reset probe; static verification is not evidence of FD execution. See the [dated evidence record](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

## Device evidence

The [2026-12-04 Umi comparison](../../../docs/xiaomi-umi/evidence/uefi-wrapper-20261204/README.md) records the device results and the SHA-256 of each tested image. With the Linux-control DTB the full FD subsequently reached the photographed Project Silicium splash and boot manager failure screen. See the [physical evidence](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

On a Umi already in bootloader Fastboot, record `fastboot getvar product`, `unlocked` and `is-userspace` before each temporary test. Use `fastboot boot <image>` for one image at a time. Record the image SHA-256, whether Fastboot disconnects, the screen state, key response and which progress markers survive in pstore after a warm reboot. Read `/sys/fs/pstore/` from the recovered system with an account that can access it. A Fastboot `OKAY` records the command acknowledgement. Confirm takeover using on-device output.

| Last observed evidence | Next stage to inspect |
| --- | --- |
| ABL Fastboot still answering, with no new UEFI trace | Wrapper and ABL handoff, and whether pstore retained the attempt |
| `UMI0` | BootShim FD copy |
| `UMI1` | Jump to the FD and SEC |
| SEC or PEI | MMU, HOB and DXE transition |
| DXE with a black screen | GOP, console and display |
| RAM FAT default EFI application | `GetMemoryMap()` captured on device; audit ranges and test return/key handling |

The inherited memory descriptors are specific to the upstream test setup. Compare the actual Umi memory size, FDT/SMEM ranges, reserved memory and EFI memory map before testing Linux EFI Stub and `ExitBootServices`.

The full FD with the Linux-control DTB reached `PlatformBootManagerUnableToBoot()`. The original UMIDIAG FAT only contains `README.TXT`; the diagnostic app compiled into FV does not automatically establish a BDS boot path. The RAM FAT candidate adds `\EFI\BOOT\BOOTAA64.EFI` (the matching `LinuxMemoryMapDiag` application, SHA-256 `31f6616e6008cf593939fc5c2a013fbd1e20a607039358ae7ebd46fa777ba964`). On 2026-12-04, the device executed it and displayed `UEFI_MEMORY_MAP version=1 descriptor_size=48 bytes=3024`, 63 descriptors, and the final `Map captured before Linux handoff` prompt. This verifies EFI application execution and a successful `GetMemoryMap()` call; the source volume is inferred from the controlled FAT change. It does not verify a physical key press, validate the inherited descriptor ranges against live Umi reservations, or exercise `ExitBootServices()`, Linux EFI Stub, Linux, fnOS or OTA. The exact loaded device path was not printed. See the [dated evidence record](../../../docs/xiaomi-umi/evidence/uefi-entry-probes-20261204/README.md).

For host-only Linux handoff preparation, run `python3 stage-linux-efi.py KNOWN_GOOD_RAM_PROBE NEW_DIRECTORY` with mtools and dosfstools. This verifies the archived EFI kernel and stages an 80 MiB non-autoboot FAT. It is not a Fastboot image. See the dated record above for two Boot Services ranges that overlap historical handset reservations and the outstanding runtime DTB check.

## Runtime FDT audit (diagnostic only)

Build the `umiLinux` profile above to obtain `AARCH64/LinuxFdtDiag.efi`. Use the **physically observed RAM diagnostic image** (`dd4aebb1…`), not the full-FD image without the fallback app and not the Linux staging FAT:

```sh
python3 "$uefi_tools/package-ram-diag.py" --fdt-audit \
    TESTED_RAMDIAG_IMG "$source_dir/Build/umiLinuxPkg/DEBUG_CLANGPDB" NEW_FDT_AUDIT_IMG
```

The packer checks the base SHA-256, reads the replacement app and `README.TXT` back from the FAT, runs `fsck.fat -n`, and rejects changes outside the FAT and Android image ID. The new build's FD is **not** used. This is a temporary diagnostic wrapper, not an install image. It does not publish or edit an FDT, start Linux, or call `ExitBootServices()`.

For an optional host smoke test, run `python3 test-fdt-diag-qemu.py APP QEMU_EFI_FD SERIAL_LOG` with QEMU AArch64, dtc, dosfstools and mtools. The synthetic fixture checks EFI table parsing and reservation accounting. Run `python3 test-fdt-diag-qemu.py --landscape APP QEMU_EFI_FD CAPTURE_DIR` to exercise the 1080×2340 VirtIO GOP path and capture the first three pages. This mode uses synthetic FDT ranges and virtual key input.

The FDT audit renders its own text 90° counterclockwise when a suitable portrait GOP and the HII font protocol are available. The physical mode remains 1080×2340 and the text is laid out over 2340×1080, with margins around the first line. If graphics setup or output fails, the application falls back to the firmware text console. Probe rotation is independent of the firmware splash and menu.

On the handset, photograph the first `UMI_FDT_AUDIT` page before trying any key. It shows the ABL x0 pointer retained in the Silicium entry-argument HOB, the EFI FDT GUID count and first entry, DTB sizes/CRC32, direct byte comparison, and the two range checks. Photograph the subsequent pages if key input works. Record a black screen, unavailable table, duplicate tables, unreadable pointer or failed key input as observed; do not substitute the wrapper's static DTB. The app conservatively refuses reads outside safe descriptor bounds. Each coverage label describes a *single fixed* non-reusable `/reserved-memory` tuple, not an EFI memory map fix or permission to start Linux. The details include FDT header reservation entries, but the historical Linux EFI stub drops those and the probe does not count them toward coverage.

### Landscape firmware UI (Umi only)

The generated `umiLinux` profile uses a Umi-specific GraphicsConsoleDxe derived from the pinned Mu Basecore source. For the inherited single-mode 1080×2340 output, only the text console sees a rotated 2340×1080 BLT view. `BootManagerMenuApp` draws via this text console. The installed GOP and framebuffer geometry are unchanged; the FDT diagnostic still draws directly to the native GOP, so it is not rotated twice. Nonmatching display modes keep the original console path. Physical key mappings are unchanged.

The UEFI boot and no-boot BMPs are rotated within the generated profile; these resources are drawn via the native GOP. The vendor splash shown before UEFI takes control is not affected.

The host-verified recipe uses the newly built FD with the exact BootShim, static Linux CSOT DTB, and RAM FAT from the previously booted landscape FDT diagnostic. Do not substitute the default generated build wrappers: their static DTB differs and their FAT does not contain the probe. An authorized temporary handset boot confirmed the UEFI splash and boot menu in the same landscape orientation as the earlier FDT probe. The new photos do not verify menu key navigation, the no-boot bitmap, or a Linux boot option.

## Runtime FDT publication candidate (2026-12-04)

`UmiFdtPublishDxe` validates the ABL entry HOB's FDT and publishes a byte-identical copy in ACPI reclaim pages. The outer FAT's `/chosen` initrd properties are preserved for this diagnostic. A Linux launcher needs to supply the Linux initramfs separately. The Umi memory map now reserves IPC SHM and BOOT INFO. Probe v2 checks both trees and verifies every target page against the current EFI descriptors.

Run `python3 package-fdt-publish.py TESTED_LANDSCAPE_WRAPPER DEBUG_CLANGPDB NEW_IMAGE` with the physically tested landscape wrapper to retain its BootShim and CSOT DTB. The local candidate used FnNAS base `124e60d11e0a60d7cde64103e3a03420adbbf628` with working-tree changes, firmware source `48bc41218c480519bfd299c22205f44e418df9d0`, and profile `umiLinux DEBUG CLANGPDB AARCH64`. Image SHA-256 `b20ae5b992ccfe978bfc3c35cbb286867ecf991299ed62f81b112b095ad53760`. QEMU serial and landscape diagnostics passed, with the expected incomplete result on virt without the ABL HOB. Archived DTBO index 11 passed against the candidate wrapper DTB. Umi acknowledged temporary boot. Five handset photos in the archive’s `handset/` directory document the completed v2 audit and return to the boot menu. The single EFI FDT entry points to a distinct, byte-identical copy of the ABL tree (527713 bytes, CRC32 `D851D1E7`). Both trees report three RAM tuples and `no-map` for IPC SHM and BOOT INFO. The live EFI map reserves every page of both targets. Build logs, package and hashes are archived under `D:\fnnas-evidence-archive\uefi-fdt-publish-20261204`.

## Acceptance gates

| Area | State |
| --- | --- |
| Source/submodule pinning and license provenance | Pinned; fetch helper added |
| Linux-only DSC/FDF and Umi overlay | Generated from pinned source; explicit required nested submodule pins added; UEFI build succeeded |
| Archived experimental wrappers | The older v1 and v2 artifacts both used 2048-byte pages and a five-byte placeholder ramdisk |
| Fastboot RAM boot | The full-FD/Linux-DTB wrapper reached the Silicium boot manager on Umi; photos retained |
| GOP and physical keys | On CSOT, the FDT app showed a readable 90° counterclockwise landscape view, advanced through three range pages, and returned to the portrait boot menu when Volume Up was pressed on the final page |
| UEFI splash and firmware boot menu landscape | Passed on the CSOT handset via temporary boot: photos confirm the Project Silicium splash and the boot device menu upright in landscape. |
| Memory map | `GetMemoryMap()` captured 63 descriptors on Umi; v2 subsequently verified reserved pages for IPC SHM and BOOT INFO on the handset. Other ranges and post-exit behavior remain open |
| EFI diagnostic apps | Both apps observed on Umi. The runtime audit showed all three RAM tuples and both target `no-map` reservations across its three range pages. The original profile reported zero EFI FDT entries. The publication candidate reported one and passed the byte and page checks |
| Linux EFI Stub, DTB, initramfs, ExitBootServices | Not tested |
| UFS DXE / block I/O / ESP / GRUB | Not implemented |
| Persistent install and OTA kernel selection | Not implemented |

The official ARM ISO inspection is recorded in [the ISO audit](../../../docs/xiaomi-umi/uefi/official-arm-iso-audit.md). It has an ARM64 EFI installer, but no Xiaomi Umi DTB and is not Umi boot evidence.
